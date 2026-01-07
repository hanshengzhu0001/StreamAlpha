"""
Real-time processing engine that coordinates sentiment analysis,
technical indicators, and event detection
"""
import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional
from config import UPDATE_INTERVAL

# Import components with error handling
try:
    from .sentiment_analyzer import get_sentiment_analyzer, analyze_news_sentiment
    SENTIMENT_AVAILABLE = True
except ImportError as e:
    logging.warning(f"Sentiment analysis not available: {e}")
    SENTIMENT_AVAILABLE = False
    get_sentiment_analyzer = None
    analyze_news_sentiment = None

try:
    from .technical_indicators import get_technical_indicators
    TECHNICAL_AVAILABLE = True
except ImportError as e:
    logging.warning(f"Technical indicators not available: {e}")
    TECHNICAL_AVAILABLE = False
    get_technical_indicators = None

try:
    from .event_detector import get_event_detector
    EVENT_AVAILABLE = True
except ImportError as e:
    logging.warning(f"Event detector not available: {e}")
    EVENT_AVAILABLE = False
    get_event_detector = None
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

class ProcessingEngine:
    """Real-time processing engine for market data"""

    def __init__(self,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None):
        self.cache_manager = cache_manager or CacheManager()
        self.db_manager = db_manager or DatabaseManager()

        self.sentiment_analyzer = None

        # Initialize technical indicators
        if TECHNICAL_AVAILABLE and get_technical_indicators:
            try:
                self.technical_indicators = get_technical_indicators()
                logger.info("✅ Technical indicators initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize technical indicators: {e}")
                logger.info("📊 Continuing without technical analysis")
                self.technical_indicators = None
        else:
            logger.info("📊 Technical indicators not available")
            self.technical_indicators = None
            logger.warning(f"Failed to initialize technical indicators: {e}")
            logger.info("📊 Continuing without technical analysis")
            self.technical_indicators = None
        # Initialize event detector
        if EVENT_AVAILABLE and get_event_detector:
            try:
                self.event_detector = get_event_detector()
                logger.info("✅ Event detector initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize event detector: {e}")
                logger.info("📢 Continuing without event detection")
                self.event_detector = None
        else:
            logger.info("📢 Event detector not available")
            self.event_detector = None

        self.running = False
        self.watchlist: List[str] = []
        self.last_processed_timestamps: Dict[str, float] = {}

    async def initialize(self):
        """Initialize the processing engine"""
        logger.info("Initializing processing engine...")

        # Connect to cache
        await self.cache_manager.connect()

        # Initialize sentiment analyzer
        if SENTIMENT_AVAILABLE and get_sentiment_analyzer:
            try:
                self.sentiment_analyzer = await get_sentiment_analyzer()
                logger.info("✅ Sentiment analyzer initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize sentiment analyzer: {e}")
                logger.info("📝 Continuing without sentiment analysis")
                self.sentiment_analyzer = None
        else:
            logger.info("📝 Sentiment analysis not available")
            self.sentiment_analyzer = None

        # Setup event handlers if available
        if self.event_detector:
            self.event_detector.add_event_handler(self._handle_market_event)

        # Get initial watchlist
        self.watchlist = await self.cache_manager.get_watchlist()
        if not self.watchlist:
            from config import DEFAULT_WATCHLIST
            self.watchlist = DEFAULT_WATCHLIST

        logger.info(f"Processing engine initialized for {len(self.watchlist)} symbols")

    async def start_processing(self):
        """Start the processing loop"""
        self.running = True
        logger.info("Starting processing engine...")

        # Start background processing tasks
        tasks = [
            asyncio.create_task(self._process_price_data()),
            asyncio.create_task(self._process_news_data()),
            asyncio.create_task(self._calculate_technical_indicators())
        ]

        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            logger.error(f"Error in processing engine: {e}")
        finally:
            self.running = False

    async def stop_processing(self):
        """Stop the processing engine"""
        self.running = False
        logger.info("Stopping processing engine...")

        # Cleanup
        if self.sentiment_analyzer:
            await self.sentiment_analyzer.cleanup()

    async def _process_price_data(self):
        """Process price data from cache"""
        while self.running:
            try:
                # Get latest prices for all symbols
                for symbol in self.watchlist:
                    price_data = await self.cache_manager.get_stock_price(symbol)
                    if price_data:
                        await self._handle_price_update(symbol, price_data)

                # Update watchlist periodically
                self.watchlist = await self.cache_manager.get_watchlist() or self.watchlist

                await asyncio.sleep(UPDATE_INTERVAL)

            except Exception as e:
                logger.error(f"Error processing price data: {e}")
                await asyncio.sleep(5)

    async def _process_news_data(self):
        """Process news data from cache"""
        while self.running:
            try:
                # Get recent news
                news_items = await self.cache_manager.get_recent_news()

                for news_item in news_items:
                    # Check if we've already processed this news
                    news_id = news_item.get('id')
                    if news_id and news_id in self.last_processed_timestamps:
                        continue

                    await self._handle_news_update(news_item)

                    # Mark as processed
                    if news_id:
                        self.last_processed_timestamps[news_id] = datetime.now().timestamp()

                await asyncio.sleep(UPDATE_INTERVAL * 2)  # Process news less frequently

            except Exception as e:
                logger.error(f"Error processing news data: {e}")
                await asyncio.sleep(5)

    async def _calculate_technical_indicators(self):
        """Calculate technical indicators periodically"""
        while self.running:
            try:
                for symbol in self.watchlist:
                    await self._update_technical_indicators(symbol)

                await asyncio.sleep(UPDATE_INTERVAL)

            except Exception as e:
                logger.error(f"Error calculating technical indicators: {e}")
                await asyncio.sleep(5)

    async def _handle_price_update(self, symbol: str, price_data: Dict[str, Any]):
        """Handle price update"""
        try:
            # Add to technical indicators
            price = price_data.get('price')
            if price:
                self.technical_indicators.add_price(symbol, price)

            # Add to event detector
            self.event_detector.add_price_data(symbol, price_data)

        except Exception as e:
            logger.error(f"Error handling price update for {symbol}: {e}")

    async def _handle_news_update(self, news_data: Dict[str, Any]):
        """Handle news update"""
        try:
            # Analyze sentiment if available
            if self.sentiment_analyzer:
                try:
                    sentiment_result = await analyze_news_sentiment(news_data)

                    # Save sentiment to cache
                    await self.cache_manager.save_news({
                        **news_data,
                        'sentiment_score': self._sentiment_to_score(sentiment_result['sentiment']),
                        'sentiment_data': sentiment_result
                    })
                except Exception as e:
                    logger.warning(f"Sentiment analysis failed for news: {e}")
                    await self.cache_manager.save_news(news_data)
            else:
                # Save news without sentiment analysis
                await self.cache_manager.save_news(news_data)

            # Save to database
            if self.db_manager:
                db_news_data = {
                    **news_data,
                    'sentiment_score': self._sentiment_to_score(sentiment_result['sentiment'])
                }
                self.db_manager.save_news(db_news_data)

            # Add to event detector for each related symbol if available
            if self.event_detector and self.sentiment_analyzer:
                symbols = news_data.get('symbols', [])
                for symbol in symbols:
                    if symbol in self.watchlist:
                        self.event_detector.add_sentiment_data(symbol, sentiment_result)

        except Exception as e:
            logger.error(f"Error handling news update: {e}")

    async def _update_technical_indicators(self, symbol: str):
        """Update technical indicators for a symbol"""
        try:
            # Get current price
            price_data = await self.cache_manager.get_stock_price(symbol)
            current_price = price_data.get('price') if price_data else None

            # Calculate indicators if available
            if self.technical_indicators:
                try:
                    indicators_result = self.technical_indicators.get_indicators(symbol, current_price)

                    if indicators_result['indicators']['rsi'] is not None:  # Only save if we have data
                        # Add timestamp
                        indicators_result['timestamp'] = datetime.now().timestamp()

                        # Save to cache
                        await self.cache_manager.save_technical_indicators(symbol, indicators_result)

                        # Save to database
                        if self.db_manager:
                            db_indicators = {
                                'timestamp': indicators_result['timestamp'],
                                **indicators_result['indicators']
                            }
                            self.db_manager.save_technical_indicators(symbol, db_indicators)

                        # Check for technical events if available
                        if self.event_detector:
                            self.event_detector.add_technical_event(symbol, indicators_result)
                except Exception as e:
                    logger.warning(f"Technical analysis failed for {symbol}: {e}")

        except Exception as e:
            logger.error(f"Error updating technical indicators for {symbol}: {e}")

    def _sentiment_to_score(self, sentiment: str) -> float:
        """Convert sentiment to numerical score for database"""
        mapping = {
            'positive': 1.0,
            'neutral': 0.0,
            'negative': -1.0
        }
        return mapping.get(sentiment.lower(), 0.0)

    async def _handle_market_event(self, event: Dict[str, Any]):
        """Handle detected market events"""
        try:
            logger.info(f"📢 Market event detected: {event['type']} for {event['symbol']}")

            # Save event to cache/database for agents to consume
            event_data = {
                'event_type': event['type'],
                'symbol': event['symbol'],
                'timestamp': event['timestamp'],
                'severity': event.get('severity', 'medium'),
                'data': event
            }

            # Store in cache with short TTL for real-time access
            await self.cache_manager.save_technical_indicators(
                f"event_{event['symbol']}",
                event_data
            )

        except Exception as e:
            logger.error(f"Error handling market event: {e}")

    async def get_processing_status(self) -> Dict[str, Any]:
        """Get current processing status"""
        return {
            'running': self.running,
            'watchlist': self.watchlist,
            'last_processed_count': len(self.last_processed_timestamps),
            'sentiment_analyzer_status': await self.sentiment_analyzer.get_model_info() if self.sentiment_analyzer else None,
            'technical_indicators_available': self.technical_indicators.get_available_libraries(),
            'event_detector_stats': self.event_detector.get_event_statistics()
        }

async def run_processing_engine():
    """Run the processing engine standalone"""
    logging.basicConfig(level=logging.INFO)

    engine = ProcessingEngine()
    await engine.initialize()

    try:
        await engine.start_processing()
    except KeyboardInterrupt:
        await engine.stop_processing()
    finally:
        await engine.cache_manager.disconnect()

if __name__ == "__main__":
    asyncio.run(run_processing_engine())
