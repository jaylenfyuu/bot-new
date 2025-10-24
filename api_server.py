# Import library untuk server API
from flask import Flask, jsonify, request
from flask_cors import CORS
from datetime import datetime

# (DIPERBARUI) Import file bot Stochastic yang baru
import bot_stockity_stoch as bot 

# --- Konfigurasi Server ---
app = Flask(__name__)
CORS(app) 

# ==============================================================================
# ENDPOINT API YANG DIPERBARUI
# ==============================================================================
@app.route('/api/get_signal')
def get_signal_api():
    """
    Endpoint yang akan dipanggil oleh JavaScript.
    (DIPERBARUI) Sekarang menerima parameter 'coin' dan 'tf' dari URL
    Contoh: /api/get_signal?coin=ethereum&tf=5m
    """
    try:
        # 1. Ambil parameter dari request URL
        coin_id = request.args.get('coin', 'bitcoin') # Default ke bitcoin
        timeframe = request.args.get('tf', '1m')      # Default ke 1m
        
        print(f"[{datetime.now()}] Menerima panggilan API untuk: {coin_id} {timeframe}")
        
        # 2. Panggil fungsi utama dari bot baru dengan parameter
        hasil = bot.get_stockity_signal(coin_id, timeframe)
        
        if "error" in hasil:
            return jsonify(hasil), 500

        # 3. Kembalikan hasil dalam format JSON
        return jsonify(hasil)

    except Exception as e:
        print(f"[ERROR di API]: {e}")
        return jsonify({"error": str(e)}), 500

# ==============================================================================
# UNTUK MENJALANKAN SERVER
# ==============================================================================
if __name__ == "__main__":
    print(f"Server API untuk Bot Simulasi dimulai di http://127.0.0.1:5000")
    print("Menggunakan Bot: Stockity Stochastic (Multi-Coin, Multi-Timeframe)")
    print("Jalankan file ini, BUKAN file bot secara langsung.")
    app.run(debug=True, port=5000)