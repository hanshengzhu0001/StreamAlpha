"""
Alpaca REST API consumer for real-time stock prices (polling-based)
"""
import asyncio
import logging
from datetime import datetime
from typing import List, Dict, Any, Callable, Optional

try:
    from alpaca_trade_api import REST
    ALPACA_AVAILABLE = True
except ImportError:
    ALPACA_AVAILABLE = False

from config import ALPACA_API_KEY, ALPACA_SECRET_KEY
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

class AlpacaPriceConsumer:
    """Consumes real-time stock price data from Alpaca REST API (polling)"""

    def __init__(self,
                 symbols: Optional[List[str]] = None,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None,
                 polling_interval: int = 5,
                 db_sampling_interval: int = 300):  # Save to DB every 5 minutes (300 seconds)
        self.symbols = symbols or ['AAPL', 'MSFT', 'NVDA']
        self.cache_manager = cache_manager
        self.db_manager = db_manager
        self.polling_interval = polling_interval
        self.db_sampling_interval = db_sampling_interval
        self.running = False
        self.message_handlers: List[Callable] = []
        self.api = None
        self.last_db_save_time: Dict[str, float] = {}  # Track last DB save time per symbol
        
        if not ALPACA_AVAILABLE:
            logger.warning("⚠️  Alpaca API library not available - install with: pip install alpaca-trade-api")
            return
        
        try:
            # Initialize Alpaca API (paper trading)
            base_url = "https://paper-api.alpaca.markets"
            self.api = REST(ALPACA_API_KEY, ALPACA_SECRET_KEY, base_url)
            logger.info("✅ Alpaca API client initialized (paper trading)")
        except Exception as e:
            logger.error(f"❌ Failed to initialize Alpaca API: {e}")
            self.api = None

    def add_message_handler(self, handler: Callable):
        """Add a callback function to handle incoming price messages"""
        self.message_handlers.append(handler)

    async def connect(self):
        """Connect to Alpaca API"""
        if not ALPACA_AVAILABLE or not self.api:
            raise Exception("Alpaca API not available")
        
        try:
            # Test connection by getting account info
            account = self.api.get_account()
            logger.info(f"✅ Connected to Alpaca API (Paper Trading: {account.pattern_day_trader})")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to Alpaca API: {e}")
            raise

    async def disconnect(self):
        """Disconnect from Alpaca API"""
        logger.info("Disconnected from Alpaca API")
        # REST API doesn't need explicit disconnect

    async def _fetch_prices(self):
        """Fetch current prices for all symbols"""
        if not self.api:
            return
        
        try:
            # Fetch prices symbol by symbol (more reliable)
            for symbol in self.symbols:
                try:
                    # Get latest quote (Alpaca API method)
                    quote = self.api.get_latest_quote(symbol)
                    
                    if not quote:
                        continue
                    
                    # Use mid price (average of bid and ask)
                    # Alpaca quote object uses .bp (bidprice) and .ap (askprice)
                    bid_price = float(quote.bp) if hasattr(quote, 'bp') and quote.bp else None
                    ask_price = float(quote.ap) if hasattr(quote, 'ap') and quote.ap else None
                    
                    if bid_price and ask_price:
                        price = (bid_price + ask_price) / 2.0
                    elif ask_price:
                        price = ask_price
                    elif bid_price:
                        price = bid_price
                    else:
                        continue
                    
                    # Get latest trade for volume
                    volume = 0
                    try:
                        trade = self.api.get_latest_trade(symbol)
                        if trade and hasattr(trade, 'size') and trade.size:
                            volume = int(trade.size)
                    except:
                        pass
                    
                    timestamp = datetime.now().timestamp()
                    price_data = {
                        'symbol': symbol,
                        'timestamp': timestamp,
                        'price': price,
                        'volume': volume,
                        'bid': bid_price,
                        'ask': ask_price,
                        'source': 'alpaca'
                    }
                    
                    # Always save to cache (for real-time access)
                    if self.cache_manager:
                        await self.cache_manager.save_stock_price(symbol, price_data)
                    
                    # Save to database only at sampling interval (e.g., every 5 minutes)
                    should_save_to_db = False
                    if self.db_manager:
                        last_save_time = self.last_db_save_time.get(symbol, 0)
                        time_since_last_save = timestamp - last_save_time
                        
                        if time_since_last_save >= self.db_sampling_interval:
                            should_save_to_db = True
                            self.last_db_save_time[symbol] = timestamp
                            
                            db_price_data = {
                                'timestamp': timestamp,
                                'price': price_data['price'],
                                'volume': price_data['volume'],
                                'high': price_data['price'],
                                'low': price_data['price'],
                                'open': price_data['price'],
                                'close': price_data['price']
                            }
                            self.db_manager.save_stock_price(symbol, db_price_data)
                            timestamp_str = datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')
                            logger.info(f"💾 [{timestamp_str}] Saved price to DB: {symbol} = ${price:.2f}")
                    
                    # Log price fetch (info level when saved to DB, debug otherwise)
                    current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    if should_save_to_db:
                        logger.info(f"✅ [{current_time}] Price: {symbol} = ${price:.2f} (bid: ${bid_price:.2f}, ask: ${ask_price:.2f}) [Saved to DB]")
                    else:
                        time_until_next = self.db_sampling_interval - (timestamp - self.last_db_save_time.get(symbol, timestamp))
                        logger.debug(f"📊 [{current_time}] Price: {symbol} = ${price:.2f} (cache only, next DB save in {time_until_next:.0f}s)")
                    
                    # Notify message handlers
                    for handler in self.message_handlers:
                        try:
                            await handler('price', symbol, price_data)
                        except Exception as e:
                            logger.error(f"Error in price message handler: {e}")
                    
                except Exception as e:
                    logger.warning(f"⚠️  Error fetching price for {symbol}: {e}")
                    continue
                    
        except Exception as e:
            logger.error(f"❌ Error fetching prices from Alpaca: {e}", exc_info=True)

    async def consume(self):
        """Main consumption loop - polls Alpaca API"""
        self.running = True
        
        if not ALPACA_AVAILABLE or not self.api:
            logger.error("Alpaca API not available - cannot consume prices")
            return
        
        try:
            await self.connect()
            
            logger.info(f"🔄 Starting Alpaca price polling for {len(self.symbols)} symbols (interval: {self.polling_interval}s)")
            
            while self.running:
                await self._fetch_prices()
                await asyncio.sleep(self.polling_interval)
                
        except Exception as e:
            logger.error(f"Fatal error in Alpaca price consumer: {e}")
        finally:
            await self.disconnect()

    def stop(self):
        """Stop the consumer"""
        self.running = False
        logger.info("Alpaca price consumer stopping...")

    async def update_watchlist(self, new_symbols: List[str]):
        """Update the watchlist of symbols to monitor"""
        self.symbols = new_symbols
        
        # Update cache
        if self.cache_manager:
            await self.cache_manager.save_watchlist(new_symbols)
        
        logger.info(f"Updated watchlist to: {new_symbols}")

async def run_alpaca_price_consumer():
    """Standalone function to run the Alpaca price consumer"""
    logging.basicConfig(level=logging.INFO)
    
    # Initialize storage managers
    cache_manager = CacheManager()
    await cache_manager.connect()
    
    db_manager = DatabaseManager()
    
    # Create and run consumer
    consumer = AlpacaPriceConsumer(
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
    asyncio.run(run_alpaca_price_consumer())

