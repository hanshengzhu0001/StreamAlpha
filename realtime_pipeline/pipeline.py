"""
Main real-time data pipeline that coordinates price and news consumers
"""
import asyncio
import logging
import signal
import os
from typing import List, Dict, Any
from config import DEFAULT_WATCHLIST, USE_ALPACA_FOR_PRICES
from .price_consumer import PriceWebSocketConsumer
from .alpaca_price_consumer import AlpacaPriceConsumer
from .news_consumer import NewsWebSocketConsumer
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

class RealTimePipeline:
    """Main pipeline coordinating real-time data consumption"""

    def __init__(self, symbols: List[str] = None):
        self.symbols = symbols or DEFAULT_WATCHLIST
        self.cache_manager = CacheManager()
        self.db_manager = DatabaseManager()

        # Initialize price consumer (Alpaca or Finnhub)
        if USE_ALPACA_FOR_PRICES:
            self.price_consumer = AlpacaPriceConsumer(
                symbols=self.symbols,
                cache_manager=self.cache_manager,
                db_manager=self.db_manager,
                polling_interval=5  # Poll every 5 seconds
            )
        else:
            self.price_consumer = PriceWebSocketConsumer(
                symbols=self.symbols,
                cache_manager=self.cache_manager,
                db_manager=self.db_manager
            )

        # Use NewsAPI as primary news source to avoid Finnhub rate limits
        use_newsapi = True  # Enable NewsAPI by default

        self.news_consumer = NewsWebSocketConsumer(
            cache_manager=self.cache_manager,
            db_manager=self.db_manager,
            use_newsapi=use_newsapi
        )

        self.running = False
        self.tasks: List[asyncio.Task] = []

    async def initialize(self):
        """Initialize the pipeline"""
        logger.info("Initializing real-time pipeline...")

        # Connect to Redis
        await self.cache_manager.connect()

        # Update watchlist in cache
        await self.cache_manager.save_watchlist(self.symbols)

        # Set initial system status
        await self.cache_manager.set_system_status({
            "status": "initializing",
            "symbols": self.symbols,
            "consumers": ["price", "news"]
        })

        logger.info(f"Pipeline initialized for symbols: {', '.join(self.symbols)}")

    async def start_consumers(self):
        """Start all consumer tasks"""
        logger.info("Starting consumers...")

        # Create consumer tasks
        logger.info("Starting real-time data consumers...")
        price_task = None
        news_task = None

        try:
            # Always try to start consumers - they'll handle connection errors internally
            price_task = asyncio.create_task(
                self.price_consumer.consume(),
                name="price_consumer"
            )
            logger.info("✅ Price consumer task created")

            news_task = asyncio.create_task(
                self.news_consumer.consume(),
                name="news_consumer"
            )
            logger.info("✅ News consumer task created")

        except Exception as e:
            logger.error(f"Failed to create consumer tasks: {e}")
            logger.warning("Consumer tasks could not be created")

        # Filter out None tasks (when consumers can't start)
        self.tasks = [task for task in [price_task, news_task] if task is not None]

        consumer_status = []
        if price_task:
            consumer_status.append("price")
        if news_task:
            consumer_status.append("news")

        # Update system status
        await self.cache_manager.set_system_status({
            "status": "running",
            "symbols": self.symbols,
            "consumers": consumer_status,
            "tasks": len(self.tasks),
            "mode": "demo" if not self.tasks else "live"
        })

        if self.tasks:
            logger.info("All consumers started")
        else:
            logger.info("No consumers started - running in demo mode")

    async def stop_consumers(self):
        """Stop all consumer tasks"""
        logger.info("Stopping consumers...")

        # Stop consumers
        self.price_consumer.stop()
        self.news_consumer.stop()

        # Cancel tasks
        for task in self.tasks:
            if not task.done():
                task.cancel()

        # Wait for tasks to complete
        try:
            await asyncio.gather(*self.tasks, return_exceptions=True)
        except asyncio.CancelledError:
            pass

        # Update system status
        await self.cache_manager.set_system_status({
            "status": "stopped",
            "symbols": self.symbols
        })

        logger.info("All consumers stopped")

    async def update_watchlist(self, new_symbols: List[str]):
        """Update the watchlist of symbols"""
        logger.info(f"Updating watchlist from {self.symbols} to {new_symbols}")

        self.symbols = new_symbols

        # Update price consumer
        await self.price_consumer.update_watchlist(new_symbols)

        # Update cache
        await self.cache_manager.save_watchlist(new_symbols)

        # Update system status
        await self.cache_manager.set_system_status({
            "status": "running",
            "symbols": self.symbols,
            "consumers": ["price", "news"]
        })

    async def get_system_status(self) -> Dict[str, Any]:
        """Get current system status"""
        status = await self.cache_manager.get_system_status()
        if not status:
            status = {"status": "unknown"}

        # Add task status
        status["tasks_running"] = sum(1 for task in self.tasks if not task.done())
        status["tasks_total"] = len(self.tasks)

        return status

    async def run(self):
        """Main pipeline run method"""
        self.running = True

        # Setup signal handlers for graceful shutdown
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, shutting down...")
            self.running = False

        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)

        try:
            await self.initialize()
            await self.start_consumers()

            # Main monitoring loop
            while self.running:
                try:
                    # Update system status periodically
                    status = await self.get_system_status()
                    await self.cache_manager.set_system_status(status)

                    # Check if any tasks have failed
                    for i, task in enumerate(self.tasks):
                        if task.done() and not task.cancelled():
                            try:
                                result = task.result()
                                if isinstance(result, Exception):
                                    logger.error(f"Task {task.get_name()} failed: {result}")
                            except Exception as e:
                                logger.error(f"Task {task.get_name()} exception: {e}")

                    await asyncio.sleep(30)  # Check every 30 seconds

                except Exception as e:
                    logger.error(f"Error in monitoring loop: {e}")
                    await asyncio.sleep(5)

        except Exception as e:
            logger.error(f"Fatal error in pipeline: {e}")
        finally:
            await self.stop_consumers()
            await self.cache_manager.disconnect()
            logger.info("Pipeline shutdown complete")

async def run_pipeline(symbols: List[str] = None):
    """Run the real-time pipeline"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    pipeline = RealTimePipeline(symbols)
    await pipeline.run()

if __name__ == "__main__":
    # Default symbols for testing
    test_symbols = ["AAPL", "MSFT", "GOOGL", "AMZN", "TSLA"]
    asyncio.run(run_pipeline(test_symbols))
