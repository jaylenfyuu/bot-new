"""
bot_stockity_stoch.py
Versi refactor untuk di-import oleh API server.
(DIPERBARUI) Sekarang mendukung multi-coin dan multi-timeframe.
"""

import os
import time
import sys
import traceback
from datetime import datetime
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
import certifi
import pandas as pd
from ta.momentum import StochasticOscillator
from dotenv import load_dotenv

# load .env bila ada (opsional)
load_dotenv()

# ---------- Konfigurasi ----------
VS_CURRENCY = "usd"
API_KEY = os.getenv("COINGECKO_API_KEY")
LIMIT_POINTS = 1440 # Ambil lebih banyak data (1440 poin 1m = 1 hari)
REQUEST_TIMEOUT = 10
RETRY_TOTAL = 3
RETRY_BACKOFF_FACTOR = 0.5
# ----------------------------------

COINGECKO_URL_BASE = "https://api.coingecko.com/api/v3/coins/"

def create_session():
    session = requests.Session()
    retries = Retry(
        total=RETRY_TOTAL,
        backoff_factor=RETRY_BACKOFF_FACTOR,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"]
    )
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session

session = create_session()

def get_data_coingecko(coin_id="bitcoin", timeframe="1m"):
    """
    (DIPERBARUI) Mengambil data berdasarkan coin_id dan timeframe.
    """
    params = {"vs_currency": VS_CURRENCY}
    headers = {}
    if API_KEY:
        headers["x-cg-pro-api-key"] = API_KEY

    # Tentukan parameter 'days' berdasarkan timeframe
    if timeframe in ["1m", "5m", "15m"]:
        params["days"] = "1" # Data 1-menit (granularity 1-5m)
    elif timeframe == "1h":
        params["days"] = "7" # Data per jam
    else:
        params["days"] = "1" # Default

    url = f"{COINGECKO_URL_BASE}{coin_id}/market_chart"
    
    try:
        resp = session.get(url, params=params, timeout=REQUEST_TIMEOUT, headers=headers, verify=certifi.where())
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.SSLError:
        print("Peringatan SSL Error, mencoba tanpa verifikasi (verify=False)...")
        resp = session.get(url, params=params, timeout=REQUEST_TIMEOUT, headers=headers, verify=False)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        raise

    prices = data.get("prices", [])
    if not prices:
        raise ValueError(f"Tidak ada data harga dari CoinGecko untuk {coin_id}")

    df = pd.DataFrame(prices, columns=["time", "close"])
    df["time"] = pd.to_datetime(df["time"], unit="ms")
    df = df.set_index("time") # Set time sebagai index untuk resampling

    # --- Resampling Data untuk Timeframe 5m dan 15m ---
    # CoinGecko free API hanya memberi data 1m (untuk 1 hari) atau 1h (untuk >1 hari)
    # Kita harus resample data 1m untuk "mensimulasikan" 5m dan 15m.
    if timeframe in ["5m", "15m"]:
        rule = '5T' if timeframe == '5m' else '15T'
        # 'T' artinya menit. Resample data ke 5 atau 15 menit.
        # .ohlc() akan membuat kolom open, high, low, close
        resampled_df = df['close'].resample(rule).ohlc()
        resampled_df = resampled_df.dropna() # Hapus baris yg tidak lengkap
        df = resampled_df
    
    # Jika 1h atau 1m, kita tidak perlu resample, tapi perlu buat kolom OHLC
    else:
        df["open"] = df["close"].shift(1)
        df["high"] = df[["open", "close"]].max(axis=1) * 1.0006 # Buat high/low palsu
        df["low"]  = df[["open", "close"]].min(axis=1) * 0.9994
        df = df.dropna()
        
    df["volume"] = 0.0 # Volume tidak digunakan oleh Stochastic
    df = df.reset_index() # Kembalikan 'time' sebagai kolom
    
    return df.tail(240) # Hanya gunakan 240 baris terakhir untuk kalkulasi

def compute_stochastic(df, window=14, smooth_window=3):
    stoch = StochasticOscillator(high=df['high'], low=df['low'], close=df['close'],
                                 window=window, smooth_window=smooth_window)
    df = df.copy()
    df['stoch'] = stoch.stoch()
    df['stoch_signal'] = stoch.stoch_signal()
    return df

def decide_signal(last_row):
    s = last_row.get('stoch')
    if pd.isna(s):
        return "⏸ WAIT (no data)"
    try:
        s = float(s)
    except:
        return "⏸ WAIT (invalid)"
    if s < 20:
        return "📈 BUY"
    elif s > 80:
        return "📉 SELL"
    else:
        return "⏸ WAIT"

# ==============================================================================
# FUNGSI UTAMA BARU (UNTUK DI-PANGGIL OLEH API)
# ==============================================================================
def get_stockity_signal(coin_id, timeframe):
    """
    (DIPERBARUI) Fungsi utama yang menerima coin_id dan timeframe.
    """
    try:
        df = get_data_coingecko(coin_id, timeframe)
        df = compute_stochastic(df, window=14, smooth_window=3)
        
        if df.empty:
            raise ValueError(f"Tidak ada data tersisa setelah diproses untuk {coin_id} {timeframe}")
            
        last = df.iloc[-1]
        signal = decide_signal(last)
        
        # Kembalikan dictionary agar bisa dibaca server API
        return {
            "status": "success",
            "simbol": coin_id.upper(),
            "sinyal": signal,
            "harga_sekarang": f"{last['close']:,.2f}",
            "timeframe": timeframe.upper(), # Kembalikan timeframe yg diminta
            "waktu_data": last['time'].isoformat(),
            "stochastic_value": f"{last['stoch']:.2f}"
        }
    except Exception as e:
        print(f"[ERROR di bot_stockity_stoch]: {e}")
        traceback.print_exc()
        return {"error": str(e), "sinyal": "Error"}