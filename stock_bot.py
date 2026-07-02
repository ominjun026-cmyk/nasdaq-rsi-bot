import os
import time
import requests
import pandas as pd
from datetime import datetime

# 깃허브 환경이 아닐 경우 로컬 키를 불러옵니다.
try:
    import config_local
except ImportError:
    pass 

APP_KEY = os.environ.get("APP_KEY")
APP_SECRET = os.environ.get("APP_SECRET")
CANO = os.environ.get("CANO")
ACNT_PRDT_CD = os.environ.get("ACNT_PRDT_CD")

URL_BASE = "https://openapi.koreainvestment.com:9443"
BUY_AMOUNT = "3000"

# 🌟 나스닥/S&P500 최상위 10개 우량주 리스트
TARGET_SYMBOLS = [
    "AAPL",  # 애플
    "MSFT",  # 마이크로소프트
    "NVDA",  # 엔비디아
    "AMZN",  # 아마존
    "META",  # 메타(페이스북)
    "GOOGL", # 구글
    "TSLA",  # 테슬라
    "AVGO",  # 브로드컴
    "COST",  # 코스트코
    "NFLX"   # 넷플릭스
]

def get_access_token():
    headers = {"content-type": "application/json"}
    body = {
        "grant_type": "client_credentials",
        "appkey": APP_KEY,
        "appsecret": APP_SECRET
    }
    url = f"{URL_BASE}/oauth2/tokenP"
    res = requests.post(url, headers=headers, json=body)
    data = res.json()
    if "access_token" not in data:
        print("🚨 [에러] 토큰 발급 실패:", data)
        return None
    return data.get("access_token")

def get_balance(token, symbol):
    """특정 종목(symbol)의 보유 수량을 조회합니다."""
    headers = {
        "content-type": "application/json",
        "authorization": f"Bearer {token}",
        "appkey": APP_KEY,
        "appsecret": APP_SECRET,
        "tr_id": "TTTS3012R"
    }
    params = {
        "CANO": CANO,
        "ACNT_PRDT_CD": ACNT_PRDT_CD,
        "OVRS_EXCG_CD": "NAS",
        "TR_CRCY_CD": "USD",
        "CTX_AREA_FK200": "",
        "CTX_AREA_NK200": ""
    }
    url = f"{URL_BASE}/uapi/overseas-stock/v1/trading/inquire-balance"
    res = requests.get(url, headers=headers, params=params)
    
    if res.status_code == 200 and res.json().get("output1"):
        for item in res.json()["output1"]:
            if item["ovrs_pdno"] == symbol:
                return item["ord_psbl_qty"]
    return "0"

def trade_fractional_stock(token, symbol, side, qty=""):
    """특정 종목(symbol)을 매수/매도 합니다."""
    headers = {
        "content-type": "application/json",
        "authorization": f"Bearer {token}",
        "appkey": APP_KEY,
        "appsecret": APP_SECRET,
        "tr_id": "TTTS3071U"
    }
    
    ord_unpr = BUY_AMOUNT if side == "02" else ""
    ord_qty = "" if side == "02" else qty
    
    body = {
        "CANO": CANO,
        "ACNT_PRDT_CD": ACNT_PRDT_CD,
        "OVRS_EXCG_CD": "NAS",
        "PDNO": symbol,
        "ORD_QTY": ord_qty,
        "ORD_UNPR": ord_unpr,
        "SLL_BUY_DVSN_CD": side
    }
    url = f"{URL_BASE}/uapi/overseas-stock/v1/trading/order-rvsec"
    res = requests.post(url, headers=headers, json=body)
    print(f"[{symbol}] 주문 응답: {res.json().get('msg1')}")

def run_strategy():
    token = get_access_token()
    if not token:
        return
        
    print(f"[{datetime.now()}] 🚀 10개 우량주 자동 매매 봇 가동 시작!\n")
    
    for symbol in TARGET_SYMBOLS:
        print(f"--- 🔍 {symbol} 분석 ---")
        headers = {
            "content-type": "application/json",
            "authorization": f"Bearer {token}",
            "appkey": APP_KEY,
            "appsecret": APP_SECRET,
            "tr_id": "HHDFS76240000"
        }
        params = {
            "AUTH": "", "EXCD": "NAS", "SYMB": symbol, 
            "GUBN": "0", "BYMD": "", "MODP": "0"
        }
        url = f"{URL_BASE}/uapi/overseas-price/v1/quotations/dailyprice"
        res = requests.get(url, headers=headers, params=params)
        data = res.json()
        
        if not data.get('output2'):
            print(f"🚨 {symbol} 주가 데이터 조회 실패")
            continue

        df = pd.DataFrame(data['output2'])
        df['close'] = df['clos'].astype(float)
        df = df.iloc[::-1]
        
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['rsi'] = 100 - (100 / (1 + rs))
        
        current_rsi = df['rsi'].iloc[-1]
        print(f"현재 RSI: {current_rsi:.2f}")
        
        if current_rsi <= 30:
            print(f"📉 {symbol} 과매도 감지! 3,000원 매수 시도.")
            trade_fractional_stock(token, symbol, side="02")
        elif current_rsi >= 70:
            held_qty = get_balance(token, symbol)
            if float(held_qty) > 0:
                print(f"📈 {symbol} 과매수 감지! 보유 수량({held_qty}주) 전량 매도 시도.")
                trade_fractional_stock(token, symbol, side="01", qty=held_qty)
            else:
                print("보유 수량이 없어 관망합니다.")
        else:
            print("안정 구간. 관망합니다.")
            
        print("-" * 30)
        # 증권사 서버 보호를 위해 1초 대기 (가장 중요한 부분!)
        time.sleep(1)

if __name__ == "__main__":
    run_strategy()
