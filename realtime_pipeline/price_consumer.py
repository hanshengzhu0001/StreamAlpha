"""
Finnhub WebSocket consumer for real-time stock prices
"""
import asyncio
import json
import websockets
import logging
from datetime import datetime
from typing import List, Dict, Any, Callable, Optional
from config import FINNHUB_API_KEY, DEFAULT_WATCHLIST
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

class PriceWebSocketConsumer:
    """Consumes real-time stock price data from Finnhub WebSocket"""

    def __init__(self,
                 symbols: Optional[List[str]] = None,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None):
        self.symbols = symbols or DEFAULT_WATCHLIST
        self.cache_manager = cache_manager
        self.db_manager = db_manager
        self.websocket_url = f"wss://ws.finnhub.io?token={FINNHUB_API_KEY}"
        self.websocket = None
        self.running = False
        self.message_handlers: List[Callable] = []

    def add_message_handler(self, handler: Callable):
        """Add a callback function to handle incoming price messages"""
        self.message_handlers.append(handler)

    async def connect(self):
        """Connect to Finnhub WebSocket"""
        try:
            self.websocket = await websockets.connect(self.websocket_url)
            logger.info("Connected to Finnhub price WebSocket")

            # Subscribe to symbols
            for symbol in self.symbols:
                subscribe_message = {
                    "type": "subscribe",
                    "symbol": symbol
                }
                await self.websocket.send(json.dumps(subscribe_message))
                logger.info(f"Subscribed to {symbol}")

        except Exception as e:
            logger.error(f"Failed to connect to Finnhub WebSocket: {e}")
            raise

    async def disconnect(self):
        """Disconnect from WebSocket"""
        if self.websocket:
            try:
                # Unsubscribe from all symbols
                for symbol in self.symbols:
                    unsubscribe_message = {
                        "type": "unsubscribe",
                        "symbol": symbol
                    }
                    await self.websocket.send(json.dumps(unsubscribe_message))

                await self.websocket.close()
                logger.info("Disconnected from Finnhub WebSocket")
            except Exception as e:
                logger.error(f"Error during disconnect: {e}")

    async def _process_message(self, message: Dict[str, Any]):
        """Process incoming WebSocket message"""
        try:
            message_type = message.get('type')

            if message_type == 'trade':
                # Process trade data
                trades = message.get('data', [])
                for trade in trades:
                    await self._handle_trade(trade)

            elif message_type == 'ping':
                # Respond to ping
                pass

            elif message_type == 'error':
                logger.error(f"WebSocket error: {message}")

        except Exception as e:
            logger.error(f"Error processing message: {e}")

    async def _handle_trade(self, trade: Dict[str, Any]):
        """Handle individual trade data"""
        try:
            symbol = trade.get('s')  # symbol
            if not symbol:
                return

            price_data = {
                'symbol': symbol,
                'timestamp': trade.get('t', datetime.now().timestamp()) / 1000,  # Convert from ms to seconds
                'price': trade.get('p'),  # price
                'volume': trade.get('v'),  # volume
                'conditions': trade.get('c', []),  # trade conditions
            }

            # Save to cache
            if self.cache_manager:
                await self.cache_manager.save_stock_price(symbol, price_data)

            # Save to database
            if self.db_manager:
                # Convert to database format
                db_price_data = {
                    'timestamp': price_data['timestamp'],
                    'price': price_data['price'],
                    'volume': price_data['volume'],
                    'high': price_data['price'],  # For single trade, high/low = price
                    'low': price_data['price'],
                    'open': price_data['price'],
                    'close': price_data['price']
                }
                self.db_manager.save_stock_price(symbol, db_price_data)

            # Notify message handlers
            for handler in self.message_handlers:
                try:
                    await handler('price', symbol, price_data)
                except Exception as e:
                    logger.error(f"Error in price message handler: {e}")

            logger.debug(f"Processed trade for {symbol}: ${price_data['price']}")

        except Exception as e:
            logger.error(f"Error handling trade: {e}")

    async def consume(self):
        """Main consumption loop"""
        self.running = True

        try:
            consecutive_failures = 0
            max_consecutive_failures = 5

            while self.running:
                if not self.websocket:
                    try:
                        logger.info("Attempting to connect to Finnhub WebSocket...")
                        await self.connect()
                        consecutive_failures = 0  # Reset on success
                        logger.info("✅ Successfully connected to Finnhub WebSocket")
                    except Exception as conn_e:
                        consecutive_failures += 1
                        logger.warning(f"Connection failed (attempt {consecutive_failures}/{max_consecutive_failures}): {conn_e}")

                        if consecutive_failures >= max_consecutive_failures:
                            logger.error("Too many consecutive connection failures, entering fallback mode")
                            await self._enter_fallback_mode()
                            return

                        # Exponential backoff
                        wait_time = min(2 ** consecutive_failures, 60)
                        logger.info(f"Retrying connection in {wait_time} seconds...")
                        await asyncio.sleep(wait_time)
                        continue

                try:
                    # Receive message with timeout
                    message_raw = await asyncio.wait_for(
                        self.websocket.recv(),
                        timeout=30.0
                    )

                    message = json.loads(message_raw)
                    await self._process_message(message)

                except asyncio.TimeoutError:
                    # Send ping to keep connection alive
                    ping_message = {"type": "ping"}
                    await self.websocket.send(json.dumps(ping_message))
                    logger.debug("Sent ping to keep connection alive")

                except websockets.exceptions.ConnectionClosed:
                    logger.warning("WebSocket connection closed, attempting reconnect...")
                    self.websocket = None
                    await asyncio.sleep(5)  # Wait before reconnect

                except Exception as e:
                    logger.error(f"Error in consume loop: {e}")
                    self.websocket = None
                    await asyncio.sleep(5)

        except Exception as e:
            logger.error(f"Fatal error in price consumer: {e}")
            await self._enter_fallback_mode()
        finally:
            await self.disconnect()

    async def _enter_fallback_mode(self):
        """Enter fallback mode when WebSocket connections consistently fail"""
        logger.info("🔄 Entering fallback mode for price data - generating simulated prices")

        # Generate simulated price data for testing
        while self.running:
            try:
                for symbol in self.symbols:
                    # Generate realistic simulated price data
                    import random
                    base_prices = {
                        'AAPL': 175.0, 'MSFT': 380.0, 'NVDA': 850.0,
                        'TSLA': 240.0, 'GOOGL': 140.0, 'AMZN': 155.0,
                        'META': 485.0, 'NFLX': 480.0
                    }

                    if symbol in base_prices:
                        # Add some random variation (±2%)
                        base_price = base_prices[symbol]
                        variation = random.uniform(-0.02, 0.02)
                        price = round(base_price * (1 + variation), 2)
                        volume = random.randint(10000, 100000)

                        price_data = {
                            'price': price,
                            'volume': volume,
                            'timestamp': datetime.now().timestamp(),
                            'symbol': symbol,
                            'source': 'simulated_fallback'
                        }

                        # Save to cache
                        if self.cache_manager:
                            await self.cache_manager.save_stock_price(symbol, price_data)

                        # Notify message handlers
                        for handler in self.message_handlers:
                            try:
                                await handler('price', symbol, price_data)
                            except Exception as e:
                                logger.error(f"Error in fallback price message handler: {e}")

                        logger.debug(f"Generated fallback price for {symbol}: ${price}")

                # Update every 10 seconds in fallback mode
                await asyncio.sleep(10)

            except Exception as e:
                logger.error(f"Error in fallback mode: {e}")
                await asyncio.sleep(5)

    def stop(self):
        """Stop the consumer"""
        self.running = False
        logger.info("Price consumer stopping...")

    async def update_watchlist(self, new_symbols: List[str]):
        """Update the watchlist of symbols to monitor"""
        if not self.websocket:
            self.symbols = new_symbols
            return

        try:
            # Unsubscribe from old symbols
            for symbol in self.symbols:
                if symbol not in new_symbols:
                    unsubscribe_message = {
                        "type": "unsubscribe",
                        "symbol": symbol
                    }
                    await self.websocket.send(json.dumps(unsubscribe_message))
                    logger.info(f"Unsubscribed from {symbol}")

            # Subscribe to new symbols
            for symbol in new_symbols:
                if symbol not in self.symbols:
                    subscribe_message = {
                        "type": "subscribe",
                        "symbol": symbol
                    }
                    await self.websocket.send(json.dumps(subscribe_message))
                    logger.info(f"Subscribed to {symbol}")

            self.symbols = new_symbols

            # Update cache
            if self.cache_manager:
                await self.cache_manager.save_watchlist(new_symbols)

        except Exception as e:
            logger.error(f"Error updating watchlist: {e}")

async def run_price_consumer():
    """Standalone function to run the price consumer"""
    logging.basicConfig(level=logging.INFO)

    # Initialize storage managers
    cache_manager = CacheManager()
    await cache_manager.connect()

    db_manager = DatabaseManager()

    # Create and run consumer
    consumer = PriceWebSocketConsumer(
        cache_manager=cache_manager,
        db_manager=db_manager
    )

    try:
        await consumer.consume()
    except KeyboardInterrupt:
        consumer.stop()
    finally:
        await cache_manager.disconnect()

if __name__ == "__main__":
    asyncio.run(run_price_consumer())
