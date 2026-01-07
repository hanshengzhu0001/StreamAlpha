#!/usr/bin/env python3
"""
Real-time log viewer dashboard for StreamAlpha
Displays logs, system status, and data in real-time
"""
import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any
import time

# Try to use Streamlit for web UI
try:
    import streamlit as st
    STREAMLIT_AVAILABLE = True
except ImportError:
    STREAMLIT_AVAILABLE = False
    print("⚠️  Streamlit not available - install with: pip install streamlit")
    print("Using simple terminal dashboard instead...")

from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

class LogViewer:
    """Real-time log viewer and system status display"""
    
    def __init__(self, log_file: str = "streamalpha.log"):
        self.log_file = Path(log_file)
        self.cache_manager = CacheManager()
        self.db_manager = DatabaseManager()
        self.last_position = 0
        
    async def initialize(self):
        """Initialize cache connection"""
        await self.cache_manager.connect()
        
    async def get_recent_logs(self, lines: int = 100) -> List[str]:
        """Get recent log lines from file"""
        try:
            if not self.log_file.exists():
                return ["Log file not found. System may not be running."]
            
            with open(self.log_file, 'r', encoding='utf-8', errors='ignore') as f:
                # Read last N lines
                all_lines = f.readlines()
                return all_lines[-lines:] if len(all_lines) > lines else all_lines
        except Exception as e:
            return [f"Error reading logs: {e}"]
    
    async def get_system_status(self) -> Dict[str, Any]:
        """Get current system status"""
        status = {
            'cache_connected': False,
            'prices': {},
            'recent_news_count': 0,
            'last_update': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        try:
            # Check cache
            status['cache_connected'] = True
            
            # Get current prices
            for symbol in ['AAPL', 'MSFT', 'NVDA']:
                price_data = await self.cache_manager.get_stock_price(symbol)
                if price_data:
                    timestamp = datetime.fromtimestamp(price_data['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
                    status['prices'][symbol] = {
                        'price': price_data.get('price'),
                        'timestamp': timestamp
                    }
                else:
                    status['prices'][symbol] = None
            
            # Get recent news count from DB
            recent_news = self.db_manager.get_recent_news(limit=10)
            status['recent_news_count'] = len(recent_news)
            
        except Exception as e:
            status['error'] = str(e)
        
        return status
    
    async def get_database_stats(self) -> Dict[str, Any]:
        """Get database statistics"""
        stats = {}
        try:
            for symbol in ['AAPL', 'MSFT', 'NVDA']:
                prices = self.db_manager.get_recent_prices(symbol, limit=1)
                if prices:
                    latest = prices[-1]
                    timestamp = datetime.fromtimestamp(latest['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
                    stats[symbol] = {
                        'latest_price': latest.get('price'),
                        'latest_timestamp': timestamp
                    }
        except Exception as e:
            stats['error'] = str(e)
        return stats

def run_streamlit_dashboard():
    """Run Streamlit web dashboard"""
    if not STREAMLIT_AVAILABLE:
        print("Streamlit not available")
        return
    
    st.set_page_config(
        page_title="StreamAlpha - Real-Time Dashboard",
        page_icon="📊",
        layout="wide"
    )
    
    st.title("📊 StreamAlpha - Real-Time Financial Analysis Platform")
    st.markdown("---")
    
    # Initialize viewer
    viewer = LogViewer()
    
    # Sidebar
    with st.sidebar:
        st.header("⚙️ Controls")
        refresh_interval = st.slider("Auto-refresh (seconds)", 1, 60, 5)
        auto_refresh = st.checkbox("Auto-refresh", value=True)
        log_lines = st.slider("Log lines to show", 10, 500, 100)
        
        if st.button("🔄 Manual Refresh"):
            st.rerun()
    
    # Main content area
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.header("📋 System Logs")
        log_container = st.container()
        
        # Get and display logs
        async def update_logs():
            await viewer.initialize()
            logs = await viewer.get_recent_logs(log_lines)
            return logs
        
        logs = asyncio.run(update_logs())
        
        with log_container:
            log_text = "".join(logs)
            st.text_area(
                "Recent Logs",
                value=log_text,
                height=600,
                key="logs",
                label_visibility="collapsed"
            )
    
    with col2:
        st.header("📊 System Status")
        
        # Get status
        async def update_status():
            await viewer.initialize()
            return await viewer.get_system_status()
        
        status = asyncio.run(update_status())
        
        # Cache status
        st.subheader("Cache")
        st.write(f"Status: {'✅ Connected' if status.get('cache_connected') else '❌ Disconnected'}")
        
        # Prices
        st.subheader("💰 Current Prices")
        for symbol, price_info in status.get('prices', {}).items():
            if price_info:
                st.metric(
                    symbol,
                    f"${price_info['price']:.2f}",
                    f"Updated: {price_info['timestamp']}"
                )
            else:
                st.write(f"{symbol}: No data")
        
        # News
        st.subheader("📰 News")
        st.write(f"Recent articles: {status.get('recent_news_count', 0)}")
        
        # Database stats
        st.subheader("💾 Database")
        async def get_db_stats():
            await viewer.initialize()
            return await viewer.get_database_stats()
        
        db_stats = asyncio.run(get_db_stats())
        for symbol, stats in db_stats.items():
            if isinstance(stats, dict) and 'latest_price' in stats:
                st.write(f"{symbol}: ${stats['latest_price']:.2f}")
                st.caption(f"Last: {stats['latest_timestamp']}")
    
    # Auto-refresh
    if auto_refresh:
        time.sleep(refresh_interval)
        st.rerun()

def run_simple_dashboard():
    """Run simple terminal-based dashboard"""
    print("=" * 80)
    print("📊 StreamAlpha - Real-Time Log Viewer")
    print("=" * 80)
    print()
    
    viewer = LogViewer()
    
    async def update_dashboard():
        await viewer.initialize()
        
        while True:
            # Clear screen (ANSI escape code)
            print("\033[2J\033[H", end="")
            
            print("=" * 80)
            print(f"📊 StreamAlpha Dashboard - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            print("=" * 80)
            print()
            
            # System Status
            print("📊 SYSTEM STATUS")
            print("-" * 80)
            status = await viewer.get_system_status()
            
            print(f"Cache: {'✅ Connected' if status.get('cache_connected') else '❌ Disconnected'}")
            print(f"Recent News: {status.get('recent_news_count', 0)} articles")
            print()
            
            # Prices
            print("💰 CURRENT PRICES")
            print("-" * 80)
            for symbol, price_info in status.get('prices', {}).items():
                if price_info:
                    print(f"{symbol:6s}: ${price_info['price']:8.2f}  (Updated: {price_info['timestamp']})")
                else:
                    print(f"{symbol:6s}: No data")
            print()
            
            # Recent Logs
            print("📋 RECENT LOGS (last 30 lines)")
            print("-" * 80)
            logs = await viewer.get_recent_logs(30)
            for line in logs:
                print(line.rstrip())
            
            print()
            print("=" * 80)
            print("Press Ctrl+C to stop")
            print(f"Auto-refresh in 5 seconds... (Last update: {datetime.now().strftime('%H:%M:%S')})")
            print()
            
            await asyncio.sleep(5)
    
    try:
        asyncio.run(update_dashboard())
    except KeyboardInterrupt:
        print("\n\n👋 Dashboard stopped")
    finally:
        asyncio.run(viewer.cache_manager.disconnect())

def main():
    """Main entry point"""
    if STREAMLIT_AVAILABLE:
        run_streamlit_dashboard()
    else:
        run_simple_dashboard()

if __name__ == "__main__":
    main()

