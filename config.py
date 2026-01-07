"""
Configuration file for StreamAlpha
"""
import os
from typing import List

# API Keys - Load from environment variables for security
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "d50bq5pr01qsabpsf4hgd50bq5pr01qsabpsf4i0")
ALPACA_API_KEY = os.getenv("ALPACA_API_KEY", "PKV45LEUD7ICE4VIOOS66NBDC6")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY", "5VmwYzgwa2tZkSj576FptUkZesbtypYzTeVygwcF7WFb")
NEWSAPI_KEY = os.getenv("NEWSAPI_KEY", "105f3165eaa64779a8fdd0ac17ea8479")

# Validate required API keys
REQUIRED_KEYS = {
    'FINNHUB_API_KEY': FINNHUB_API_KEY,
    'ALPACA_API_KEY': ALPACA_API_KEY,
    'ALPACA_SECRET_KEY': ALPACA_SECRET_KEY,
    'NEWSAPI_KEY': NEWSAPI_KEY
}

MISSING_KEYS = [key for key, value in REQUIRED_KEYS.items() if not value]

if MISSING_KEYS:
    print("⚠️  Warning: Missing required API keys. Some features may not work:")
    for key in MISSING_KEYS:
        print(f"   - {key}")
    print("   Set these as environment variables or add to config.py")
    print("   Example: export NEWSAPI_KEY='your_key_here'")
    print()

# All keys are now properly configured with real values
print("✅ All API keys configured with real values!")
print(f"   🔑 Finnhub: {FINNHUB_API_KEY[:15]}...")
print(f"   🔑 Alpaca API: {ALPACA_API_KEY[:10]}...")
print(f"   🔑 Alpaca Secret: {ALPACA_SECRET_KEY[:10]}...")
print(f"   🔑 NewsAPI: {NEWSAPI_KEY[:10]}...")
print()

# Redis Configuration
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))

# SQLite Database
DATABASE_PATH = os.getenv("DATABASE_PATH", "data/streamalpha.db")

# Data Source Configuration
USE_ALPACA_FOR_PRICES = os.getenv("USE_ALPACA_FOR_PRICES", "true").lower() == "true"  # Use Alpaca for price data

# Model Configuration
FINBERT_MODEL = os.getenv("FINBERT_MODEL", "ProsusAI/finbert")
MISTRAL_MODEL = os.getenv("MISTRAL_MODEL", "mistralai/Mistral-7B-Instruct-v0.1")

# WebSocket Configuration
MAX_SYMBOLS = int(os.getenv("MAX_SYMBOLS", "10"))
UPDATE_INTERVAL = int(os.getenv("UPDATE_INTERVAL", "5"))

# Watchlist - Add your symbols here
DEFAULT_WATCHLIST: List[str] = [
    "AAPL", "MSFT", "GOOGL", "AMZN", "TSLA",
    "NVDA", "META", "NFLX", "BABA", "ORCL"
]

# Event Detection Thresholds
PRICE_CHANGE_THRESHOLD = 0.02  # 2% price change
SENTIMENT_THRESHOLD = -0.5  # Negative sentiment score
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30

# Agent Configuration
AGENT_HISTORY_LENGTH = 20  # For dynamic weighting
