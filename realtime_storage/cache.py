"""
Cache manager for real-time data storage (Redis with fallback)
"""
import json
import asyncio
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from collections import defaultdict
import threading
import time

try:
    import aioredis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False

from config import REDIS_HOST, REDIS_PORT, REDIS_DB, MAX_SYMBOLS

class InMemoryCache:
    """Fallback in-memory cache when Redis is not available"""

    def __init__(self):
        self.data: Dict[str, Any] = {}
        self.expirations: Dict[str, float] = {}
        self.lock = threading.Lock()

    def get(self, key: str) -> Optional[str]:
        with self.lock:
            if key in self.expirations and time.time() > self.expirations[key]:
                del self.data[key]
                del self.expirations[key]
                return None
            return self.data.get(key)

    def set(self, key: str, value: str, ex: Optional[int] = None):
        with self.lock:
            self.data[key] = value
            if ex:
                self.expirations[key] = time.time() + ex
            elif key in self.expirations:
                del self.expirations[key]

    def delete(self, key: str):
        with self.lock:
            if key in self.data:
                del self.data[key]
            if key in self.expirations:
                del self.expirations[key]

    def lpush(self, key: str, value: str):
        with self.lock:
            if key not in self.data:
                self.data[key] = []
            if isinstance(self.data[key], list):
                self.data[key].insert(0, value)
                # Keep only last 1000 items
                if len(self.data[key]) > 1000:
                    self.data[key] = self.data[key][:1000]

    def lrange(self, key: str, start: int, end: int) -> List[str]:
        with self.lock:
            if key not in self.data or not isinstance(self.data[key], list):
                return []
            lst = self.data[key]
            return lst[start:end+1] if end >= 0 else lst[start:]

    def ltrim(self, key: str, start: int, end: int):
        with self.lock:
            if key in self.data and isinstance(self.data[key], list):
                self.data[key] = self.data[key][start:end+1]

    def expire(self, key: str, time_seconds: int):
        with self.lock:
            if key in self.data:
                self.expirations[key] = time.time() + time_seconds

    async def ping(self):
        return True

