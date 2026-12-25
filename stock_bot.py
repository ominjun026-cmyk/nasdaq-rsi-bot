"""
나스닥 우량주 RSI 매매 봇 (한국투자증권 Open API)

기본값은 모의 실행(DRY RUN)이라 주문을 보내지 않고 판단만 출력합니다.
실제 주문은 LIVE_TRADING=true 일 때만 나갑니다.
"""

import os
import sys
import time
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

import pandas as pd
import requests

try:
    import config_local  # 로컬 PC 전용, 깃허브에 올라가지 않음
except ImportError:
    config_local = None


def setting(name, default=""):
    """환경변수 → config_local.py → 기본값 순서로 읽습니다."""
    return os.environ.get(name) or getattr(config_local, name, None) or default


APP_KEY = setting("APP_KEY")
APP_SECRET = setting("APP_SECRET")
CANO = setting("CANO")
ACNT_PRDT_CD = setting("ACNT_PRDT_CD")

# real: 실전투자, demo: 모의투자 (앱키가 서로 다릅니다)
KIS_ENV = str(setting("KIS_ENV", "real")).lower()
LIVE_TRADING = str(setting("LIVE_TRADING", "false")).lower() == "true"
# 한 번에 한 종목을 살 때 쓸 최대 금액(달러). Open API 주문은 1주 단위라서
# 주가가 이 금액보다 비싸면 사지 않습니다.
MAX_BUY_USD = float(setting("MAX_BUY_USD", "0"))

URL_BASE = {
    "real": "https://openapi.koreainvestment.com:9443",
    "demo": "https://openapivts.koreainvestment.com:29443",
}
TR_ID = {
    "real": {"buy": "TTTT1002U", "sell": "TTTT1006U", "balance": "TTTS3012R"},
    "demo": {"buy": "VTTT1002U", "sell": "VTTT1001U", "balance": "VTTS3012R"},
}

QUOTE_EXCHANGE = "NAS"   # 시세 조회용 나스닥 코드
ORDER_EXCHANGE = "NASD"  # 주문·잔고용 나스닥 코드 (시세용과 다름)

RSI_PERIOD = 14
RSI_BUY = 30
RSI_SELL = 70

TARGET_SYMBOLS = [
    "AAPL", "MSFT", "NVDA", "AMZN", "META",
    "GOOGL", "TSLA", "AVGO", "COST", "NFLX",
]


class KisError(RuntimeError):
    pass


def call(method, path, headers=None, **kwargs):
    """API 를 호출하고, 실패하면 이유가 담긴 KisError 를 냅니다."""
    try:
        res = requests.request(
            method, URL_BASE[KIS_ENV] + path, headers=headers, timeout=15, **kwargs
        )
    except requests.RequestException as e:
        raise KisError(f"{path} 연결 실패 ({type(e).__name__})") from None
    try:
        data = res.json()
    except ValueError:
        raise KisError(f"{path} HTTP {res.status_code}, JSON 이 아닌 응답") from None
    if not res.ok or data.get("rt_cd", "0") != "0":
        reason = data.get("msg1") or data.get("error_description") or "알 수 없는 오류"
        code = data.get("msg_cd") or data.get("error_code") or ""
        raise KisError(f"{path} HTTP {res.status_code} {code} {str(reason).strip()}")
    return data, res.headers


def get_access_token():
    data, _ = call("POST", "/oauth2/tokenP", json={
        "grant_type": "client_credentials",
        "appkey": APP_KEY,
        "appsecret": APP_SECRET,
    })
    if "access_token" not in data:
        raise KisError("토큰 발급 응답에 access_token 이 없습니다")
    return data["access_token"]


def make_headers(token, tr_id, tr_cont=""):
    return {
        "content-type": "application/json; charset=utf-8",
        "authorization": f"Bearer {token}",
        "appkey": APP_KEY,
        "appsecret": APP_SECRET,
        "tr_id": tr_id,
        "tr_cont": tr_cont,
        "custtype": "P",
    }


def get_daily_closes(token, symbol):
    """일별 종가를 과거 → 최근 순서로 반환합니다."""
    data, _ = call(
        "GET", "/uapi/overseas-price/v1/quotations/dailyprice",
        make_headers(token, "HHDFS76240000"),
        params={"AUTH": "", "EXCD": QUOTE_EXCHANGE, "SYMB": symbol,
                "GUBN": "0", "BYMD": "", "MODP": "0"},
    )
    rows = [r for r in data.get("output2") or [] if r.get("clos")]
    if len(rows) <= RSI_PERIOD:
        raise KisError(f"{symbol} 일별 시세가 부족합니다 ({len(rows)}일)")
    return pd.Series([float(r["clos"]) for r in reversed(rows)])


def get_last_price(token, symbol):
    data, _ = call(
        "GET", "/uapi/overseas-price/v1/quotations/price",
        make_headers(token, "HHDFS00000300"),
        params={"AUTH": "", "EXCD": QUOTE_EXCHANGE, "SYMB": symbol},
    )
    price = float((data.get("output") or {}).get("last") or 0)
    if price <= 0:
        raise KisError(f"{symbol} 현재가를 받지 못했습니다")
    return price


