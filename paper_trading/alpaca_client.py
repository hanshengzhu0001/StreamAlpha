"""
Alpaca API client for live trading integration
"""
import asyncio
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta

try:
    from alpaca_trade_api import REST, TimeFrame
    ALPACA_AVAILABLE = True
except ImportError:
    ALPACA_AVAILABLE = False

from config import ALPACA_API_KEY, ALPACA_SECRET_KEY

logger = logging.getLogger(__name__)

class AlpacaTradingClient:
    """Alpaca API client for live trading"""

    def __init__(self, api_key: str = ALPACA_API_KEY, secret_key: str = ALPACA_SECRET_KEY, paper: bool = True):
        self.api_key = api_key
        self.secret_key = secret_key
        self.paper = paper
        self.api = None
        self.connected = False

        if not ALPACA_AVAILABLE:
            logger.warning("⚠️  Alpaca API library not available")
            return

        try:
            # Initialize Alpaca API
            base_url = "https://paper-api.alpaca.markets" if paper else "https://api.alpaca.markets"
            self.api = REST(self.api_key, self.secret_key, base_url)
            self.connected = True
            logger.info(f"✅ Connected to Alpaca API (Paper: {paper})")
        except Exception as e:
            logger.error(f"❌ Failed to connect to Alpaca API: {e}")
            self.connected = False

    def is_connected(self) -> bool:
        """Check if connected to Alpaca API"""
        return self.connected and ALPACA_AVAILABLE

    def get_account_info(self) -> Optional[Dict[str, Any]]:
        """Get account information"""
        if not self.is_connected():
            return None

        try:
            account = self.api.get_account()
            return {
                'id': account.id,
                'cash': float(account.cash),
                'portfolio_value': float(account.portfolio_value),
                'buying_power': float(account.buying_power),
                'status': account.status
            }
        except Exception as e:
            logger.error(f"Error getting account info: {e}")
            return None

    def get_positions(self) -> List[Dict[str, Any]]:
        """Get current positions"""
        if not self.is_connected():
            return []

        try:
            positions = self.api.list_positions()
            return [{
                'symbol': pos.symbol,
                'qty': float(pos.qty),
                'avg_entry_price': float(pos.avg_entry_price),
                'current_price': float(pos.current_price),
                'unrealized_pl': float(pos.unrealized_pl),
                'market_value': float(pos.market_value)
            } for pos in positions]
        except Exception as e:
            logger.error(f"Error getting positions: {e}")
            return []

    def get_current_price(self, symbol: str) -> Optional[float]:
        """Get current price for a symbol"""
        if not self.is_connected():
            return None

        try:
            # Get latest quote
            quote = self.api.get_latest_quote(symbol)
            return float(quote.askprice)  # Use ask price
        except Exception as e:
            logger.error(f"Error getting price for {symbol}: {e}")
            return None

    def place_market_order(self, symbol: str, qty: float, side: str) -> Optional[Dict[str, Any]]:
        """Place a market order"""
        if not self.is_connected():
            return None

        try:
            order = self.api.submit_order(
                symbol=symbol,
                qty=qty,
                side=side,
                type='market',
                time_in_force='day'
            )

            return {
                'id': order.id,
                'symbol': order.symbol,
                'qty': float(order.qty),
                'side': order.side,
                'type': order.type,
                'status': order.status,
                'submitted_at': order.submitted_at.isoformat() if order.submitted_at else None
            }
        except Exception as e:
            logger.error(f"Error placing {side} order for {symbol}: {e}")
            return None

    def get_order_status(self, order_id: str) -> Optional[Dict[str, Any]]:
        """Get order status"""
        if not self.is_connected():
            return None

        try:
            order = self.api.get_order(order_id)
            return {
                'id': order.id,
                'status': order.status,
                'filled_qty': float(order.filled_qty or 0),
                'filled_avg_price': float(order.filled_avg_price or 0),
                'submitted_at': order.submitted_at.isoformat() if order.submitted_at else None,
                'filled_at': order.filled_at.isoformat() if order.filled_at else None
            }
        except Exception as e:
            logger.error(f"Error getting order status: {e}")
            return None

    def cancel_order(self, order_id: str) -> bool:
        """Cancel an order"""
        if not self.is_connected():
            return False

        try:
            self.api.cancel_order(order_id)
            logger.info(f"Cancelled order {order_id}")
            return True
        except Exception as e:
            logger.error(f"Error cancelling order {order_id}: {e}")
            return False

    def get_historical_bars(self, symbol: str, timeframe: str = '1D', limit: int = 100) -> List[Dict[str, Any]]:
        """Get historical bar data"""
        if not self.is_connected():
            return []

        try:
            # Map timeframe string to Alpaca TimeFrame
            timeframe_map = {
                '1Min': TimeFrame.Minute,
                '5Min': TimeFrame.Minute * 5,
                '15Min': TimeFrame.Minute * 15,
                '1H': TimeFrame.Hour,
                '1D': TimeFrame.Day
            }

            tf = timeframe_map.get(timeframe, TimeFrame.Day)
            start_date = datetime.now() - timedelta(days=limit)  # Approximate

            bars = self.api.get_bars(symbol, tf, start=start_date, limit=limit)

            return [{
                'timestamp': bar.t.isoformat(),
                'open': float(bar.o),
                'high': float(bar.h),
                'low': float(bar.l),
                'close': float(bar.c),
                'volume': int(bar.v)
            } for bar in bars]

        except Exception as e:
            logger.error(f"Error getting historical bars for {symbol}: {e}")
            return []

# Global instance
_alpaca_client = None

def get_alpaca_client() -> Optional[AlpacaTradingClient]:
    """Get global Alpaca client instance"""
    global _alpaca_client
    if _alpaca_client is None:
        _alpaca_client = AlpacaTradingClient()
    return _alpaca_client

if __name__ == "__main__":
    # Test Alpaca client
    client = get_alpaca_client()
    if client and client.is_connected():
        print("Alpaca client connected")
        account = client.get_account_info()
        if account:
            print(f"Account cash: ${account['cash']}")
            print(f"Portfolio value: ${account['portfolio_value']}")
    else:
        print("Alpaca client not connected - check API keys")
