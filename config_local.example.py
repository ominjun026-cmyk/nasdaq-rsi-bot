# 이 파일을 config_local.py 로 복사한 뒤 채우세요. (config_local.py 는 커밋되지 않습니다)

APP_KEY = ""
APP_SECRET = ""
CANO = ""            # 계좌번호 앞 8자리
ACNT_PRDT_CD = "01"  # 계좌번호 뒤 2자리

KIS_ENV = "demo"         # demo: 모의투자, real: 실전투자 (앱키가 다름)
LIVE_TRADING = "false"   # "true" 로 바꾸면 주문이 실제로 전송됩니다
MAX_BUY_USD = "0"        # 한 종목을 한 번 살 때 최대 금액(달러), 1주 단위
