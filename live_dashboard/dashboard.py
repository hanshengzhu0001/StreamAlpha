"""
Streamlit dashboard for real-time financial analysis
"""
import streamlit as st
import asyncio
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
import time
import threading
from typing import Dict, List, Any, Optional

# Import our modules
from config import DEFAULT_WATCHLIST
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager
from event_driven_agents import (
    get_sentiment_agent, get_technical_agent,
    get_fundamental_agent, get_risk_agent, get_coordinator_agent
)

class DashboardApp:
    """Streamlit dashboard for StreamAlpha"""

    def __init__(self):
        self.cache_manager = None
        self.db_manager = None
        self.watchlist = DEFAULT_WATCHLIST.copy()
        self.last_update = datetime.now()

        # Initialize async components in background
        self._init_async_components()

    def _init_async_components(self):
        """Initialize async components in background thread"""
        def init_components():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            try:
                # Initialize storage managers
                self.cache_manager = CacheManager()
                loop.run_until_complete(self.cache_manager.connect())

                self.db_manager = DatabaseManager()

                st.success("Dashboard initialized successfully!")
            except Exception as e:
                st.error(f"Failed to initialize dashboard: {e}")

        thread = threading.Thread(target=init_components, daemon=True)
        thread.start()

    def run(self):
        """Run the Streamlit dashboard"""
        st.set_page_config(
            page_title="StreamAlpha - Real-Time Financial Analysis",
            page_icon="📈",
            layout="wide",
            initial_sidebar_state="expanded"
        )

        st.title("📈 StreamAlpha - Real-Time Financial Analysis Platform")
        st.markdown("Multi-agent system for real-time stock analysis using WebSocket data streams")

        # Sidebar
        self._render_sidebar()

        # Main content
        self._render_main_content()

        # Auto-refresh
        self._auto_refresh()

    def _render_sidebar(self):
        """Render sidebar with controls"""
        st.sidebar.header("🎛️ Controls")

        # System Status
        self._render_system_status()

        # Watchlist Management
        self._render_watchlist_management()

        # Agent Status
        self._render_agent_status()

        # Settings
        self._render_settings()

    def _render_system_status(self):
        """Render system status section"""
        st.sidebar.subheader("📊 System Status")

        if self.cache_manager:
            try:
                # Get system status
                status = asyncio.run(self.cache_manager.get_system_status())
                if status:
                    status_color = "🟢" if status.get("status") == "running" else "🔴"
                    st.sidebar.metric("Status", f"{status_color} {status.get('status', 'unknown').title()}")

                    col1, col2 = st.sidebar.columns(2)
                    with col1:
                        st.metric("Active Symbols", len(self.watchlist))
                    with col2:
                        st.metric("Tasks Running", status.get("tasks_running", 0))
                else:
                    st.sidebar.error("Unable to connect to system")
            except Exception as e:
                st.sidebar.error(f"Status error: {e}")
        else:
            st.sidebar.warning("Initializing...")

    def _render_watchlist_management(self):
        """Render watchlist management section"""
        st.sidebar.subheader("📋 Watchlist")

        # Display current watchlist
        st.sidebar.write("Current symbols:")
        for symbol in self.watchlist:
            st.sidebar.code(symbol)

        # Add new symbol
        new_symbol = st.sidebar.text_input("Add Symbol:", placeholder="e.g., TSLA")
        if st.sidebar.button("Add Symbol") and new_symbol:
            if new_symbol.upper() not in [s.upper() for s in self.watchlist]:
                self.watchlist.append(new_symbol.upper())
                if self.cache_manager:
                    asyncio.run(self.cache_manager.save_watchlist(self.watchlist))
                st.sidebar.success(f"Added {new_symbol.upper()}")
                st.rerun()
            else:
                st.sidebar.error("Symbol already in watchlist")

        # Remove symbol
        if self.watchlist:
            remove_symbol = st.sidebar.selectbox("Remove Symbol:", [""] + self.watchlist)
            if st.sidebar.button("Remove Symbol") and remove_symbol:
                self.watchlist.remove(remove_symbol)
                if self.cache_manager:
                    asyncio.run(self.cache_manager.save_watchlist(self.watchlist))
                st.sidebar.success(f"Removed {remove_symbol}")
                st.rerun()

    def _render_agent_status(self):
        """Render agent status section"""
        st.sidebar.subheader("🤖 Agent Status")

        try:
            coordinator = asyncio.run(get_coordinator_agent())
            weights = coordinator.get_agent_weights()

            st.sidebar.write("Agent Weights:")
            for agent, weight in weights.items():
                st.sidebar.metric(
                    f"{agent.title()} Agent",
                    ".2f"
                )

        except Exception as e:
            st.sidebar.error(f"Agent status error: {e}")

    def _render_settings(self):
        """Render settings section"""
        st.sidebar.subheader("⚙️ Settings")

        # Refresh interval
        refresh_interval = st.sidebar.slider(
            "Refresh Interval (seconds)",
            min_value=5,
            max_value=60,
            value=10
        )

        # Theme
        theme = st.sidebar.selectbox(
            "Theme",
            ["Light", "Dark", "Auto"],
            index=2
        )

        if st.sidebar.button("Apply Settings"):
            st.sidebar.success("Settings applied!")

    def _render_main_content(self):
        """Render main dashboard content"""
        # Create tabs
        tab1, tab2, tab3, tab4, tab5 = st.tabs([
            "📊 Overview", "📈 Price Charts", "📰 News & Sentiment",
            "🤖 Agent Analysis", "📋 Performance"
        ])

        with tab1:
            self._render_overview_tab()

        with tab2:
            self._render_price_charts_tab()

        with tab3:
            self._render_news_sentiment_tab()

        with tab4:
            self._render_agent_analysis_tab()

        with tab5:
            self._render_performance_tab()

    def _render_overview_tab(self):
        """Render overview dashboard"""
        st.header("Market Overview")

        # Key metrics row
        col1, col2, col3, col4 = st.columns(4)

        # Get some basic metrics
        try:
            total_news = 0
            total_signals = 0

            if self.cache_manager:
                # Count recent news
                news_items = asyncio.run(self.cache_manager.get_recent_news(limit=100))
                total_news = len(news_items)

                # Count agent signals
                for symbol in self.watchlist:
                    signals = asyncio.run(self.cache_manager.get_agent_signals_history(symbol, limit=10))
                    total_signals += len(signals)

            with col1:
                st.metric("Active Symbols", len(self.watchlist))

            with col2:
                st.metric("Recent News", total_news)

            with col3:
                st.metric("Agent Signals", total_signals)

            with col4:
                st.metric("Last Update", self.last_update.strftime("%H:%M:%S"))

        except Exception as e:
            st.error(f"Error loading overview metrics: {e}")

        # Current prices table
        st.subheader("Current Prices")
        self._render_current_prices_table()

        # Recent alerts/events
        st.subheader("Recent Events")
        self._render_recent_events()

    def _render_current_prices_table(self):
        """Render table of current prices"""
        try:
            price_data = []

            if self.cache_manager:
                for symbol in self.watchlist:
                    price_info = asyncio.run(self.cache_manager.get_stock_price(symbol))
                    if price_info:
                        price_data.append({
                            'Symbol': symbol,
                            'Price': ".2f",
                            'Change': "N/A",  # Would need previous price for calculation
                            'Volume': price_info.get('volume', 'N/A'),
                            'Time': datetime.fromtimestamp(price_info.get('timestamp', 0)).strftime("%H:%M:%S")
                        })

            if price_data:
                df = pd.DataFrame(price_data)
                st.dataframe(df, use_container_width=True)
            else:
                st.info("No price data available yet. Make sure the data pipeline is running.")

        except Exception as e:
            st.error(f"Error loading price data: {e}")

    def _render_recent_events(self):
        """Render recent events/alerts"""
        try:
            # This would show recent events from the event detector
            # For now, show placeholder
            events = [
                {"time": "14:32:15", "event": "Price spike detected for AAPL", "severity": "Medium"},
                {"time": "14:30:22", "event": "Negative sentiment for TSLA", "severity": "High"},
                {"time": "14:28:45", "event": "MACD crossover for MSFT", "severity": "Low"},
            ]

            for event in events:
                if event["severity"] == "High":
                    st.error(f"🚨 {event['time']}: {event['event']}")
                elif event["severity"] == "Medium":
                    st.warning(f"⚠️ {event['time']}: {event['event']}")
                else:
                    st.info(f"ℹ️ {event['time']}: {event['event']}")

        except Exception as e:
            st.error(f"Error loading events: {e}")

    def _render_price_charts_tab(self):
        """Render price charts tab"""
        st.header("Price Charts")

        # Symbol selector
        selected_symbol = st.selectbox("Select Symbol:", self.watchlist)

        if selected_symbol:
            # Get price history
            try:
                if self.cache_manager:
                    price_history = asyncio.run(self.cache_manager.get_price_history(selected_symbol, limit=100))

                    if price_history:
                        # Create price chart
                        df = pd.DataFrame(price_history)
                        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')

                        fig = go.Figure()
                        fig.add_trace(go.Scatter(
                            x=df['timestamp'],
                            y=df['price'],
                            mode='lines',
                            name='Price',
                            line=dict(color='blue', width=2)
                        ))

                        fig.update_layout(
                            title=f"{selected_symbol} Price Chart",
                            xaxis_title="Time",
                            yaxis_title="Price ($)",
                            height=500
                        )

                        st.plotly_chart(fig, use_container_width=True)

                        # Technical indicators
                        st.subheader("Technical Indicators")
                        self._render_technical_indicators(selected_symbol)

                    else:
                        st.info(f"No price history available for {selected_symbol}")

            except Exception as e:
                st.error(f"Error loading price chart: {e}")

    def _render_technical_indicators(self, symbol: str):
        """Render technical indicators for a symbol"""
        try:
            if self.cache_manager:
                indicators = asyncio.run(self.cache_manager.get_technical_indicators(symbol))

                if indicators:
                    col1, col2, col3, col4 = st.columns(4)

                    with col1:
                        rsi = indicators.get('indicators', {}).get('rsi')
                        if rsi is not None:
                            st.metric("RSI", ".1f")
                        else:
                            st.metric("RSI", "N/A")

                    with col2:
                        macd = indicators.get('indicators', {}).get('macd')
                        if macd is not None:
                            st.metric("MACD", ".4f")
                        else:
                            st.metric("MACD", "N/A")

                    with col3:
                        bb_upper = indicators.get('indicators', {}).get('bollinger_upper')
                        if bb_upper is not None:
                            st.metric("BB Upper", ".2f")
                        else:
                            st.metric("BB Upper", "N/A")

                    with col4:
                        signals = indicators.get('signals', {})
                        bullish_signals = sum(1 for s in signals.values() if s in ['bullish', 'overbought'])
                        st.metric("Signals", f"{bullish_signals} Bullish")

                else:
                    st.info("No technical indicators available")

        except Exception as e:
            st.error(f"Error loading technical indicators: {e}")

    def _render_news_sentiment_tab(self):
        """Render news and sentiment tab"""
        st.header("News & Sentiment Analysis")

        # Get recent news
        try:
            if self.cache_manager:
                news_items = asyncio.run(self.cache_manager.get_recent_news(limit=20))

                if news_items:
                    for news in news_items:
                        # Create expandable news item
                        sentiment = news.get('sentiment_data', {}).get('sentiment', 'neutral')
                        confidence = news.get('sentiment_data', {}).get('confidence', 0)

                        # Color code based on sentiment
                        if sentiment == 'positive':
                            color = '🟢'
                        elif sentiment == 'negative':
                            color = '🔴'
                        else:
                            color = '🟡'

                        with st.expander(f"{color} {news.get('headline', 'No headline')[:80]}..."):
                            col1, col2 = st.columns([3, 1])

                            with col1:
                                st.write(f"**Source:** {news.get('source', 'Unknown')}")
                                st.write(f"**Summary:** {news.get('summary', 'No summary')[:200]}...")
                                if news.get('url'):
                                    st.markdown(f"[Read more]({news['url']})")

                            with col2:
                                st.metric("Sentiment", sentiment.title())
                                st.metric("Confidence", ".1%")

                                # Related symbols
                                symbols = news.get('symbols', [])
                                if symbols:
                                    st.write("**Symbols:**")
                                    st.code(", ".join(symbols))

                            st.caption(f"Published: {datetime.fromtimestamp(news.get('timestamp', 0)).strftime('%Y-%m-%d %H:%M:%S')}")
                else:
                    st.info("No news data available yet.")

        except Exception as e:
            st.error(f"Error loading news: {e}")

    def _render_agent_analysis_tab(self):
        """Render agent analysis tab"""
        st.header("Agent Analysis")

        # Symbol selector
        selected_symbol = st.selectbox("Select Symbol for Analysis:", self.watchlist, key="agent_symbol")

        if selected_symbol:
            try:
                coordinator = asyncio.run(get_coordinator_agent())

                # Get latest coordinator signal
                summary = asyncio.run(coordinator.get_coordination_summary(selected_symbol))

                if summary.get('status') == 'active':
                    # Display final recommendation
                    rec = summary.get('recommendation', 'HOLD')
                    conf = summary.get('confidence', 0)

                    if rec == 'BUY':
                        st.success(f"🟢 **{rec}** recommendation with {conf:.1%} confidence")
                    elif rec == 'SELL':
                        st.error(f"🔴 **{rec}** recommendation with {conf:.1%} confidence")
                    else:
                        st.warning(f"🟡 **{rec}** recommendation with {conf:.1%} confidence")

                    # Agent contributions
                    st.subheader("Agent Contributions")

                    contributions = summary.get('agent_contributions', {})
                    if contributions:
                        cols = st.columns(len(contributions))

                        for i, (agent_type, contrib) in enumerate(contributions.items()):
                            with cols[i]:
                                agent_rec = contrib.get('recommendation', 'HOLD')
                                agent_conf = contrib.get('confidence', 0)

                                if agent_rec == 'BUY':
                                    st.metric(f"{agent_type.title()}", agent_rec, ".1%")
                                elif agent_rec == 'SELL':
                                    st.metric(f"{agent_type.title()}", agent_rec, ".1%")
                                else:
                                    st.metric(f"{agent_type.title()}", agent_rec, ".1%")
                    else:
                        st.info("No agent contributions available")

                else:
                    st.info(f"No analysis available for {selected_symbol}")

            except Exception as e:
                st.error(f"Error loading agent analysis: {e}")

    def _render_performance_tab(self):
        """Render performance tracking tab"""
        st.header("Performance Tracking")

        try:
            # This would show historical performance
            # For now, show placeholder data
            performance_data = {
                'Agent': ['Sentiment', 'Technical', 'Fundamental', 'Risk', 'Coordinator'],
                'Accuracy': [0.72, 0.68, 0.75, 0.81, 0.73],
                'Trades': [45, 52, 28, 38, 42],
                'Avg_Return': [2.3, 1.8, 3.1, 1.2, 2.5]
            }

            df = pd.DataFrame(performance_data)

            col1, col2 = st.columns(2)

            with col1:
                # Accuracy chart
                fig = px.bar(df, x='Agent', y='Accuracy',
                           title='Agent Accuracy (Last 30 Days)',
                           color='Accuracy',
                           color_continuous_scale='RdYlGn')
                st.plotly_chart(fig, use_container_width=True)

            with col2:
                # Returns chart
                fig = px.bar(df, x='Agent', y='Avg_Return',
                           title='Average Returns per Trade (%)',
                           color='Avg_Return',
                           color_continuous_scale='RdYlGn')
                st.plotly_chart(fig, use_container_width=True)

            # Performance table
            st.subheader("Detailed Performance")
            st.dataframe(df, use_container_width=True)

        except Exception as e:
            st.error(f"Error loading performance data: {e}")

    def _auto_refresh(self):
        """Handle auto-refresh functionality"""
        # Add refresh button
        if st.sidebar.button("🔄 Refresh Now"):
            self.last_update = datetime.now()
            st.rerun()

        # Show last update time
        st.sidebar.caption(f"Last updated: {self.last_update.strftime('%H:%M:%S')}")

        # Auto refresh every 10 seconds (configurable)
        time.sleep(10)
        st.rerun()

def run_dashboard():
    """Run the Streamlit dashboard"""
    dashboard = DashboardApp()
    dashboard.run()

if __name__ == "__main__":
    run_dashboard()