def get_sellable_quantities(token):
    """{종목: 매도 가능 수량}. 조회에 실패하면 0 으로 넘기지 않고 에러를 냅니다."""
    held, fk, nk, cont = {}, "", "", ""
    for _ in range(10):
        data, headers = call(
            "GET", "/uapi/overseas-stock/v1/trading/inquire-balance",
            make_headers(token, TR_ID[KIS_ENV]["balance"], cont),
            params={"CANO": CANO, "ACNT_PRDT_CD": ACNT_PRDT_CD,
                    "OVRS_EXCG_CD": ORDER_EXCHANGE, "TR_CRCY_CD": "USD",
                    "CTX_AREA_FK200": fk, "CTX_AREA_NK200": nk},
        )
        for item in data.get("output1") or []:
            held[item["ovrs_pdno"]] = int(float(item.get("ord_psbl_qty") or 0))
        if headers.get("tr_cont") not in ("M", "F"):
            return held
        fk, nk = data.get("ctx_area_fk200", ""), data.get("ctx_area_nk200", "")
        cont = "N"
        time.sleep(0.5)
    raise KisError("잔고 페이지가 너무 많습니다")


def place_order(token, symbol, side, qty, price):
    """지정가 주문 1건. side 는 'buy' 또는 'sell'. 재시도하지 않습니다(중복 주문 방지)."""
    if not LIVE_TRADING:
        print(f"[모의 실행] {symbol} {side} {qty}주 @ ${price:.2f} (주문을 보내지 않음)")
        return
    data, _ = call(
        "POST", "/uapi/overseas-stock/v1/trading/order",
        make_headers(token, TR_ID[KIS_ENV][side]),
        json={
            "CANO": CANO,
            "ACNT_PRDT_CD": ACNT_PRDT_CD,
            "OVRS_EXCG_CD": ORDER_EXCHANGE,
            "PDNO": symbol,
            "ORD_QTY": str(qty),
            "OVRS_ORD_UNPR": f"{price:.2f}",
            "CTAC_TLNO": "",
            "MGCO_APTM_ODNO": "",
            "SLL_TYPE": "00" if side == "sell" else "",
            "ORD_SVR_DVSN_CD": "0",
            "ORD_DVSN": "00",
        },
    )
    print(f"[{symbol}] {side} 주문 접수: {str(data.get('msg1', '')).strip()}")


def calculate_rsi(closes, period=RSI_PERIOD):
    delta = closes.diff()
    gain = delta.clip(lower=0).rolling(period).mean().iloc[-1]
    loss = -delta.clip(upper=0).rolling(period).mean().iloc[-1]
    if loss == 0:
        return 50.0 if gain == 0 else 100.0
    return 100 - 100 / (1 + gain / loss)


def is_market_open(now=None):
    """미국 정규장 시간인지 확인합니다. 휴장일은 거르지 못합니다."""
    now = now or datetime.now(ZoneInfo("America/New_York"))
    return now.weekday() < 5 and dtime(9, 30) <= now.time() < dtime(16, 0)


def process_symbol(token, symbol):
    rsi = calculate_rsi(get_daily_closes(token, symbol))
    print(f"[{symbol}] RSI {rsi:.2f}")

    if rsi <= RSI_BUY:
        price = get_last_price(token, symbol)
        qty = int(MAX_BUY_USD // price)
        if qty < 1:
            print(f"  과매도지만 1주(${price:.2f})가 한도(${MAX_BUY_USD:.2f})보다 비싸 사지 않습니다.")
            return
        place_order(token, symbol, "buy", qty, price)
    elif rsi >= RSI_SELL:
        qty = get_sellable_quantities(token).get(symbol, 0)
        if qty < 1:
            print("  과매수지만 보유 수량이 없습니다.")
            return
        place_order(token, symbol, "sell", qty, get_last_price(token, symbol))
    else:
        print("  관망합니다.")


def main():
    if KIS_ENV not in URL_BASE:
        sys.exit("[오류] KIS_ENV 는 real 또는 demo 여야 합니다.")
    missing = [n for n in ("APP_KEY", "APP_SECRET", "CANO", "ACNT_PRDT_CD") if not setting(n)]
    if missing:
        sys.exit(f"[오류] 설정이 없습니다: {', '.join(missing)}")

    print(f"환경: {KIS_ENV} / {'실제 주문' if LIVE_TRADING else '모의 실행 (주문 안 함)'}")
    if LIVE_TRADING and not is_market_open():
        print("미국 정규장 시간이 아니라서 종료합니다.")
        return

    try:
        token = get_access_token()
    except KisError as e:
        sys.exit(f"[오류] 토큰 발급 실패: {e}")

    failed = []
    for symbol in TARGET_SYMBOLS:
        try:
            process_symbol(token, symbol)
        except KisError as e:  # 한 종목이 실패해도 나머지는 계속합니다.
            print(f"[{symbol}] 실패: {e}")
            failed.append(symbol)
        time.sleep(1)

    if failed:
        sys.exit(f"[오류] 실패한 종목: {', '.join(failed)}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
