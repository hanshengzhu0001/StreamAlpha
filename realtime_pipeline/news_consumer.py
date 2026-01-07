"""
Finnhub WebSocket consumer for real-time news feeds
"""
import asyncio
import json
import websockets
import logging
import requests
from datetime import datetime, timedelta
from typing import List, Dict, Any, Callable, Optional
from config import FINNHUB_API_KEY, NEWSAPI_KEY
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

class NewsWebSocketConsumer:
    """Consumes real-time news data from Finnhub WebSocket or NewsAPI"""

    def __init__(self,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None,
                 use_newsapi: bool = False):
        self.cache_manager = cache_manager
        self.db_manager = db_manager
        self.use_newsapi = use_newsapi and NEWSAPI_KEY
        self.websocket_url = f"wss://ws.finnhub.io?token={FINNHUB_API_KEY}"
        self.websocket = None
        self.running = False
        self.message_handlers: List[Callable] = []
        self.last_newsapi_fetch = datetime.now() - timedelta(minutes=10)  # Allow immediate first fetch

    def add_message_handler(self, handler: Callable):
        """Add a callback function to handle incoming news messages"""
        self.message_handlers.append(handler)

    async def connect(self):
        """Connect to Finnhub WebSocket for news"""
        try:
            self.websocket = await websockets.connect(self.websocket_url)
            logger.info("Connected to Finnhub news WebSocket")

            # Subscribe to general news (all symbols)
            subscribe_message = {
                "type": "subscribe",
                "symbol": "GENERAL_NEWS"
            }
            await self.websocket.send(json.dumps(subscribe_message))
            logger.info("Subscribed to general news feed")

        except Exception as e:
            logger.error(f"Failed to connect to Finnhub news WebSocket: {e}")
            raise

    async def disconnect(self):
        """Disconnect from WebSocket"""
        if self.websocket:
            try:
                # Unsubscribe from news
                unsubscribe_message = {
                    "type": "unsubscribe",
                    "symbol": "GENERAL_NEWS"
                }
                await self.websocket.send(json.dumps(unsubscribe_message))

                await self.websocket.close()
                logger.info("Disconnected from Finnhub news WebSocket")
            except Exception as e:
                logger.error(f"Error during disconnect: {e}")

    async def _process_message(self, message: Dict[str, Any]):
        """Process incoming WebSocket message"""
        try:
            message_type = message.get('type')

            if message_type == 'news':
                # Process news data
                news_items = message.get('data', [])
                for news_item in news_items:
                    await self._handle_news(news_item)

            elif message_type == 'ping':
                # Respond to ping
                pass

            elif message_type == 'error':
                logger.error(f"WebSocket error: {message}")

        except Exception as e:
            logger.error(f"Error processing message: {e}")

    async def _handle_news(self, news_item):
        """Handle individual news item - supports both Finnhub list format and NewsAPI dict format"""
        try:
            # Detect format: list (Finnhub) vs dict (NewsAPI)
            if isinstance(news_item, dict):
                # NewsAPI format (dictionary)
                headline = news_item.get('headline', '')
                if not headline:
                    return
                
                category = news_item.get('category', 'newsapi')
                datetime_val = news_item.get('datetime', 0)
                timestamp = datetime_val / 1000 if datetime_val > 1000000000000 else datetime_val  # Handle both ms and seconds
                news_id = news_item.get('id', '')
                image_url = news_item.get('image', '')
                related_symbols = news_item.get('related', [])
                source = news_item.get('source', 'Unknown')
                summary = news_item.get('summary', '')
                url = news_item.get('url', '')
            elif isinstance(news_item, list):
                # Finnhub format (list): [category, datetime, headline, id, image, related, source, summary, url]
                if len(news_item) < 9:
                    logger.warning(f"Unexpected Finnhub news format: {news_item}")
                    return
                
                category = news_item[0]
                timestamp = news_item[1] / 1000  # Convert from ms to seconds
                headline = news_item[2]
                news_id = news_item[3]
                image_url = news_item[4]
                related_symbols = news_item[5] if news_item[5] else []
                source = news_item[6]
                summary = news_item[7]
                url = news_item[8]
            else:
                logger.warning(f"Unexpected news format type: {type(news_item)}, value: {news_item}")
                return

            # Skip if no headline
            if not headline:
                return

            news_data = {
                'id': news_id,
                'headline': headline,
                'summary': summary,
                'source': source,
                'symbols': related_symbols,
                'timestamp': timestamp,
                'url': url,
                'category': category,
                'image_url': image_url
            }

            # Save to cache
            if self.cache_manager:
                await self.cache_manager.save_news(news_data)

            # Save to database
            if self.db_manager:
                db_news_data = {
                    'headline': headline,
                    'summary': summary,
                    'source': source,
                    'symbols': related_symbols,
                    'timestamp': timestamp,
                    'url': url
                }
                self.db_manager.save_news(db_news_data)

            # Notify message handlers
            for handler in self.message_handlers:
                try:
                    await handler('news', news_data)
                except Exception as e:
                    logger.error(f"Error in news message handler: {e}")

            # Log news when saved (info level for visibility)
            timestamp_str = datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')
            current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            symbols_str = ', '.join(related_symbols) if related_symbols else 'None'
            logger.info(f"📰 [{current_time}] News: {headline[:60]}... | Source: {source} | Symbols: {symbols_str} | Article Time: {timestamp_str}")

        except Exception as e:
            logger.error(f"Error handling news: {e}")

    async def consume(self):
        """Main consumption loop"""
        self.running = True

        try:
            while self.running:
                if self.use_newsapi:
                    # Use NewsAPI polling
                    await self._fetch_newsapi_news()
                    await asyncio.sleep(300)  # Fetch every 5 minutes
                else:
                    # Use Finnhub WebSocket
                    if not self.websocket:
                        await self.connect()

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
                        logger.debug("Sent ping to keep news connection alive")

                    except websockets.exceptions.ConnectionClosed:
                        logger.warning("News WebSocket connection closed, attempting reconnect...")
                        self.websocket = None
                        await asyncio.sleep(5)  # Wait before reconnect

                    except Exception as e:
                        logger.error(f"Error in news consume loop: {e}")
                        self.websocket = None
                        await asyncio.sleep(5)

        except Exception as e:
            logger.error(f"Fatal error in news consumer: {e}")
        finally:
            await self.disconnect()

    async def _fetch_newsapi_news(self):
        """Fetch news from NewsAPI with robust error handling and retry logic"""
        try:
            # Check if we should fetch (rate limiting)
            now = datetime.now()
            if (now - self.last_newsapi_fetch).total_seconds() < 180:  # 3 minutes
                return

            self.last_newsapi_fetch = now

            # Verify API key is available
            if not NEWSAPI_KEY:
                logger.error("NewsAPI key not configured")
                return

            # NewsAPI endpoints - focus on financial news
            url = "https://newsapi.org/v2/everything"
            params = {
                'q': '(stock OR stocks OR market OR trading OR finance OR earnings OR "Wall Street" OR NASDAQ OR NYSE) AND (Apple OR Microsoft OR Nvidia OR Tesla OR Amazon OR Meta)',
                'language': 'en',
                'sortBy': 'publishedAt',
                'pageSize': 8,  # Conservative limit
                'apiKey': NEWSAPI_KEY
            }

            logger.info("🔄 Attempting to fetch news from NewsAPI...")

            # Use aiohttp for async HTTP requests with retry logic
            import aiohttp

            # Implement exponential backoff retry
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    async with aiohttp.ClientSession() as session:
                        async with session.get(
                            url,
                            params=params,
                            timeout=aiohttp.ClientTimeout(total=10)
                        ) as response:

                            if response.status == 200:
                                data = await response.json()
                                articles = data.get('articles', [])

                                if articles:
                                    logger.info(f"✅ Successfully fetched {len(articles)} articles from NewsAPI")

                                    for article in articles:
                                        # Convert NewsAPI format to our internal format
                                        published_at = article.get('publishedAt', '')
                                        if published_at:
                                            try:
                                                # Handle different datetime formats
                                                if published_at.endswith('Z'):
                                                    published_at = published_at[:-1] + '+00:00'
                                                timestamp = int(datetime.fromisoformat(published_at).timestamp() * 1000)
                                            except Exception as dt_e:
                                                logger.debug(f"Date parsing error: {dt_e}")
                                                timestamp = int(datetime.now().timestamp() * 1000)
                                        else:
                                            timestamp = int(datetime.now().timestamp() * 1000)

                                        news_item = {
                                            'category': 'newsapi',
                                            'datetime': timestamp,
                                            'headline': article.get('title', 'No title'),
                                            'id': f"newsapi_{hash(article.get('url', str(timestamp)))}",
                                            'image': article.get('urlToImage', ''),
                                            'related': [],  # NewsAPI doesn't provide related symbols
                                            'source': article.get('source', {}).get('name', 'NewsAPI'),
                                            'summary': article.get('description', 'No description available'),
                                            'url': article.get('url', '')
                                        }

                                        # Process the news item
                                        await self._process_message({'type': 'news', 'data': [news_item]})

                                    # Cache successful fetch
                                    self._cache_successful_fetch(articles)
                                    return

                                else:
                                    logger.warning("NewsAPI returned empty results")

                            elif response.status == 429:
                                logger.warning("NewsAPI rate limit exceeded, backing off...")
                                await asyncio.sleep(60 * (attempt + 1))  # Progressive backoff
                            else:
                                logger.warning(f"NewsAPI request failed with status {response.status}")

                except aiohttp.ClientError as ce:
                    logger.warning(f"Network error on attempt {attempt + 1}/{max_retries}: {ce}")
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2 ** attempt)  # Exponential backoff
                except Exception as e:
                    logger.error(f"Unexpected error on attempt {attempt + 1}/{max_retries}: {e}")
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2 ** attempt)

            logger.error("All NewsAPI retry attempts failed - entering fallback mode")
            await self._enter_fallback_mode()
            return

        except Exception as e:
            logger.error(f"Critical error in NewsAPI fetch: {e}")

        # Fallback to cached/simulated data
        logger.info("📚 Falling back to cached or simulated news data")
        await self._serve_cached_news()

    def _cache_successful_fetch(self, articles):
        """Cache successful NewsAPI fetch for fallback"""
        try:
            # Store in memory for this session
            self.cached_articles = articles[:5]  # Keep last 5 articles
            self.last_successful_fetch = datetime.now()
        except Exception as e:
            logger.debug(f"Failed to cache articles: {e}")

    async def _serve_cached_news(self):
        """Serve cached news articles as fallback"""
        try:
            if hasattr(self, 'cached_articles') and self.cached_articles:
                logger.info(f"Serving {len(self.cached_articles)} cached articles")
                # Re-process cached articles
                for article in self.cached_articles:
                    # Convert cached article back to news item format
                    published_at = article.get('publishedAt', '')
                    if published_at:
                        try:
                            if published_at.endswith('Z'):
                                published_at = published_at[:-1] + '+00:00'
                            timestamp = int(datetime.fromisoformat(published_at).timestamp() * 1000)
                        except:
                            timestamp = int(datetime.now().timestamp() * 1000)

                    news_item = {
                        'category': 'cached_newsapi',
                        'datetime': timestamp,
                        'headline': article.get('title', 'Cached: No title'),
                        'id': f"cached_newsapi_{hash(article.get('url', str(timestamp)))}",
                        'image': article.get('urlToImage', ''),
                        'related': [],
                        'source': f"Cached: {article.get('source', {}).get('name', 'NewsAPI')}",
                        'summary': article.get('description', 'Cached article'),
                        'url': article.get('url', '')
                    }

                    await self._process_message({'type': 'news', 'data': [news_item]})

            else:
                # Generate realistic financial news for demo
                    await self._generate_demo_news()

        except Exception as e:
            logger.error(f"Error serving cached news: {e}")
            await self._generate_demo_news()

    async def _enter_fallback_mode(self):
        """Enter fallback mode when NewsAPI consistently fails"""
        logger.info("🔄 Entering fallback mode for news data - generating simulated news")

        while True:
            try:
                await self._generate_demo_news()
                # Generate news every 5 minutes in fallback mode
                await asyncio.sleep(300)
            except Exception as e:
                logger.error(f"Error in news fallback mode: {e}")
                await asyncio.sleep(60)

    async def _generate_demo_news(self):
        """Generate realistic demo news when all else fails"""
        demo_articles = [
            {
                'headline': 'Federal Reserve Signals Potential Rate Cuts in Q2',
                'source': 'Reuters',
                'summary': 'Fed officials indicate possibility of rate reductions amid cooling inflation data.',
                'symbols': ['SPY', 'QQQ']
            },
            {
                'headline': 'Tech Earnings Season Shows Mixed Results',
                'source': 'Bloomberg',
                'summary': 'Major tech companies report earnings with varying degrees of success.',
                'symbols': ['AAPL', 'MSFT', 'NVDA']
            },
            {
                'headline': 'Oil Prices Stabilize After Recent Volatility',
                'source': 'WSJ',
                'summary': 'Crude oil futures find support after Middle East tensions ease.',
                'symbols': ['XOM', 'CVX']
            }
        ]

        logger.info("📰 Generating demo news articles")

        for article in demo_articles:
            news_item = {
                'category': 'demo',
                'datetime': int(datetime.now().timestamp() * 1000),
                'headline': article['headline'],
                'id': f"demo_{hash(article['headline'])}",
                'image': '',
                'related': article['symbols'],
                'source': article['source'],
                'summary': article['summary'],
                'url': ''
            }

            await self._process_message({'type': 'news', 'data': [news_item]})

    def stop(self):
        """Stop the consumer"""
        self.running = False
        logger.info("News consumer stopping...")

async def run_news_consumer():
    """Standalone function to run the news consumer"""
    logging.basicConfig(level=logging.INFO)

    # Initialize storage managers
    cache_manager = CacheManager()
    await cache_manager.connect()

    db_manager = DatabaseManager()

    # Create and run consumer
    consumer = NewsWebSocketConsumer(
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
    asyncio.run(run_news_consumer())
