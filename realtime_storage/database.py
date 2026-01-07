"""
SQLite database setup and operations for StreamAlpha
"""
import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
from config import DATABASE_PATH

class DatabaseManager:
    """Manages SQLite database operations for historical data storage"""

    def __init__(self, db_path: str = DATABASE_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(exist_ok=True)
        self._init_db()

    def _init_db(self):
        """Initialize database tables"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            # Stock prices table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS stock_prices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    price REAL NOT NULL,
                    volume INTEGER,
                    high REAL,
                    low REAL,
                    open REAL,
                    close REAL,
                    created_at REAL DEFAULT (strftime('%s', 'now'))
                )
            ''')

            # News table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS news (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    headline TEXT NOT NULL,
                    summary TEXT,
                    source TEXT,
                    symbols TEXT,  -- JSON array of related symbols
                    timestamp REAL NOT NULL,
                    url TEXT,
                    sentiment_score REAL,
                    created_at REAL DEFAULT (strftime('%s', 'now'))
                )
            ''')

            # Agent recommendations table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS agent_recommendations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    symbol TEXT NOT NULL,
                    agent_type TEXT NOT NULL,  -- sentiment, technical, fundamental, risk, coordinator
                    recommendation TEXT NOT NULL,  -- BUY, HOLD, SELL
                    confidence REAL,
                    reasoning TEXT,
                    evidence TEXT,  -- JSON object with supporting data
                    created_at REAL DEFAULT (strftime('%s', 'now'))
                )
            ''')

            # Agent performance table for dynamic weighting
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS agent_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    agent_type TEXT NOT NULL,
                    recommendation_id INTEGER,
                    actual_direction TEXT,  -- UP, DOWN, SIDEWAYS
                    accuracy_score REAL,  -- 1.0 for correct, 0.0 for wrong
                    timestamp REAL NOT NULL,
                    created_at REAL DEFAULT (strftime('%s', 'now')),
                    FOREIGN KEY (recommendation_id) REFERENCES agent_recommendations (id)
                )
            ''')

            # Technical indicators table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS technical_indicators (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    rsi REAL,
                    macd REAL,
                    macd_signal REAL,
                    macd_histogram REAL,
                    bollinger_upper REAL,
                    bollinger_middle REAL,
                    bollinger_lower REAL,
                    created_at REAL DEFAULT (strftime('%s', 'now'))
                )
            ''')

            # Create indexes for better performance
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_stock_prices_symbol_timestamp ON stock_prices(symbol, timestamp)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_news_timestamp ON news(timestamp)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_agent_recommendations_symbol_timestamp ON agent_recommendations(symbol, timestamp)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_agent_performance_agent_type ON agent_performance(agent_type)')

            conn.commit()

    def save_stock_price(self, symbol: str, price_data: Dict[str, Any]):
        """Save stock price data to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO stock_prices (symbol, timestamp, price, volume, high, low, open, close)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                symbol,
                price_data.get('timestamp', datetime.now().timestamp()),
                price_data.get('price'),
                price_data.get('volume'),
                price_data.get('high'),
                price_data.get('low'),
                price_data.get('open'),
                price_data.get('close')
            ))
            conn.commit()

    def save_news(self, news_data: Dict[str, Any]):
        """Save news data to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO news (headline, summary, source, symbols, timestamp, url, sentiment_score)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                news_data.get('headline'),
                news_data.get('summary'),
                news_data.get('source'),
                json.dumps(news_data.get('symbols', [])),
                news_data.get('timestamp', datetime.now().timestamp()),
                news_data.get('url'),
                news_data.get('sentiment_score')
            ))
            conn.commit()

    def save_agent_recommendation(self, recommendation: Dict[str, Any]):
        """Save agent recommendation to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO agent_recommendations
                (timestamp, symbol, agent_type, recommendation, confidence, reasoning, evidence)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                recommendation.get('timestamp', datetime.now().timestamp()),
                recommendation.get('symbol'),
                recommendation.get('agent_type'),
                recommendation.get('recommendation'),
                recommendation.get('confidence'),
                recommendation.get('reasoning'),
                json.dumps(recommendation.get('evidence', {}))
            ))
            conn.commit()
            return cursor.lastrowid

    def save_agent_performance(self, performance: Dict[str, Any]):
        """Save agent performance data"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO agent_performance
                (symbol, agent_type, recommendation_id, actual_direction, accuracy_score, timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                performance.get('symbol'),
                performance.get('agent_type'),
                performance.get('recommendation_id'),
                performance.get('actual_direction'),
                performance.get('accuracy_score'),
                performance.get('timestamp', datetime.now().timestamp())
            ))
            conn.commit()

    def save_technical_indicators(self, symbol: str, indicators: Dict[str, Any]):
        """Save technical indicators to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO technical_indicators
                (symbol, timestamp, rsi, macd, macd_signal, macd_histogram,
                 bollinger_upper, bollinger_middle, bollinger_lower)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                symbol,
                indicators.get('timestamp', datetime.now().timestamp()),
                indicators.get('rsi'),
                indicators.get('macd'),
                indicators.get('macd_signal'),
                indicators.get('macd_histogram'),
                indicators.get('bollinger_upper'),
                indicators.get('bollinger_middle'),
                indicators.get('bollinger_lower')
            ))
            conn.commit()

    def get_recent_prices(self, symbol: str, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recent price data for a symbol"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT timestamp, price, volume, high, low, open, close
                FROM stock_prices
                WHERE symbol = ?
                ORDER BY timestamp DESC
                LIMIT ?
            ''', (symbol, limit))
            rows = cursor.fetchall()

        return [{
            'timestamp': row[0],
            'price': row[1],
            'volume': row[2],
            'high': row[3],
            'low': row[4],
            'open': row[5],
            'close': row[6]
        } for row in rows[::-1]]  # Reverse to get chronological order

    def get_agent_performance_history(self, agent_type: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Get recent performance history for an agent type"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT accuracy_score, timestamp
                FROM agent_performance
                WHERE agent_type = ?
                ORDER BY timestamp DESC
                LIMIT ?
            ''', (agent_type, limit))
            rows = cursor.fetchall()

        return [{
            'accuracy_score': row[0],
            'timestamp': row[1]
        } for row in rows[::-1]]  # Reverse to get chronological order
