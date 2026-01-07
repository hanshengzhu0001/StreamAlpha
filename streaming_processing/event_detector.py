"""
Event detection system for real-time market events
"""
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Any, Callable, Optional
from collections import defaultdict
from config import PRICE_CHANGE_THRESHOLD, SENTIMENT_THRESHOLD

logger = logging.getLogger(__name__)

class EventDetector:
    """Detects significant market events in real-time"""

    def __init__(self):
        self.price_history: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.sentiment_history: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.event_handlers: List[Callable] = []
        self.cooldown_period = 300  # 5 minutes cooldown between similar events

        # Track last event timestamps to prevent spam
        self.last_events: Dict[str, datetime] = {}

    def add_event_handler(self, handler: Callable):
        """Add a callback function for detected events"""
        self.event_handlers.append(handler)

    def add_price_data(self, symbol: str, price_data: Dict[str, Any]):
        """Add new price data for monitoring"""
        self.price_history[symbol].append({
            'timestamp': price_data.get('timestamp', datetime.now().timestamp()),
            'price': price_data.get('price'),
            'volume': price_data.get('volume', 0)
        })

        # Keep only recent data (last 24 hours)
        cutoff = datetime.now().timestamp() - 86400
        self.price_history[symbol] = [
            p for p in self.price_history[symbol]
            if p['timestamp'] > cutoff
        ]

        # Check for price movement events
        self._check_price_events(symbol)

    def add_sentiment_data(self, symbol: str, sentiment_data: Dict[str, Any]):
        """Add new sentiment data for monitoring"""
        self.sentiment_history[symbol].append({
            'timestamp': sentiment_data.get('timestamp', datetime.now().timestamp()),
            'sentiment': sentiment_data.get('sentiment'),
            'confidence': sentiment_data.get('confidence', 0.0),
            'scores': sentiment_data.get('scores', {})
        })

        # Keep only recent data (last 24 hours)
        cutoff = datetime.now().timestamp() - 86400
        self.sentiment_history[symbol] = [
            s for s in self.sentiment_history[symbol]
            if s['timestamp'] > cutoff
        ]

        # Check for sentiment events
        self._check_sentiment_events(symbol)

    def _check_price_events(self, symbol: str):
        """Check for significant price movement events"""
        prices = self.price_history[symbol]
        if len(prices) < 2:
            return

        # Get current and previous prices
        current = prices[-1]
        previous = prices[-2]

        current_price = current['price']
        previous_price = previous['price']

        if not current_price or not previous_price:
            return

        # Calculate percentage change
        price_change_pct = ((current_price - previous_price) / previous_price) * 100

        # Check if change exceeds threshold
        if abs(price_change_pct) >= PRICE_CHANGE_THRESHOLD:
            event_type = "price_spike_up" if price_change_pct > 0 else "price_spike_down"

            # Check cooldown
            event_key = f"{event_type}_{symbol}"
            if self._is_event_allowed(event_key):
                event = {
                    'type': event_type,
                    'symbol': symbol,
                    'timestamp': current['timestamp'],
                    'price_change_pct': price_change_pct,
                    'current_price': current_price,
                    'previous_price': previous_price,
                    'volume': current.get('volume', 0),
                    'severity': 'high' if abs(price_change_pct) >= PRICE_CHANGE_THRESHOLD * 2 else 'medium'
                }

                self._trigger_event(event)
                self.last_events[event_key] = datetime.now()

    def _check_sentiment_events(self, symbol: str):
        """Check for significant sentiment change events"""
        sentiments = self.sentiment_history[symbol]
        if len(sentiments) < 1:
            return

        current = sentiments[-1]
        sentiment_score = self._sentiment_to_score(current['sentiment'])

        # Check if sentiment is very negative
        if sentiment_score <= SENTIMENT_THRESHOLD:
            event_type = "negative_sentiment_spike"

            # Check cooldown
            event_key = f"{event_type}_{symbol}"
            if self._is_event_allowed(event_key):
                event = {
                    'type': event_type,
                    'symbol': symbol,
                    'timestamp': current['timestamp'],
                    'sentiment': current['sentiment'],
                    'confidence': current['confidence'],
                    'scores': current['scores'],
                    'severity': 'high' if sentiment_score <= SENTIMENT_THRESHOLD * 1.5 else 'medium'
                }

                self._trigger_event(event)
                self.last_events[event_key] = datetime.now()

    def _sentiment_to_score(self, sentiment: str) -> float:
        """Convert sentiment label to numerical score"""
        mapping = {
            'positive': 1.0,
            'neutral': 0.0,
            'negative': -1.0
        }
        return mapping.get(sentiment.lower(), 0.0)

    def _is_event_allowed(self, event_key: str) -> bool:
        """Check if event is allowed based on cooldown period"""
        if event_key not in self.last_events:
            return True

        time_since_last = datetime.now() - self.last_events[event_key]
        return time_since_last.total_seconds() >= self.cooldown_period

    def _trigger_event(self, event: Dict[str, Any]):
        """Trigger event to all registered handlers"""
        logger.info(f"Event detected: {event['type']} for {event['symbol']}")

        for handler in self.event_handlers:
            try:
                asyncio.create_task(handler(event))
            except Exception as e:
                logger.error(f"Error in event handler: {e}")

    def add_technical_event(self, symbol: str, indicators: Dict[str, Any]):
        """Check for technical indicator-based events"""
        signals = indicators.get('signals', {})

        # RSI overbought/oversold events
        rsi_signal = signals.get('rsi')
        if rsi_signal in ['overbought', 'oversold']:
            event_type = f"rsi_{rsi_signal}"

            event_key = f"{event_type}_{symbol}"
            if self._is_event_allowed(event_key):
                event = {
                    'type': event_type,
                    'symbol': symbol,
                    'timestamp': datetime.now().timestamp(),
                    'rsi_value': indicators['indicators'].get('rsi'),
                    'severity': 'medium'
                }

                self._trigger_event(event)
                self.last_events[event_key] = datetime.now()

        # MACD crossover events
        macd_signal = signals.get('macd')
        if macd_signal in ['bullish', 'bearish']:
            event_type = f"macd_crossover_{macd_signal}"

            event_key = f"{event_type}_{symbol}"
            if self._is_event_allowed(event_key):
                event = {
                    'type': event_type,
                    'symbol': symbol,
                    'timestamp': datetime.now().timestamp(),
                    'macd_value': indicators['indicators'].get('macd'),
                    'signal_value': indicators['indicators'].get('macd_signal'),
                    'severity': 'medium'
                }

                self._trigger_event(event)
                self.last_events[event_key] = datetime.now()

    def get_recent_events(self, symbol: Optional[str] = None, hours: int = 24) -> List[Dict[str, Any]]:
        """Get recent events, optionally filtered by symbol"""
        # This would require storing events in a database/cache
        # For now, return empty list as events are handled in real-time
        return []

    def get_event_statistics(self) -> Dict[str, Any]:
        """Get statistics about detected events"""
        return {
            'total_events_tracked': len(self.last_events),
            'active_cooldowns': len([
                k for k, v in self.last_events.items()
                if (datetime.now() - v).total_seconds() < self.cooldown_period
            ]),
            'symbols_monitored': list(set(
                symbol for symbol in self.price_history.keys()
            ) | set(
                symbol for symbol in self.sentiment_history.keys()
            )),
            'cooldown_period_seconds': self.cooldown_period
        }

