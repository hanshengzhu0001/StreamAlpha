"""
Simplified processing engine that works without problematic imports
"""
import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Any, Optional

from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

class ProcessingEngine:
    """Simplified processing engine that avoids problematic imports"""

    def __init__(self,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None):
        self.cache_manager = cache_manager or CacheManager()
        self.db_manager = db_manager or DatabaseManager()

        # Components that may not be available
        self.sentiment_analyzer = None
        self.technical_indicators = None
        self.event_detector = None

        # Watchlist
        self.watchlist = []

    async def initialize(self):
        """Initialize the processing engine with safe imports"""
        logger.info("Initializing simplified processing engine...")

        await self.cache_manager.connect()

        # Try to load optional components
        await self._load_optional_components()

        # Get initial watchlist
        self.watchlist = await self.cache_manager.get_watchlist()
        if not self.watchlist:
            from config import DEFAULT_WATCHLIST
            self.watchlist = DEFAULT_WATCHLIST[:3]  # Start with fewer symbols

        logger.info(f"✅ Processing engine initialized for {len(self.watchlist)} symbols")
        logger.info(f"Components available: Sentiment={self.sentiment_analyzer is not None}, Technical={self.technical_indicators is not None}, Events={self.event_detector is not None}")

    async def _load_optional_components(self):
        """Load optional components safely"""
        # Sentiment analyzer
        try:
            from .sentiment_analyzer import get_sentiment_analyzer
            self.sentiment_analyzer = await get_sentiment_analyzer()
            logger.info("📝 Sentiment analyzer loaded")
        except Exception as e:
            logger.warning(f"Sentiment analyzer not available: {e}")
            self.sentiment_analyzer = None

        # Technical indicators
        try:
            from .technical_indicators import get_technical_indicators
            self.technical_indicators = get_technical_indicators()
            logger.info("📊 Technical indicators loaded")
        except Exception as e:
            logger.warning(f"Technical indicators not available: {e}")
            self.technical_indicators = None

        # Event detector
        try:
            from .event_detector import get_event_detector
            self.event_detector = get_event_detector()
            if self.event_detector:
                self.event_detector.add_event_handler(self._handle_market_event)
            logger.info("📢 Event detector loaded")
        except Exception as e:
            logger.warning(f"Event detector not available: {e}")
            self.event_detector = None

    async def start_processing(self):
        """Start the processing loops"""
        logger.info("🧠 Starting processing engine...")

        # Start background processing tasks
        tasks = []

        # Price monitoring task
        price_task = asyncio.create_task(self._monitor_prices())
        tasks.append(price_task)

        # News processing task
        news_task = asyncio.create_task(self._process_news())
        tasks.append(news_task)

        logger.info(f"Started {len(tasks)} processing tasks")

        try:
            await asyncio.gather(*tasks)
        except Exception as e:
            logger.error(f"Processing engine error: {e}")

    async def _monitor_prices(self):
        """Monitor price changes"""
        logger.info("💰 Starting price monitoring...")

        while True:
            try:
                for symbol in self.watchlist:
                    # Get current price (will be simulated if no real data)
                    price_data = await self.cache_manager.get_stock_price(symbol)
                    if price_data:
                        # Calculate technical indicators if available
                        if self.technical_indicators:
                            try:
                                indicators = self.technical_indicators.get_indicators(symbol, price_data.get('price'))
                                if indicators.get('indicators', {}).get('rsi') is not None:
                                    await self.cache_manager.save_technical_indicators(symbol, indicators)

                                    # Check for technical events
                                    if self.event_detector:
                                        self.event_detector.add_technical_event(symbol, indicators)
                            except Exception as e:
                                logger.debug(f"Technical analysis failed for {symbol}: {e}")

                await asyncio.sleep(10)  # Check every 10 seconds

            except Exception as e:
                logger.error(f"Price monitoring error: {e}")
                await asyncio.sleep(5)

    async def _process_news(self):
        """Process news items"""
        logger.info("📰 Starting news processing...")

        while True:
            try:
                # Get recent news
                news_items = await self.cache_manager.get_recent_news(limit=5)

                for news in news_items:
                    # Analyze sentiment if available
                    if self.sentiment_analyzer and 'sentiment_data' not in news:
                        try:
                            from .sentiment_analyzer import analyze_news_sentiment
                            sentiment_result = await analyze_news_sentiment(news)

                            # Update news with sentiment
                            updated_news = {**news, 'sentiment_data': sentiment_result}
                            await self.cache_manager.save_news(updated_news)

                            # Add to event detector if available
                            if self.event_detector:
                                symbols = news.get('symbols', [])
                                for symbol in symbols:
                                    if symbol in self.watchlist:
                                        self.event_detector.add_sentiment_data(symbol, sentiment_result)

                        except Exception as e:
                            logger.debug(f"Sentiment analysis failed for news: {e}")

                await asyncio.sleep(30)  # Process news every 30 seconds

            except Exception as e:
                logger.error(f"News processing error: {e}")
                await asyncio.sleep(10)

    async def _handle_market_event(self, event: Dict[str, Any]):
        """Handle detected market events and trigger agents"""
        try:
            from datetime import datetime
            current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            logger.info(f"📢 [{current_time}] Market event detected: {event['type']} for {event['symbol']} (severity: {event.get('severity', 'medium')})")

            # Store event in cache for agents to consume
            event_data = {
                'event_type': event['type'],
                'symbol': event['symbol'],
                'timestamp': event['timestamp'],
                'severity': event.get('severity', 'medium'),
                'data': event
            }

            await self.cache_manager.save_technical_indicators(
                f"event_{event['symbol']}",
                event_data
            )

            # Trigger agents asynchronously (don't block event processing)
            asyncio.create_task(self._trigger_agents_for_event(event))

        except Exception as e:
            logger.error(f"Event handling error: {e}", exc_info=True)

    async def _trigger_agents_for_event(self, event: Dict[str, Any]):
        """Trigger multi-agent system for a detected event"""
        try:
            from datetime import datetime
            current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            symbol = event['symbol']
            event_type = event['type']
            
            logger.info(f"🤖 [{current_time}] Triggering agents for {symbol} (event: {event_type})")
            
            # Import coordinator agent
            try:
                from event_driven_agents.coordinator_agent import get_coordinator_agent
                coordinator = await get_coordinator_agent()
                
                # Run analysis with the event as trigger
                signal = await coordinator.coordinate_analysis(symbol, trigger_event=event)
                
                if signal:
                    logger.info(f"✅ [{current_time}] Agent analysis complete for {symbol}: {signal.recommendation} (confidence: {signal.confidence:.2f})")
                else:
                    logger.debug(f"Agent analysis returned no signal for {symbol}")
                    
            except ImportError as e:
                logger.warning(f"Coordinator agent not available: {e}")
            except Exception as e:
                logger.error(f"Error triggering agents: {e}", exc_info=True)
                
        except Exception as e:
            logger.error(f"Error in agent trigger: {e}", exc_info=True)

    async def get_status(self) -> Dict[str, Any]:
        """Get processing engine status"""
        return {
            'watchlist': self.watchlist,
            'sentiment_available': self.sentiment_analyzer is not None,
            'technical_available': self.technical_indicators is not None,
            'events_available': self.event_detector is not None,
            'status': 'running'
        }

async def run_processing_engine():
    """Run the processing engine"""
    engine = ProcessingEngine()
    await engine.initialize()
    await engine.start_processing()
