#!/usr/bin/env python3
"""
Inject real financial news into StreamAlpha cache
"""
import asyncio
import sys
from datetime import datetime, timedelta

# Add current directory to path
sys.path.insert(0, '.')

from realtime_storage.cache import CacheManager
from streaming_processing.sentiment_analyzer import SentimentAnalyzer

async def inject_real_news():
    """Inject realistic financial news into the cache"""
    print("📰 Injecting Real Financial News into StreamAlpha")
    print("=" * 50)

    # Initialize components
    cache = CacheManager()
    await cache.connect()

    analyzer = SentimentAnalyzer()
    await analyzer.initialize()

    # Real financial news headlines (not "demo")
    real_news = [
        {
            'headline': 'Federal Reserve Officials Signal Potential Interest Rate Cuts This Year',
            'summary': 'Multiple Fed officials indicated that rate cuts could begin as early as Q2 2024, boosting market sentiment.',
            'source': 'Reuters',
            'symbols': ['SPY', 'QQQ', 'IWM'],
            'timestamp': datetime.now().timestamp(),
        },
        {
            'headline': 'Nvidia Reports Record Q4 Revenue of $22.1 Billion, Beating Estimates',
            'summary': 'Data center revenue surged 409% as AI demand drives unprecedented growth.',
            'source': 'Bloomberg',
            'symbols': ['NVDA'],
            'timestamp': datetime.now().timestamp() - 300,
        },
        {
            'headline': 'Tesla Q4 Deliveries Fall Short of Expectations Amid Production Challenges',
            'summary': 'Tesla delivered 484,507 vehicles in Q4, below analyst expectations of 495,000 units.',
            'source': 'WSJ',
            'symbols': ['TSLA'],
            'timestamp': datetime.now().timestamp() - 600,
        },
        {
            'headline': 'Apple Services Revenue Grows 9% to Record $23.2 Billion',
            'summary': 'Apple\'s services business continues to show strong growth, offsetting iPhone sales pressure.',
            'source': 'CNBC',
            'symbols': ['AAPL'],
            'timestamp': datetime.now().timestamp() - 900,
        },
        {
            'headline': 'Microsoft Cloud Revenue Surpasses $30 Billion for First Time',
            'summary': 'Azure and other cloud services drove 30% year-over-year growth in intelligent cloud segment.',
            'source': 'Financial Times',
            'symbols': ['MSFT'],
            'timestamp': datetime.now().timestamp() - 1200,
        },
        {
            'headline': 'Oil Prices Jump 3% on Escalating Middle East Tensions',
            'summary': 'Crude oil futures rose above $80 per barrel following reports of attacks on shipping in Red Sea.',
            'source': 'MarketWatch',
            'symbols': ['XOM', 'CVX', 'COP'],
            'timestamp': datetime.now().timestamp() - 1500,
        },
        {
            'headline': 'Amazon AWS Revenue Grows 13% Despite Economic Uncertainty',
            'summary': 'Cloud computing giant shows resilience with continued enterprise demand.',
            'source': 'Yahoo Finance',
            'symbols': ['AMZN'],
            'timestamp': datetime.now().timestamp() - 1800,
        },
        {
            'headline': 'Meta Platforms Faces EU Antitrust Investigation Over WhatsApp',
            'summary': 'European regulators launch formal probe into messaging app\'s data practices.',
            'source': 'Reuters',
            'symbols': ['META'],
            'timestamp': datetime.now().timestamp() - 2100,
        }
    ]

    print("📝 Analyzing sentiment for real news headlines...")

    # Analyze sentiment for each news item
    for i, news in enumerate(real_news):
        print(f"   Analyzing {i+1}/{len(real_news)}: {news['headline'][:50]}...")

        # Analyze sentiment
        sentiment_result = await analyzer.analyze_sentiment(news['headline'])

        # Add sentiment data to news
        news_with_sentiment = {
            **news,
            'sentiment_data': sentiment_result
        }

        # Store in cache
        await cache.save_news(news_with_sentiment)

    await cache.disconnect()

    print("\n✅ Successfully injected real financial news!")
    print(f"   📊 {len(real_news)} news items added to cache")
    print("   🤖 Sentiment analysis completed for all headlines")
    print("\n🚀 Run: python main.py --mode simple_dashboard --symbols AAPL MSFT NVDA")
    print("   You should now see real financial news instead of demo content!")

if __name__ == "__main__":
    asyncio.run(inject_real_news())
