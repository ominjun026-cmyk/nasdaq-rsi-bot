import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import pandas as pd

import stock_bot as bot

NY = ZoneInfo("America/New_York")


class Response:
    def __init__(self, data=None, status=200, headers=None):
        self.data, self.status_code, self.headers = data, status, headers or {}
        self.ok = status < 400

    def json(self):
        if self.data is None:
            raise ValueError("not json")
        return self.data


class FakeKis:
    """requests.request 대신 쓰는 가짜 서버. 실제 네트워크를 쓰지 않습니다."""

    def __init__(self, closes, last=100.0, held="0", order=None):
        self.closes, self.last, self.held, self.order = closes, last, held, order
        self.orders = []

    def __call__(self, method, url, headers=None, **kw):
        if url.endswith("/oauth2/tokenP"):
            return Response({"access_token": "t"})
        if url.endswith("/dailyprice"):
            return Response({"rt_cd": "0", "output2": [{"clos": str(c)} for c in reversed(self.closes)]})
        if url.endswith("/quotations/price"):
            return Response({"rt_cd": "0", "output": {"last": str(self.last)}})
        if url.endswith("/inquire-balance"):
            assert kw["params"]["OVRS_EXCG_CD"] == "NASD"
            return Response({"rt_cd": "0", "output1": [{"ovrs_pdno": "AAPL", "ord_psbl_qty": self.held}]})
        if url.endswith("/trading/order"):
            self.orders.append((headers["tr_id"], kw["json"]))
            return self.order or Response({"rt_cd": "0", "msg1": "ok"})
        return Response(None, 404)


FALLING = [200 - i for i in range(30)]
RISING = [100 + i for i in range(30)]


class BotTest(unittest.TestCase):
    def run_symbol(self, server, live=True, limit=250.0, env="real"):
        with mock.patch.object(bot.requests, "request", server), \
             mock.patch.multiple(bot, LIVE_TRADING=live, MAX_BUY_USD=limit, KIS_ENV=env):
            bot.process_symbol("t", "AAPL")

    def test_buy(self):
        s = FakeKis(FALLING)
        self.run_symbol(s)
        tr_id, body = s.orders[0]
        self.assertEqual((tr_id, body["ORD_QTY"], body["OVRS_ORD_UNPR"], body["OVRS_EXCG_CD"]),
                         ("TTTT1002U", "2", "100.00", "NASD"))

    def test_sell_all_whole_shares(self):
        s = FakeKis(RISING, held="3")
        self.run_symbol(s)
        self.assertEqual((s.orders[0][0], s.orders[0][1]["ORD_QTY"]), ("TTTT1006U", "3"))

    def test_demo_tr_ids(self):
        s = FakeKis(RISING, held="1")
        self.run_symbol(s, env="demo")
        self.assertEqual(s.orders[0][0], "VTTT1001U")

    def test_dry_run_never_orders(self):
        for s in (FakeKis(FALLING), FakeKis(RISING, held="3")):
            self.run_symbol(s, live=False)
            self.assertEqual(s.orders, [])

    def test_too_expensive_or_not_held(self):
        for s in (FakeKis(FALLING, last=999), FakeKis(RISING)):
            self.run_symbol(s)
            self.assertEqual(s.orders, [])

    def test_non_json_and_rejected_orders_raise_kis_error(self):
        for bad in (Response(None, 404), Response({"rt_cd": "1", "msg1": "거부"})):
            with self.assertRaises(bot.KisError):
                self.run_symbol(FakeKis(FALLING, order=bad))

    def test_rsi_matches_previous_formula(self):
        closes = pd.Series([10, 11, 10.5, 12, 11, 11.5, 13, 12, 12.5, 12, 14, 13, 13.5, 15, 14, 14.5])
        d = closes.diff()
        g = d.where(d > 0, 0).rolling(14).mean()
        l = (-d.where(d < 0, 0)).rolling(14).mean()
        self.assertAlmostEqual(bot.calculate_rsi(closes), (100 - 100 / (1 + g / l)).iloc[-1])

    def test_market_hours(self):
        self.assertTrue(bot.is_market_open(datetime(2026, 12, 23, 10, 0, tzinfo=NY)))
        self.assertFalse(bot.is_market_open(datetime(2026, 12, 23, 17, 0, tzinfo=NY)))
        self.assertFalse(bot.is_market_open(datetime(2026, 12, 26, 10, 0, tzinfo=NY)))

    def test_one_failure_does_not_stop_others(self):
        seen = []

        def step(_, symbol):
            seen.append(symbol)
            if symbol == "AAPL":
                raise bot.KisError("x")

        keys = dict(APP_KEY="k", APP_SECRET="s", CANO="c", ACNT_PRDT_CD="01")
        with mock.patch.dict(bot.os.environ, keys), mock.patch.object(bot, "process_symbol", step), \
             mock.patch.object(bot, "get_access_token", return_value="t"), mock.patch.object(bot.time, "sleep"):
            with self.assertRaises(SystemExit):
                bot.main()
        self.assertEqual(seen, bot.TARGET_SYMBOLS)


if __name__ == "__main__":
    unittest.main()
