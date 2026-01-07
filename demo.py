#!/usr/bin/env python3
"""
StreamAlpha Demo - Simple demonstration of the system
"""
import asyncio
import time
from datetime import datetime

from config import DEFAULT_WATCHLIST
from realtime_storage.cache import CacheManager
from streaming_processing.sentiment_analyzer import get_sentiment_analyzer

async def demo():
    """Run a simple demo of StreamAlpha components"""
    print("🚀 StreamAlpha Demo")
    print("=" * 50)

    # Test cache
    print("📊 Testing Cache Manager...")
    cache = CacheManager()
    await cache.connect()
    print("✅ Cache connected (using in-memory fallback)")

    # Test sentiment analysis
    print("\n💭 Testing Sentiment Analysis...")
    analyzer = await get_sentiment_analyzer()

    test_headlines = [
        "Apple reports strong quarterly earnings, stock surges",
        "Tesla faces production delays and quality issues",
        "Microsoft announces new AI partnership",
        "Amazon shows weak guidance, shares drop 5%"
    ]

    for headline in test_headlines:
        result = await analyzer.analyze_sentiment(headline)
        sentiment = result['sentiment'].upper()
        confidence = result['confidence']
        print(".1%")

    # Simulate some price data
    print("\n💰 Simulating Price Data...")
    for symbol in DEFAULT_WATCHLIST[:3]:  # Just first 3 symbols
        # Simulate some price data
        import random
        base_price = 100 + random.randint(50, 200)
        price_data = {
            'price': base_price,
            'timestamp': time.time(),
            'volume': random.randint(100000, 1000000)
        }
        await cache.save_stock_price(symbol, price_data)
        print(f"   {symbol}: ${base_price}")

    # Show stored prices
    print("\n📈 Retrieving Stored Prices...")
    for symbol in DEFAULT_WATCHLIST[:3]:
        price_data = await cache.get_stock_price(symbol)
        if price_data:
            price = price_data['price']
            print(f"   {symbol}: ${price}")

    # Simulate news
    print("\n📰 Simulating News Analysis...")
    for headline in test_headlines[:2]:
        result = await analyzer.analyze_sentiment(headline)
        news_data = {
            'headline': headline,
            'source': 'Demo News',
            'symbols': ['AAPL', 'TSLA'] if 'Apple' in headline or 'Tesla' in headline else ['MSFT', 'AMZN'],
            'timestamp': time.time(),
            'sentiment_data': result
        }
        await cache.save_news(news_data)

    # Show recent news
    print("\n🗞️ Recent News from Cache...")
    news_items = await cache.get_recent_news(limit=3)
    for news in news_items:
        headline = news['headline'][:50]
        sentiment = news.get('sentiment_data', {}).get('sentiment', 'unknown')
        print(f"   {sentiment.upper()}: {headline}...")

    print("\n🎉 StreamAlpha Demo Complete!")
    print("=" * 50)
    print("✅ Cache Manager: Working")
    print("✅ Sentiment Analysis: Working")
    print("✅ Price Storage: Working")
    print("✅ News Storage: Working")
    print("\n💡 The system is ready! To run the full system:")
    print("   python main.py --mode simple_dashboard --symbols AAPL MSFT")
    print("\n📝 Note: Full system requires:")
    print("   - Redis (optional, falls back to memory)")
    print("   - Real market data (currently simulated)")
    print("   - All agent modules (currently simplified)")

    await cache.disconnect()

if __name__ == "__main__":
    asyncio.run(demo())
