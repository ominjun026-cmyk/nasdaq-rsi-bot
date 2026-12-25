# 나스닥 RSI 매매 봇

한국투자증권 Open API 로 나스닥 10개 종목의 14일 RSI 를 계산해, 30 이하이면 매수하고 70 이상이면 보유분을 매도하는 학습용 봇입니다.

**기본값은 모의 실행**이라 주문을 보내지 않습니다. 투자 권유가 아니며, 실제 주문의 결과는 사용자 책임입니다.

## 실행

```
pip install -r requirements.txt
copy config_local.example.py config_local.py    # 키 입력
python stock_bot.py
python -m unittest                              # 테스트 (네트워크·키 불필요)
```

| 설정 | 뜻 |
|---|---|
| `KIS_ENV` | `demo` 모의투자 / `real` 실전투자 |
| `LIVE_TRADING` | `true` 일 때만 주문 전송 |
| `MAX_BUY_USD` | 한 종목을 한 번 살 때 최대 금액(달러) |

주문은 1주 단위 지정가입니다. 주가가 `MAX_BUY_USD` 보다 비싸면 사지 않습니다.

## 예약 실행

Windows 작업 스케줄러에 `run_stock_bot.bat` 을 미국 정규장 시간(한국 시간 겨울 23:30~06:00, 여름 22:30~05:00)으로 하루 한 번 등록합니다. PC 가 켜져 있어야 합니다.

GitHub Actions 로 매매하지 않는 이유: 예약 실행이 몇 시간씩 늦어져 장 시간을 맞출 수 없고, 공개 저장소의 실행 로그는 누구나 볼 수 있습니다.

`config_local.py` 는 절대 커밋하지 마세요.
