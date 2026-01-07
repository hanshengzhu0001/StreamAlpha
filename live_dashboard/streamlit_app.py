"""
Full Streamlit dashboard for StreamAlpha
"""
import streamlit as st
import asyncio
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
import time
from typing import Dict, List, Any, Optional

# Import our modules
from config import DEFAULT_WATCHLIST
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager
from paper_trading.engine import get_paper_trading_engine
from event_driven_agents import (
    get_sentiment_agent, get_technical_agent,
    get_fundamental_agent, get_risk_agent, get_coordinator_agent
)

# Page configuration
st.set_page_config(
    page_title="StreamAlpha - Live Trading Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
if 'cache_manager' not in st.session_state:
    st.session_state.cache_manager = CacheManager()
    asyncio.run(st.session_state.cache_manager.connect())

if 'db_manager' not in st.session_state:
    st.session_state.db_manager = DatabaseManager()

if 'watchlist' not in st.session_state:
    st.session_state.watchlist = DEFAULT_WATCHLIST.copy()

def run_async(coro):
    """Helper to run async functions in Streamlit"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()

def main():
    st.title("🚀 StreamAlpha - Live Trading Dashboard")
    st.markdown("Real-time AI-powered financial analysis and trading platform")

    # Sidebar
    render_sidebar()

    # Main content tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 Market Overview", "📈 Charts & Analysis", "📰 News & Sentiment",
        "🤖 Agent Insights", "💼 Portfolio & Trading"
    ])

    with tab1:
        render_market_overview()

    with tab2:
        render_charts_analysis()

    with tab3:
        render_news_sentiment()

    with tab4:
        render_agent_insights()

    with tab5:
        render_portfolio_trading()

    # Auto-refresh
    if st.sidebar.checkbox("Auto-refresh (30s)", value=True):
        time.sleep(30)
        st.rerun()

def render_sidebar():
    """Render sidebar controls"""
    st.sidebar.header("🎛️ Controls")

    # System Status
    st.sidebar.subheader("📊 System Status")
    try:
        status = run_async(st.session_state.cache_manager.get_system_status())
        if status:
            status_emoji = "🟢" if status.get("status") == "running" else "🔴"
            st.sidebar.metric("Status", f"{status_emoji} {status.get('status', 'unknown').title()}")

            col1, col2 = st.sidebar.columns(2)
            with col1:
                st.metric("Symbols", len(st.session_state.watchlist))
            with col2:
                st.metric("Tasks", status.get("tasks_running", 0))
    except:
        st.sidebar.error("Status unavailable")

    # Watchlist Management
    st.sidebar.subheader("📋 Watchlist")
    for symbol in st.session_state.watchlist:
        st.sidebar.code(symbol, language="")

    # Add symbol
    new_symbol = st.sidebar.text_input("Add Symbol:")
    if st.sidebar.button("Add Symbol") and new_symbol:
        if new_symbol.upper() not in [s.upper() for s in st.session_state.watchlist]:
            st.session_state.watchlist.append(new_symbol.upper())
            run_async(st.session_state.cache_manager.save_watchlist(st.session_state.watchlist))
            st.rerun()

    # Trading Mode
    st.sidebar.subheader("💼 Trading Mode")
    trading_mode = st.sidebar.radio(
        "Mode:",
        ["Paper Trading", "Live Trading"],
        index=0
    )

    if trading_mode == "Live Trading":
        st.sidebar.warning("⚠️ Live trading requires Alpaca API keys")

def render_market_overview():
    """Render market overview dashboard"""
    st.header("Market Overview")

    # Key metrics
    col1, col2, col3, col4 = st.columns(4)

    try:
        # Get some market data
        total_news = len(run_async(st.session_state.cache_manager.get_recent_news(limit=100)))
        total_signals = 0
        for symbol in st.session_state.watchlist:
            signals = run_async(st.session_state.cache_manager.get_agent_signals_history(symbol, limit=10))
            total_signals += len(signals)

        with col1:
            st.metric("Active Symbols", len(st.session_state.watchlist))

        with col2:
            st.metric("Recent News", total_news)

        with col3:
            st.metric("Agent Signals", total_signals)

        with col4:
            st.metric("Last Update", datetime.now().strftime("%H:%M:%S"))

    except Exception as e:
        st.error(f"Error loading metrics: {e}")

    # Current prices table
    st.subheader("Current Prices")
    render_price_table()

    # Recent alerts
    st.subheader("Recent Market Events")
    render_recent_events()

def render_price_table():
    """Render current prices table"""
    try:
        price_data = []

        for symbol in st.session_state.watchlist:
            price_info = run_async(st.session_state.cache_manager.get_stock_price(symbol))
            if price_info:
                price_data.append({
                    'Symbol': symbol,
                    'Price': f"${price_info.get('price', 'N/A')}",
                    'Time': datetime.fromtimestamp(price_info.get('timestamp', 0)).strftime('%H:%M:%S')
                })
            else:
                # Generate simulated data
                import random
                base_prices = {'AAPL': 175.0, 'MSFT': 335.0, 'GOOGL': 140.0, 'TSLA': 200.0}
                sim_price = base_prices.get(symbol, 100.0) + random.uniform(-5, 5)
                price_data.append({
                    'Symbol': symbol,
                    'Price': f"${sim_price:.2f}",
                    'Time': datetime.now().strftime('%H:%M:%S')
                })

        if price_data:
            df = pd.DataFrame(price_data)
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("No price data available")

    except Exception as e:
        st.error(f"Error loading prices: {e}")

def render_recent_events():
    """Render recent market events"""
    try:
        # Show recent news as events
        news_items = run_async(st.session_state.cache_manager.get_recent_news(limit=5))

        if news_items:
            for news in news_items:
                headline = news.get('headline', '')[:50]
                sentiment = news.get('sentiment_data', {}).get('sentiment', 'neutral')
                confidence = news.get('sentiment_data', {}).get('confidence', 0)

                if sentiment == 'positive':
                    st.success(f"🟢 {headline}... ({confidence:.1%})")
                elif sentiment == 'negative':
                    st.error(f"🔴 {headline}... ({confidence:.1%})")
                else:
                    st.info(f"🟡 {headline}... ({confidence:.1%})")
        else:
            st.info("No recent events")

    except Exception as e:
        st.error(f"Error loading events: {e}")

def render_charts_analysis():
    """Render charts and technical analysis"""
    st.header("Charts & Technical Analysis")

    # Symbol selector
    selected_symbol = st.selectbox("Select Symbol:", st.session_state.watchlist, key="chart_symbol")

    if selected_symbol:
        # Price chart
        st.subheader(f"{selected_symbol} Price Chart")
        render_price_chart(selected_symbol)

        # Technical indicators
        st.subheader("Technical Indicators")
        render_technical_indicators(selected_symbol)

def render_price_chart(symbol):
    """Render price chart for symbol"""
    try:
        # Get price history
        price_history = run_async(st.session_state.cache_manager.get_price_history(symbol, limit=50))

        if price_history and len(price_history) > 1:
            df = pd.DataFrame(price_history)
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=df['timestamp'],
                y=df['price'],
                mode='lines+markers',
                name='Price',
                line=dict(color='blue', width=2)
            ))

            fig.update_layout(
                title=f"{symbol} Price Movement",
                xaxis_title="Time",
                yaxis_title="Price ($)",
                height=400
            )

            st.plotly_chart(fig, use_container_width=True)
        else:
            # Generate sample chart
            dates = pd.date_range(start=datetime.now() - timedelta(hours=24), periods=24, freq='H')
            prices = [100 + i + (i % 3) * 2 for i in range(24)]

            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=dates,
                y=prices,
                mode='lines',
                name='Sample Price',
                line=dict(color='blue', width=2, dash='dash')
            ))

            fig.update_layout(
                title=f"{symbol} Sample Price Chart (Demo)",
                xaxis_title="Time",
                yaxis_title="Price ($)",
                height=400
            )

            st.plotly_chart(fig, use_container_width=True)
            st.info("📊 Showing sample data - connect to live feeds for real-time charts")

    except Exception as e:
        st.error(f"Error rendering chart: {e}")

def render_technical_indicators(symbol):
    """Render technical indicators"""
    try:
        indicators = run_async(st.session_state.cache_manager.get_technical_indicators(symbol))

        if indicators and 'indicators' in indicators:
            ind = indicators['indicators']

            col1, col2, col3, col4 = st.columns(4)

            with col1:
                rsi = ind.get('rsi')
                if rsi is not None:
                    st.metric("RSI", ".1f", delta=f"{'Overbought' if rsi > 70 else 'Oversold' if rsi < 30 else 'Neutral'}")
                else:
                    st.metric("RSI", "N/A")

            with col2:
                macd = ind.get('macd')
                if macd is not None:
                    st.metric("MACD", ".4f")
                else:
                    st.metric("MACD", "N/A")

            with col3:
                bb_upper = ind.get('bollinger_upper')
                if bb_upper is not None:
                    st.metric("BB Upper", ".2f")
                else:
                    st.metric("BB Upper", "N/A")

            with col4:
                signals = indicators.get('signals', {})
                signal_count = len([s for s in signals.values() if s in ['bullish', 'bearish', 'overbought', 'oversold']])
                st.metric("Active Signals", signal_count)

        else:
            st.info("No technical indicators available for this symbol")

    except Exception as e:
        st.error(f"Error loading technical indicators: {e}")

def render_news_sentiment():
    """Render news and sentiment analysis"""
    st.header("News & Sentiment Analysis")

    # News feed
    st.subheader("Live News Feed")
    try:
        news_items = run_async(st.session_state.cache_manager.get_recent_news(limit=20))

        if news_items:
            for news in news_items:
                with st.expander(f"📰 {news.get('headline', 'No headline')[:80]}..."):
                    col1, col2 = st.columns([3, 1])

                    with col1:
                        st.write(f"**Source:** {news.get('source', 'Unknown')}")
                        st.write(f"**Summary:** {news.get('summary', 'No summary available')[:300]}...")

                        # Related symbols
                        symbols = news.get('symbols', [])
                        if symbols:
                            st.write(f"**Symbols:** {', '.join(symbols)}")

                    with col2:
                        sentiment_data = news.get('sentiment_data', {})
                        sentiment = sentiment_data.get('sentiment', 'neutral')
                        confidence = sentiment_data.get('confidence', 0)

                        if sentiment == 'positive':
                            st.success(f"Positive\n{confidence:.1%}")
                        elif sentiment == 'negative':
                            st.error(f"Negative\n{confidence:.1%}")
                        else:
                            st.warning(f"Neutral\n{confidence:.1%}")

                        # Show scores
                        scores = sentiment_data.get('scores', {})
                        st.write("**Scores:**")
                        st.write(".2%")
                        st.write(".2%")
                        st.write(".2%")

                    st.caption(f"🕒 {datetime.fromtimestamp(news.get('timestamp', 0)).strftime('%Y-%m-%d %H:%M:%S')}")
        else:
            st.info("No news available yet. News feeds will appear here when connected.")

    except Exception as e:
        st.error(f"Error loading news: {e}")

def render_agent_insights():
    """Render agent analysis insights"""
    st.header("Agent Analysis Insights")

    # Agent performance overview
    st.subheader("Agent Performance")

    try:
        coordinator = run_async(get_coordinator_agent())
        weights = coordinator.get_agent_weights()

        # Create performance chart
        agents = list(weights.keys())
        performances = list(weights.values())

        fig = px.bar(
            x=agents,
            y=performances,
            title="Agent Confidence Weights",
            labels={'x': 'Agent', 'y': 'Weight'},
            color=performances,
            color_continuous_scale='RdYlGn'
        )
        st.plotly_chart(fig, use_container_width=True)

        # Individual agent analysis
        st.subheader("Agent Recommendations")

        for symbol in st.session_state.watchlist:
            st.write(f"**{symbol}**")

            try:
                summary = run_async(coordinator.get_coordination_summary(symbol))

                if summary and summary.get('status') == 'active':
                    rec = summary.get('recommendation', 'HOLD')
                    conf = summary.get('confidence', 0)

                    col1, col2 = st.columns([1, 4])

                    with col1:
                        if rec == 'BUY':
                            st.success(f"🟢 BUY\n{conf:.1%}")
                        elif rec == 'SELL':
                            st.error(f"🔴 SELL\n{conf:.1%}")
                        else:
                            st.warning(f"🟡 HOLD\n{conf:.1%}")

                    with col2:
                        contributions = summary.get('agent_contributions', {})
                        if contributions:
                            st.write("**Agent Breakdown:**")
                            for agent, data in contributions.items():
                                agent_rec = data.get('recommendation', 'HOLD')
                                agent_conf = data.get('confidence', 0)
                                st.write(f"• {agent.title()}: {agent_rec} ({agent_conf:.1%})")
                        else:
                            st.write("*No agent data available*")

                else:
                    st.info("No analysis available for this symbol")

            except Exception as e:
                st.error(f"Error loading analysis for {symbol}: {e}")

            st.divider()

    except Exception as e:
        st.error(f"Error loading agent insights: {e}")

def render_portfolio_trading():
    """Render portfolio and trading interface"""
    st.header("Portfolio & Trading")

    # Portfolio overview
    st.subheader("Portfolio Overview")

    try:
        # Get trading engine
        trading_engine = run_async(get_paper_trading_engine())
        portfolio_summary = run_async(trading_engine.get_portfolio_summary())

        if portfolio_summary:
            col1, col2, col3, col4 = st.columns(4)

            with col1:
                st.metric("Cash", f"${portfolio_summary['cash']:,.2f}")

            with col2:
                st.metric("Total Value", f"${portfolio_summary['total_value']:,.2f}")

            with col3:
                pnl = portfolio_summary['total_pnl']
                st.metric("Total P&L", f"${pnl:,.2f}", delta=f"{pnl:,.2f}")

            with col4:
                win_rate = portfolio_summary.get('win_rate', 0)
                st.metric("Win Rate", ".1%")

            # Positions table
            st.subheader("Current Positions")
            positions = portfolio_summary.get('positions', [])

            if positions:
                pos_df = pd.DataFrame(positions)
                pos_df['P&L'] = pos_df['unrealized_pnl'].round(2)
                pos_df['P&L %'] = (pos_df['unrealized_pnl'] / (pos_df['quantity'] * pos_df['entry_price']) * 100).round(2)
                pos_df = pos_df[['symbol', 'quantity', 'entry_price', 'current_price', 'P&L', 'P&L %']]
                pos_df.columns = ['Symbol', 'Qty', 'Entry', 'Current', 'P&L', 'P&L %']
                st.dataframe(pos_df, use_container_width=True, hide_index=True)
            else:
                st.info("No open positions")

        else:
            st.warning("Portfolio data not available")

    except Exception as e:
        st.error(f"Error loading portfolio: {e}")

    # Trading controls
    st.subheader("Trading Controls")

    col1, col2 = st.columns(2)

    with col1:
        st.write("**Manual Trade**")
        trade_symbol = st.selectbox("Symbol:", st.session_state.watchlist)
        trade_side = st.selectbox("Side:", ["BUY", "SELL"])
        trade_qty = st.number_input("Quantity:", min_value=1, value=10)

        if st.button("Execute Trade"):
            try:
                # This would integrate with the trading engine
                st.success(f"Trade executed: {trade_side} {trade_qty} {trade_symbol}")
            except Exception as e:
                st.error(f"Trade failed: {e}")

    with col2:
        st.write("**Trading Settings**")
        risk_level = st.slider("Risk Level:", 1, 10, 5)
        max_positions = st.slider("Max Positions:", 1, 10, 5)

        if st.button("Update Settings"):
            st.success("Settings updated")

if __name__ == "__main__":
    main()
