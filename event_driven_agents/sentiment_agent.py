"""
Sentiment Agent - Analyzes news sentiment and provides trading signals
"""
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

from streaming_processing.sentiment_analyzer import get_sentiment_analyzer, analyze_news_sentiment
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

@dataclass
class SentimentSignal:
    """Sentiment analysis signal"""
    symbol: str
    sentiment: str
    confidence: float
    recommendation: str
    reasoning: str
    evidence: List[str]
    timestamp: float

class SentimentAgent:
    """Agent that analyzes news sentiment and generates trading signals"""

    def __init__(self,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None):
        self.cache_manager = cache_manager or CacheManager()
        self.db_manager = db_manager or DatabaseManager()
        self.sentiment_analyzer = None
        self.sentiment_history: Dict[str, List[Dict[str, Any]]] = {}
        self.signal_threshold = 0.6  # Minimum confidence for strong signals

    async def initialize(self):
        """Initialize the sentiment agent"""
        logger.info("Initializing Sentiment Agent...")

        await self.cache_manager.connect()
        from streaming_processing.sentiment_analyzer import get_sentiment_analyzer
        self.sentiment_analyzer = await get_sentiment_analyzer()

        logger.info("Sentiment Agent initialized")

    async def analyze_news(self, news_data: Dict[str, Any]) -> Optional[SentimentSignal]:
        """Analyze news and generate sentiment signal"""
        try:
            # Analyze sentiment
            sentiment_result = await analyze_news_sentiment(news_data)

            symbols = news_data.get('symbols', [])
            if not symbols:
                return None

            # Generate signal for each symbol
            signals = []
            for symbol in symbols:
                signal = await self._generate_signal(symbol, sentiment_result, news_data)
                if signal:
                    signals.append(signal)

            # Return the strongest signal
            if signals:
                return max(signals, key=lambda s: abs(self._sentiment_strength(s.sentiment)))

            return None

        except Exception as e:
            logger.error(f"Error analyzing news in sentiment agent: {e}")
            return None

    async def _generate_signal(self, symbol: str, sentiment_result: Dict[str, Any],
                              news_data: Dict[str, Any]) -> Optional[SentimentSignal]:
        """Generate trading signal based on sentiment analysis"""
        try:
            sentiment = sentiment_result['sentiment']
            confidence = sentiment_result['confidence']

            # Only generate signals for high-confidence sentiment
            if confidence < 0.5:
                return None

            # Determine recommendation based on sentiment
            if sentiment == 'positive' and confidence >= self.signal_threshold:
                recommendation = 'BUY'
                reasoning = f"Strong positive sentiment detected in news: {news_data.get('headline', '')[:100]}..."
            elif sentiment == 'negative' and confidence >= self.signal_threshold:
                recommendation = 'SELL'
                reasoning = f"Strong negative sentiment detected in news: {news_data.get('headline', '')[:100]}..."
            else:
                recommendation = 'HOLD'
                reasoning = f"Neutral sentiment or low confidence in news analysis"

            # Gather evidence
            evidence = [
                f"Sentiment: {sentiment} (confidence: {confidence:.2f})",
                f"Source: {news_data.get('source', 'Unknown')}",
                f"Headline: {news_data.get('headline', '')}",
                f"Summary: {news_data.get('summary', '')[:200]}..." if news_data.get('summary') else ""
            ]

            # Filter out empty evidence
            evidence = [e for e in evidence if e]

            signal = SentimentSignal(
                symbol=symbol,
                sentiment=sentiment,
                confidence=confidence,
                recommendation=recommendation,
                reasoning=reasoning,
                evidence=evidence,
                timestamp=datetime.now().timestamp()
            )

            # Store signal
            await self._store_signal(signal)

            return signal

        except Exception as e:
            logger.error(f"Error generating signal for {symbol}: {e}")
            return None

    async def get_recent_sentiment(self, symbol: str, hours: int = 24) -> List[Dict[str, Any]]:
        """Get recent sentiment analysis for a symbol"""
        try:
            cutoff = datetime.now().timestamp() - (hours * 3600)

            # Get from cache first
            news_items = await self.cache_manager.get_recent_news(symbol)
            sentiment_data = []

            for news in news_items:
                if news.get('timestamp', 0) > cutoff:
                    sentiment_info = news.get('sentiment_data', {})
                    if sentiment_info:
                        sentiment_data.append({
                            'timestamp': news['timestamp'],
                            'sentiment': sentiment_info.get('sentiment'),
                            'confidence': sentiment_info.get('confidence'),
                            'headline': news.get('headline')
                        })

            return sentiment_data

        except Exception as e:
            logger.error(f"Error getting recent sentiment for {symbol}: {e}")
            return []

    async def get_sentiment_summary(self, symbol: str, hours: int = 24) -> Dict[str, Any]:
        """Get sentiment summary for a symbol"""
        try:
            sentiment_data = await self.get_recent_sentiment(symbol, hours)

            if not sentiment_data:
                return {
                    'symbol': symbol,
                    'sentiment_score': 0.0,
                    'confidence_avg': 0.0,
                    'news_count': 0,
                    'dominant_sentiment': 'neutral'
                }

            # Calculate aggregate sentiment
            sentiment_scores = []
            confidences = []

            for item in sentiment_data:
                score = self._sentiment_to_score(item['sentiment'])
                sentiment_scores.append(score)
                confidences.append(item.get('confidence', 0.0))

            # Weighted average by confidence
            total_weight = sum(confidences)
            if total_weight > 0:
                weighted_score = sum(s * c for s, c in zip(sentiment_scores, confidences)) / total_weight
            else:
                weighted_score = sum(sentiment_scores) / len(sentiment_scores)

            avg_confidence = sum(confidences) / len(confidences)

            # Determine dominant sentiment
            dominant_sentiment = self._score_to_sentiment(weighted_score)

            return {
                'symbol': symbol,
                'sentiment_score': weighted_score,
                'confidence_avg': avg_confidence,
                'news_count': len(sentiment_data),
                'dominant_sentiment': dominant_sentiment,
                'time_period_hours': hours
            }

        except Exception as e:
            logger.error(f"Error getting sentiment summary for {symbol}: {e}")
            return {}

    def _sentiment_to_score(self, sentiment: str) -> float:
        """Convert sentiment to numerical score"""
        mapping = {
            'positive': 1.0,
            'neutral': 0.0,
            'negative': -1.0
        }
        return mapping.get(sentiment.lower(), 0.0)

    def _score_to_sentiment(self, score: float) -> str:
        """Convert numerical score to sentiment"""
        if score > 0.2:
            return 'positive'
        elif score < -0.2:
            return 'negative'
        else:
            return 'neutral'

    def _sentiment_strength(self, sentiment: str) -> float:
        """Get strength value for sentiment ranking"""
        mapping = {
            'positive': 1.0,
            'negative': -1.0,
            'neutral': 0.0
        }
        return mapping.get(sentiment.lower(), 0.0)

    async def _store_signal(self, signal: SentimentSignal):
        """Store signal in cache and database"""
        try:
            signal_data = {
                'timestamp': signal.timestamp,
                'symbol': signal.symbol,
                'agent_type': 'sentiment',
                'recommendation': signal.recommendation,
                'confidence': signal.confidence,
                'reasoning': signal.reasoning,
                'evidence': signal.evidence
            }

            # Store in cache
            await self.cache_manager.save_agent_signal(
                signal.symbol,
                'sentiment',
                signal_data
            )

            # Store in database
            if self.db_manager:
                self.db_manager.save_agent_recommendation(signal_data)

        except Exception as e:
            logger.error(f"Error storing sentiment signal: {e}")

    async def cleanup(self):
        """Cleanup resources"""
        if self.sentiment_analyzer:
            await self.sentiment_analyzer.cleanup()

# Global instance
_sentiment_agent = None

async def get_sentiment_agent() -> SentimentAgent:
    """Get global sentiment agent instance"""
    global _sentiment_agent
    if _sentiment_agent is None:
        _sentiment_agent = SentimentAgent()
        await _sentiment_agent.initialize()
    return _sentiment_agent

if __name__ == "__main__":
    # Test sentiment agent
    async def test():
        logging.basicConfig(level=logging.INFO)

        agent = SentimentAgent()
        await agent.initialize()

        # Test news analysis
        test_news = {
            'headline': 'Apple reports record quarterly profits, stock surges 5%',
            'summary': 'Apple Inc. reported better than expected earnings...',
            'symbols': ['AAPL'],
            'source': 'Bloomberg',
            'timestamp': datetime.now().timestamp()
        }

        signal = await agent.analyze_news(test_news)
        if signal:
            print(f"Signal generated: {signal.recommendation} for {signal.symbol}")
            print(f"Reasoning: {signal.reasoning}")
            print(f"Confidence: {signal.confidence}")
        else:
            print("No signal generated")

        await agent.cleanup()

    asyncio.run(test())
