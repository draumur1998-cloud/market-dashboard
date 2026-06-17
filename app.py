# -*- coding: utf-8 -*-
"""
금융시장 현황판 (로컬 실행용)
- 데이터: yfinance (야후 파이낸스) — 무료, 인증키 불필요
- 화면: Streamlit
- 실행: 터미널에서  streamlit run app.py
"""

import streamlit as st
import yfinance as yf
import pandas as pd
from streamlit_autorefresh import st_autorefresh
from datetime import datetime
from zoneinfo import ZoneInfo

# ──────────────────────────────────────────────
#  설정: 여기만 고치면 원하는 종목으로 바꿀 수 있습니다
# ──────────────────────────────────────────────
INDICES = {
    "코스피":    "^KS11",
    "코스닥":    "^KQ11",
    "S&P 500":  "^GSPC",
    "나스닥":    "^IXIC",
    "니케이225": "^N225",
    "항셍":      "^HSI",
}

FX = {
    "USD / KRW": "USDKRW=X",
    "EUR / KRW": "EURKRW=X",
    "JPY / KRW (100엔)": "JPYKRW=X",
    "CNY / KRW": "CNYKRW=X",
}
# 엔화는 관행상 100엔 기준으로 표시 (야후는 1엔 기준이라 ×100)
FX_MULT = {"JPYKRW=X": 100}

COMMODITIES = {
    "금 (Gold)":    "GC=F",
    "은 (Silver)":  "SI=F",
    "구리 (Copper)": "HG=F",
    "WTI 원유":     "CL=F",
    "우라늄 ETF":   "URA",   # Global X Uranium ETF
}

# 관심 종목 — 보유/관심 티커로 자유롭게 교체하세요.
# 한국: 종목코드 + ".KS"(코스피) 또는 ".KQ"(코스닥) / 미국: 그냥 티커
WATCHLIST = {
    "삼성전자":          "005930.KS",
    "SK하이닉스":        "000660.KS",
    "샌디스크":          "SNDK",
    "마이크론":          "MU",
    "마벨테크놀로지":     "MRVL",
    "로켓랩":            "RKLB",
    "엔비디아":          "NVDA",
    "구글":             "GOOGL",
}

CRYPTO = {
    "비트코인 (BTC)":  "BTC-USD",
    "이더리움 (ETH)":  "ETH-USD",
    "솔라나 (SOL)":    "SOL-USD",
    "리플 (XRP)":      "XRP-USD",
}

# 거래소 개장 시간 (현지시간 기준, 분 단위 / 0=자정)
EXCHANGES = [
    ("서울 · KRX",  "Asia/Seoul",       9 * 60,  15 * 60 + 30),
    ("도쿄 · TSE",  "Asia/Tokyo",       9 * 60,  15 * 60),
    ("런던 · LSE",  "Europe/London",    8 * 60,  16 * 60 + 30),
    ("뉴욕 · NYSE", "America/New_York", 9 * 60 + 30, 16 * 60),
]

# ──────────────────────────────────────────────
#  데이터 조회 (캐시: 같은 티커를 짧은 시간 안에 중복 요청하지 않도록)
# ──────────────────────────────────────────────
@st.cache_data(ttl=15, show_spinner=False)
def get_quote(ticker: str):
    """현재가, 전일 종가, 등락률을 반환. 실패 시 None."""
    tk = yf.Ticker(ticker)
    price = prev = None
    try:
        fi = tk.fast_info
        price = float(fi["lastPrice"])
        prev = float(fi["previousClose"])
    except Exception:
        pass
    if not price or not prev:
        try:
            h = tk.history(period="5d")
            if len(h) >= 2:
                price = float(h["Close"].iloc[-1])
                prev = float(h["Close"].iloc[-2])
            elif len(h) == 1:
                price = float(h["Close"].iloc[-1])
                prev = float(h["Open"].iloc[-1])
        except Exception:
            return None
    if not price or not prev:
        return None
    chg = price - prev
    pct = (chg / prev) * 100 if prev else 0.0
    return {"price": price, "prev": prev, "chg": chg, "pct": pct}


@st.cache_data(ttl=60, show_spinner=False)
def get_intraday(ticker: str):
    try:
        return yf.Ticker(ticker).history(period="1d", interval="5m")
    except Exception:
        return None


# ──────────────────────────────────────────────
#  화면 그리기 도우미
# ──────────────────────────────────────────────
def fmt(v, decimals=2):
    if v is None:
        return "—"
    return f"{v:,.{decimals}f}"