# Global instance
_event_detector = None

def get_event_detector() -> EventDetector:
    """Get global event detector instance"""
    global _event_detector
    if _event_detector is None:
        _event_detector = EventDetector()
    return _event_detector

async def handle_price_event(event: Dict[str, Any]):
    """Default handler for price events - logs the event"""
    logger.info(f"Price Event: {event['type']} for {event['symbol']}: "
               f"{event['price_change_pct']:.2f}% change")

async def handle_sentiment_event(event: Dict[str, Any]):
    """Default handler for sentiment events - logs the event"""
    logger.info(f"Sentiment Event: {event['type']} for {event['symbol']}: "
               f"{event['sentiment']} (confidence: {event['confidence']:.2f})")

async def handle_technical_event(event: Dict[str, Any]):
    """Default handler for technical events - logs the event"""
    logger.info(f"Technical Event: {event['type']} for {event['symbol']}")

if __name__ == "__main__":
    # Test event detection
    async def test():
        logging.basicConfig(level=logging.INFO)

        detector = EventDetector()

        # Add test handlers
        detector.add_event_handler(handle_price_event)
        detector.add_event_handler(handle_sentiment_event)
        detector.add_event_handler(handle_technical_event)

        # Simulate price movements
        print("Testing price events...")
        detector.add_price_data('AAPL', {'timestamp': datetime.now().timestamp(), 'price': 150.0})
        detector.add_price_data('AAPL', {'timestamp': datetime.now().timestamp() + 1, 'price': 157.5})  # 5% increase

        # Simulate sentiment
        print("Testing sentiment events...")
        detector.add_sentiment_data('AAPL', {
            'timestamp': datetime.now().timestamp(),
            'sentiment': 'negative',
            'confidence': 0.8,
            'scores': {'positive': 0.1, 'negative': 0.8, 'neutral': 0.1}
        })

        # Wait for async handlers
        await asyncio.sleep(1)

        print(f"Event statistics: {detector.get_event_statistics()}")

    asyncio.run(test())
