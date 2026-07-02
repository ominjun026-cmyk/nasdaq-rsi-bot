# stock_bot.py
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
TARGET_SYMBOL = "NVDA"  # 매매할 종목 (엔비디아)
BUY_AMOUNT = "3000"     # 1회 매수 금액 (원)

def get_access_token():
    """한국투자증권 API 접근 토큰 발급"""
    headers = {"content-type": "application/json"}
    body = {
        "grant_type": "client_credentials",
        "appkey": APP_KEY,
        "appsecret": APP_SECRET
    }
    url = f"{URL_BASE}/oauth2/tokenP"
    res = requests.post(url, headers=headers, json=body)
    return res.json().get("access_token")

def get_balance(token):
    """현재 보유 중인 해당 종목의 소수점 주식 수량 조회"""
    headers = {
        "content-type": "application/json",
        "authorization": f"Bearer {token}",
        "appkey": APP_KEY,
        "appsecret": APP_SECRET,
        "tr_id": "TTTS3012R" # 해외주식 잔고 조회 TR ID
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
    
    # 보유 종목 중 TARGET_SYMBOL의 수량을 찾음
    if res.status_code == 200 and res.json().get("output1"):
        for item in res.json()["output1"]:
            if item["ovrs_pdno"] == TARGET_SYMBOL:
                return item["ord_psbl_qty"] # 매도 가능한 수량
    return "0"

def trade_fractional_stock(token, side, qty=""):
    """소수점 주식 매수/매도 주문 실행"""
    headers = {
        "content-type": "application/json",
        "authorization": f"Bearer {token}",
        "appkey": APP_KEY,
        "appsecret": APP_SECRET,
        "tr_id": "TTTS3071U" # 미국주식 소수점 주문 TR ID
    }
    
    # 매수(02)는 금액(BUY_AMOUNT) 기준, 매도(01)는 수량(qty) 기준
    ord_unpr = BUY_AMOUNT if side == "02" else ""
    ord_qty = "" if side == "02" else qty
    
    body = {
        "CANO": CANO,
        "ACNT_PRDT_CD": ACNT_PRDT_CD,
        "OVRS_EXCG_CD": "NAS",
        "PDNO": TARGET_SYMBOL,
        "ORD_QTY": ord_qty,
        "ORD_UNPR": ord_unpr,
        "SLL_BUY_DVSN_CD": side
    }
    url = f"{URL_BASE}/uapi/overseas-stock/v1/trading/order-rvsec"
    res = requests.post(url, headers=headers, json=body)
    print(f"주문 응답: {res.json().get('msg1')}")

def run_strategy():
    """RSI 확인 및 전략 실행"""
    token = get_access_token()
    print(f"[{datetime.now()}] {TARGET_SYMBOL} 주가 데이터를 확인합니다.")
    
    headers = {
        "content-type": "application/json",
        "authorization": f"Bearer {token}",
        "appkey": APP_KEY,
        "appsecret": APP_SECRET,
        "tr_id": "FHKST03030100"
    }
    params = {
        "AUTH": "", "EXCD": "NAS", "SYMB": TARGET_SYMBOL, 
        "GUBN": "0", "BYMD": "", "MODP": "0"
    }
    url = f"{URL_BASE}/uapi/overseas-price/v1/quotations/dailyprice"
    res = requests.get(url, headers=headers, params=params)
    data = res.json()
    
    if data.get('output2'):
        df = pd.DataFrame(data['output2'])
        df['close'] = df['clos'].astype(float)
        df = df.iloc[::-1] # 과거순 정렬
        
        # RSI 14 계산
        delta = df['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        df['rsi'] = 100 - (100 / (1 + rs))
        
        current_rsi = df['rsi'].iloc[-1]
        print(f"현재 {TARGET_SYMBOL}의 RSI 지수: {current_rsi:.2f}")
        
        # 매매 조건 판단
        if current_rsi <= 30:
            print("📉 RSI 30 이하 감지: 3,000원 소수점 매수를 진행합니다.")
            trade_fractional_stock(token, side="02")
        elif current_rsi >= 70:
            print("📈 RSI 70 이상 감지: 과매수 구간입니다.")
            held_qty = get_balance(token)
            if float(held_qty) > 0:
                print(f"보유 수량 {held_qty}주 전량 매도를 진행합니다.")
                trade_fractional_stock(token, side="01", qty=held_qty)
            else:
                print("보유 중인 주식이 없어 매도하지 않습니다.")
        else:
            print("안정 구간입니다. 관망합니다.")

if __name__ == "__main__":
    run_strategy()