def render_cards(title, items, columns, decimals=2, krw_rate=None, multipliers=None):
    st.markdown(f"#### {title}")
    cols = st.columns(columns)
    multipliers = multipliers or {}
    for i, (name, ticker) in enumerate(items.items()):
        q = get_quote(ticker)
        col = cols[i % columns]
        with col:
            if q is None:
                st.metric(name, "—", "데이터 없음")
                continue
            price = q["price"] * multipliers.get(ticker, 1)
            # decimals=None 이면 금액 크기에 따라 자동 (원화 대형주는 0자리, 그 외 2자리)
            d = (0 if price >= 1000 else 2) if decimals is None else decimals
            price_str = fmt(price, d)
            # 암호화폐는 원화 환산으로 표시
            if krw_rate:
                price_str = f"₩{q['price'] * krw_rate:,.0f}"
            delta = f"{q['pct']:+.2f}%"
            st.metric(name, price_str, delta, delta_color=DELTA_COLOR)


# ──────────────────────────────────────────────
#  페이지 구성
# ──────────────────────────────────────────────
st.set_page_config(page_title="금융시장 현황판", page_icon="📊", layout="wide")

# 사이드바 — 갱신 주기 / 색상 방식
with st.sidebar:
    st.header("⚙️ 설정")
    refresh_sec = st.slider("자동 갱신 주기 (초)", 10, 120, 30, step=5)
    korea_color = st.toggle("한국식 색상 (상승=빨강)", value=True,
                            help="끄면 글로벌식(상승=초록)으로 표시됩니다.")
    st.caption("이 창을 열어두면 백그라운드에서 자동으로 갱신됩니다.")

# 한국 증시는 빨강=상승 / 파랑=하락 (글로벌과 반대)
DELTA_COLOR = "inverse" if korea_color else "normal"

# 자동 갱신 트리거: 일정 시간마다 페이지를 다시 실행
st_autorefresh(interval=refresh_sec * 1000, key="auto_refresh")

# 헤더
now_kst = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d %H:%M:%S")
left, right = st.columns([3, 1])
with left:
    st.title("Market Dashboard")
with right:
    st.markdown(
        f"<div style='text-align:right;padding-top:18px'>"
        f"<span style='color:#3ddc97'>● LIVE</span><br>"
        f"<span style='color:#8b97a7;font-size:13px'>갱신 {now_kst} KST</span></div>",
        unsafe_allow_html=True,
    )

# 1) 주요 지수
render_cards("📈 주요 지수", INDICES, columns=6)
st.divider()

# 2) 환율
render_cards("💱 환율 (원화 기준)", FX, columns=4, decimals=2, multipliers=FX_MULT)
st.divider()

# 3) 원자재
render_cards("🛢️ 원자재 · 테마", COMMODITIES, columns=5)
st.divider()

# 4) 관심 종목
render_cards("⭐ 관심 종목", WATCHLIST, columns=4, decimals=None)
st.divider()

# 5) 암호화폐 (원화 환산)
usd_krw = get_quote("USDKRW=X")
rate = usd_krw["price"] if usd_krw else None
render_cards("🪙 암호화폐 (원화 환산)", CRYPTO, columns=4, krw_rate=rate)
st.divider()

# 6) 당일 흐름 — 코스피 vs S&P 500 (장 시작 대비 % 변동)
st.markdown("#### 📉 당일 흐름 — KOSPI vs S&P 500")
st.caption("각 지수의 장 시작 시점을 0%로 맞춰, 절대 수치 대신 변동폭(%)을 비교합니다.")

def pct_from_open(ticker):
    """장중 분봉을 '시작 대비 % 변동'으로 변환 (절대값 스케일 차이를 제거)."""
    h = get_intraday(ticker)
    if h is None or h.empty:
        return None
    close = h["Close"].dropna()
    if close.empty:
        return None
    base = close.iloc[0]
    return ((close / base - 1) * 100).reset_index(drop=True)

k = pct_from_open("^KS11")
s = pct_from_open("^GSPC")
if k is None and s is None:
    st.info("당일 분봉 데이터를 불러오지 못했습니다. (장 시작 전이거나 휴장일 수 있습니다.)")
else:
    chart_df = pd.DataFrame({"KOSPI (%)": k, "S&P 500 (%)": s})
    st.line_chart(chart_df, height=320)

st.divider()

# 7) 세계 거래소 개장 현황
st.markdown("#### 🌍 세계 거래소")
ex_cols = st.columns(len(EXCHANGES))
for col, (name, tz, open_min, close_min) in zip(ex_cols, EXCHANGES):
    local = datetime.now(ZoneInfo(tz))
    mins = local.hour * 60 + local.minute
    is_weekday = local.weekday() < 5  # 월~금
    is_open = is_weekday and open_min <= mins < close_min
    badge = "🟢 개장" if is_open else "🔴 마감"
    with col:
        st.markdown(
            f"**{name}**<br>"
            f"<span style='font-size:22px;font-family:monospace'>{local.strftime('%H:%M:%S')}</span><br>"
            f"{badge}",
            unsafe_allow_html=True,
        )

# 푸터
st.caption(
    "데이터 출처: Yahoo Finance (15~20분 지연될 수 있음). "
    "투자 판단의 근거가 아닌 참고용 정보입니다."
)