class CacheManager:
    """Manages cache operations with Redis fallback to in-memory"""

    def __init__(self):
        self.redis = None
        self.memory_cache = InMemoryCache()
        self._connected = False
        self._use_memory_fallback = False

    async def connect(self):
        """Connect to Redis with fallback to in-memory cache"""
        if REDIS_AVAILABLE:
            try:
                self.redis = aioredis.from_url(
                    f"redis://{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}",
                    decode_responses=True
                )
                # Test the connection
                await self.redis.ping()
                self._connected = True
                self._use_memory_fallback = False
                print("✅ Connected to Redis")
                return
            except Exception as e:
                print(f"⚠️  Failed to connect to Redis: {e}")

        # Fallback to in-memory cache
        print("📊 Using in-memory cache (Redis not available)")
        self._connected = True
        self._use_memory_fallback = True

    async def disconnect(self):
        """Disconnect from Redis"""
        if self.redis:
            await self.redis.close()
            self._connected = False

    async def is_connected(self) -> bool:
        """Check if Redis is connected"""
        return self._connected

    # Stock Price Operations
    async def save_stock_price(self, symbol: str, price_data: Dict[str, Any]):
        """Save latest stock price to cache"""
        if not self._connected:
            return

        key = f"price:{symbol}"
        data = {
            **price_data,
            'cached_at': datetime.now().timestamp()
        }

        if self._use_memory_fallback:
            self.memory_cache.set(key, json.dumps(data), 86400)
            ts_key = f"price_ts:{symbol}"
            self.memory_cache.lpush(ts_key, json.dumps(data))
            self.memory_cache.ltrim(ts_key, 0, 999)
            self.memory_cache.expire(ts_key, 86400)
        else:
            # Store latest price
            await self.redis.set(key, json.dumps(data))
            # Add to time series (keep last 1000 entries)
            ts_key = f"price_ts:{symbol}"
            await self.redis.lpush(ts_key, json.dumps(data))
            await self.redis.ltrim(ts_key, 0, 999)  # Keep only last 1000
            # Set expiration (24 hours)
            await self.redis.expire(key, 86400)
            await self.redis.expire(ts_key, 86400)

    async def get_stock_price(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get latest stock price from cache"""
        if not self._connected:
            return None

        key = f"price:{symbol}"
        if self._use_memory_fallback:
            data = self.memory_cache.get(key)
        else:
            data = await self.redis.get(key)
        return json.loads(data) if data else None

    async def get_price_history(self, symbol: str, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent price history from cache"""
        if not self._connected:
            return []

        ts_key = f"price_ts:{symbol}"
        if self._use_memory_fallback:
            data = self.memory_cache.lrange(ts_key, 0, limit - 1)
        else:
            data = await self.redis.lrange(ts_key, 0, limit - 1)
        return [json.loads(item) for item in data[::-1]]  # Reverse for chronological order

    # News Operations
    async def save_news(self, news_data: Dict[str, Any]):
        """Save news item to cache"""
        if not self._connected:
            return

        news_id = f"news:{int(datetime.now().timestamp() * 1000)}"
        data = {
            **news_data,
            'cached_at': datetime.now().timestamp()
        }

        if self._use_memory_fallback:
            self.memory_cache.set(news_id, json.dumps(data), 86400)
            stream_key = "news_stream"
            self.memory_cache.lpush(stream_key, json.dumps(data))
            self.memory_cache.ltrim(stream_key, 0, 999)
            symbols = news_data.get('symbols', [])
            for symbol in symbols:
                symbol_news_key = f"news_symbol:{symbol}"
                self.memory_cache.lpush(symbol_news_key, news_id)
                self.memory_cache.ltrim(symbol_news_key, 0, 49)
                self.memory_cache.expire(symbol_news_key, 86400)
        else:
            # Store individual news item
            await self.redis.set(news_id, json.dumps(data))
            await self.redis.expire(news_id, 86400)  # 24 hours

            # Add to news stream (keep last 1000)
            stream_key = "news_stream"
            await self.redis.lpush(stream_key, json.dumps(data))
            await self.redis.ltrim(stream_key, 0, 999)

            # Index by symbols for quick lookup
            symbols = news_data.get('symbols', [])
            for symbol in symbols:
                symbol_news_key = f"news_symbol:{symbol}"
                await self.redis.lpush(symbol_news_key, news_id)
                await self.redis.ltrim(symbol_news_key, 0, 49)  # Keep last 50 per symbol
                await self.redis.expire(symbol_news_key, 86400)

    async def get_recent_news(self, symbol: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Get recent news, optionally filtered by symbol"""
        if not self._connected:
            return []

        if symbol:
            # Get news IDs for specific symbol
            symbol_news_key = f"news_symbol:{symbol}"
            if self._use_memory_fallback:
                news_ids = self.memory_cache.lrange(symbol_news_key, 0, limit - 1)
            else:
                news_ids = await self.redis.lrange(symbol_news_key, 0, limit - 1)

            news_items = []
            for news_id in news_ids:
                if self._use_memory_fallback:
                    news_data = self.memory_cache.get(news_id)
                else:
                    news_data = await self.redis.get(news_id)
                if news_data:
                    news_items.append(json.loads(news_data))
        else:
            # Get from general news stream
            stream_key = "news_stream"
            if self._use_memory_fallback:
                data = self.memory_cache.lrange(stream_key, 0, limit - 1)
            else:
                data = await self.redis.lrange(stream_key, 0, limit - 1)
            news_items = [json.loads(item) for item in data]

        return news_items

    # Technical Indicators Operations
    async def save_technical_indicators(self, symbol: str, indicators: Dict[str, Any]):
        """Save latest technical indicators to cache"""
        if not self._connected:
            return

        key = f"indicators:{symbol}"
        data = {
            **indicators,
            'cached_at': datetime.now().timestamp()
        }

        if self._use_memory_fallback:
            self.memory_cache.set(key, json.dumps(data), 3600)  # 1 hour
        else:
            await self.redis.set(key, json.dumps(data))
            await self.redis.expire(key, 3600)  # 1 hour

    async def get_technical_indicators(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get latest technical indicators from cache"""
        if not self._connected:
            return None

        key = f"indicators:{symbol}"
        if self._use_memory_fallback:
            data = self.memory_cache.get(key)
        else:
            data = await self.redis.get(key)
        return json.loads(data) if data else None

    # Agent Operations
    async def save_agent_signal(self, symbol: str, agent_type: str, signal: Dict[str, Any]):
        """Save agent signal to cache"""
        if not self._connected:
            return

        key = f"agent:{agent_type}:{symbol}"
        data = {
            **signal,
            'cached_at': datetime.now().timestamp()
        }

        if self._use_memory_fallback:
            self.memory_cache.set(key, json.dumps(data), 3600)
            stream_key = f"agent_signals:{symbol}"
            self.memory_cache.lpush(stream_key, json.dumps(data))
            self.memory_cache.ltrim(stream_key, 0, 99)
            self.memory_cache.expire(stream_key, 86400)
        else:
            await self.redis.set(key, json.dumps(data))
            await self.redis.expire(key, 3600)  # 1 hour

            # Add to agent signal stream
            stream_key = f"agent_signals:{symbol}"
            await self.redis.lpush(stream_key, json.dumps(data))
            await self.redis.ltrim(stream_key, 0, 99)  # Keep last 100
            await self.redis.expire(stream_key, 86400)

    async def get_agent_signal(self, symbol: str, agent_type: str) -> Optional[Dict[str, Any]]:
        """Get latest agent signal from Redis"""
        if not self._connected:
            return None

        key = f"agent:{agent_type}:{symbol}"
        data = await self.redis.get(key)
        return json.loads(data) if data else None

    async def get_agent_signals_history(self, symbol: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent agent signals for a symbol"""
        if not self._connected:
            return []

        stream_key = f"agent_signals:{symbol}"
        data = await self.redis.lrange(stream_key, 0, limit - 1)
        return [json.loads(item) for item in data[::-1]]

    # Watchlist Operations
    async def save_watchlist(self, watchlist: List[str]):
        """Save current watchlist to cache"""
        if not self._connected:
            return

        key = "watchlist"
        if self._use_memory_fallback:
            self.memory_cache.set(key, json.dumps(watchlist), 86400)
        else:
            await self.redis.set(key, json.dumps(watchlist))
            await self.redis.expire(key, 86400)  # 24 hours

    async def get_watchlist(self) -> List[str]:
        """Get current watchlist from cache"""
        if not self._connected:
            return []

        key = "watchlist"
        if self._use_memory_fallback:
            data = self.memory_cache.get(key)
        else:
            data = await self.redis.get(key)
        return json.loads(data) if data else []

    # System Status
    async def set_system_status(self, status: Dict[str, Any]):
        """Set system status information"""
        if not self._connected:
            return

        key = "system_status"
        data = {
            **status,
            'updated_at': datetime.now().timestamp()
        }

        if self._use_memory_fallback:
            self.memory_cache.set(key, json.dumps(data), 300)
        else:
            await self.redis.set(key, json.dumps(data))
            await self.redis.expire(key, 300)  # 5 minutes

    async def get_system_status(self) -> Optional[Dict[str, Any]]:
        """Get system status information"""
        if not self._connected:
            return None

        key = "system_status"
        if self._use_memory_fallback:
            data = self.memory_cache.get(key)
        else:
            data = await self.redis.get(key)
        return json.loads(data) if data else None

    # Cleanup operations
    async def cleanup_old_data(self):
        """Clean up expired keys and old data"""
        if not self._connected:
            return

        # This is mainly handled by Redis TTL, but we can add custom cleanup logic here
        pass
