"""
Paper trading engine for simulating trades based on agent recommendations
"""
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
import json

from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager
from .alpaca_client import get_alpaca_client, AlpacaTradingClient

logger = logging.getLogger(__name__)

@dataclass
class Position:
    """Represents a trading position"""
    symbol: str
    quantity: float
    entry_price: float
    entry_time: datetime
    current_price: float = 0.0
    unrealized_pnl: float = 0.0
    status: str = "open"  # open, closed
    exit_price: float = 0.0
    exit_time: Optional[datetime] = None
    realized_pnl: float = 0.0

@dataclass
class Trade:
    """Represents a completed trade"""
    symbol: str
    side: str  # BUY or SELL
    quantity: float
    price: float
    timestamp: datetime
    agent_recommendation: str
    agent_confidence: float
    reasoning: str = ""

@dataclass
class Portfolio:
    """Paper trading portfolio"""
    cash: float = 100000.0  # Starting capital
    positions: Dict[str, Position] = field(default_factory=dict)
    trades: List[Trade] = field(default_factory=list)
    total_value: float = 100000.0
    total_pnl: float = 0.0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0

    def calculate_total_value(self, current_prices: Dict[str, float]) -> float:
        """Calculate total portfolio value"""
        position_value = 0.0
        for symbol, position in self.positions.items():
            current_price = current_prices.get(symbol, position.current_price)
            position_value += position.quantity * current_price

        return self.cash + position_value

    def get_open_positions_value(self) -> float:
        """Get value of open positions"""
        return sum(pos.quantity * pos.current_price for pos in self.positions.values())

class PaperTradingEngine:
    """Paper trading engine with optional live trading via Alpaca"""

    def __init__(self,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None,
                 initial_capital: float = 100000.0,
                 live_trading: bool = False):
        self.cache_manager = cache_manager or CacheManager()
        self.db_manager = db_manager or DatabaseManager()
        self.portfolio = Portfolio(cash=initial_capital)
        self.live_trading = live_trading
        self.alpaca_client = None

        # Trading parameters
        self.position_size_pct = 0.1  # 10% of portfolio per trade
        self.max_positions = 5  # Maximum concurrent positions
        self.min_confidence = 0.6  # Minimum confidence for trades
        self.stop_loss_pct = 0.05  # 5% stop loss
        self.take_profit_pct = 0.10  # 10% take profit

        if self.live_trading:
            self.alpaca_client = get_alpaca_client()
            if self.alpaca_client and self.alpaca_client.is_connected():
                logger.info("✅ Live trading enabled with Alpaca")
                # Sync portfolio with Alpaca
                self._sync_with_alpaca()
            else:
                logger.warning("⚠️  Alpaca not available, falling back to paper trading")
                self.live_trading = False

    async def initialize(self):
        """Initialize the paper trading engine"""
        logger.info("Initializing Paper Trading Engine...")

        await self.cache_manager.connect()

        if self.live_trading:
            logger.info("📈 Live trading mode enabled")
        else:
            logger.info("📊 Paper trading mode (simulation)")

        logger.info("Paper Trading Engine initialized")

    def _sync_with_alpaca(self):
        """Sync portfolio with Alpaca account"""
        if not self.alpaca_client:
            return

        try:
            account_info = self.alpaca_client.get_account_info()
            if account_info:
                self.portfolio.cash = account_info['cash']
                self.portfolio.total_value = account_info['portfolio_value']

                # Sync positions
                alpaca_positions = self.alpaca_client.get_positions()
                for pos in alpaca_positions:
                    symbol = pos['symbol']
                    position = Position(
                        symbol=symbol,
                        quantity=pos['qty'],
                        entry_price=pos['avg_entry_price'],
                        entry_time=datetime.now(),  # Approximate
                        current_price=pos['current_price']
                    )
                    self.portfolio.positions[symbol] = position

                logger.info("✅ Portfolio synced with Alpaca")

        except Exception as e:
            logger.error(f"Error syncing with Alpaca: {e}")

    async def process_recommendation(self, symbol: str, recommendation: Dict[str, Any]):
        """Process an agent recommendation and execute trade if conditions met"""
        try:
            rec = recommendation.get('recommendation', 'HOLD')
            confidence = recommendation.get('confidence', 0.0)
            agent_type = recommendation.get('agent_type', 'unknown')

            # Only trade on high-confidence BUY/SELL recommendations
            if rec not in ['BUY', 'SELL'] or confidence < self.min_confidence:
                logger.debug(f"Ignoring {rec} recommendation for {symbol} (confidence: {confidence})")
                return

            # Check if we can open new position
            if rec == 'BUY' and len(self.portfolio.positions) >= self.max_positions:
                logger.info(f"Maximum positions reached, skipping BUY for {symbol}")
                return

            # Get current price
            price_data = await self.cache_manager.get_stock_price(symbol)
            if not price_data:
                logger.warning(f"No price data available for {symbol}")
                return

            current_price = price_data.get('price')
            if not current_price:
                return

            # Execute trade
            if rec == 'BUY':
                await self._execute_buy(symbol, current_price, recommendation)
            elif rec == 'SELL':
                await self._execute_sell(symbol, current_price, recommendation)

            # Update portfolio
            await self._update_portfolio(current_price)

        except Exception as e:
            logger.error(f"Error processing recommendation for {symbol}: {e}")

    async def _execute_buy(self, symbol: str, price: float, recommendation: Dict[str, Any]):
        """Execute a BUY order"""
        try:
            if self.live_trading and self.alpaca_client:
                # Live trading with Alpaca
                account_info = self.alpaca_client.get_account_info()
                if not account_info:
                    logger.error("Cannot get Alpaca account info")
                    return

                # Calculate position size based on buying power
                buying_power = account_info['buying_power']
                position_value = buying_power * self.position_size_pct
                quantity = int(position_value / price)  # Alpaca requires integer quantities

                if quantity <= 0:
                    logger.warning(f"Insufficient buying power for {symbol}")
                    return

                # Place live order
                order_result = self.alpaca_client.place_market_order(symbol, quantity, 'buy')
                if order_result:
                    logger.info(f"✅ Live BUY order placed: {quantity} {symbol} (Order ID: {order_result['id']})")

                    # Create position (will be updated when filled)
                    position = Position(
                        symbol=symbol,
                        quantity=quantity,
                        entry_price=price,
                        entry_time=datetime.now(),
                        current_price=price
                    )
                    self.portfolio.positions[symbol] = position

                    # Record trade
                    trade = Trade(
                        symbol=symbol,
                        side='BUY',
                        quantity=quantity,
                        price=price,
                        timestamp=datetime.now(),
                        agent_recommendation=recommendation.get('recommendation', 'BUY'),
                        agent_confidence=recommendation.get('confidence', 0.0),
                        reasoning=recommendation.get('reasoning', '')
                    )
                    self.portfolio.trades.append(trade)
                else:
                    logger.error(f"Failed to place live BUY order for {symbol}")

            else:
                # Paper trading simulation
                # Calculate position size
                portfolio_value = self.portfolio.calculate_total_value({})
                position_value = portfolio_value * self.position_size_pct
                quantity = position_value / price

                # Check if we have enough cash
                cost = quantity * price
                if cost > self.portfolio.cash:
                    logger.warning(f"Insufficient cash for {symbol} position. Need ${cost:.2f}, have ${self.portfolio.cash:.2f}")
                    return

                # Create position
                position = Position(
                    symbol=symbol,
                    quantity=quantity,
                    entry_price=price,
                    entry_time=datetime.now(),
                    current_price=price
                )

                # Update portfolio
                self.portfolio.cash -= cost
                self.portfolio.positions[symbol] = position

                # Record trade
                trade = Trade(
                    symbol=symbol,
                    side='BUY',
                    quantity=quantity,
                    price=price,
                    timestamp=datetime.now(),
                    agent_recommendation=recommendation.get('recommendation', 'BUY'),
                    agent_confidence=recommendation.get('confidence', 0.0),
                    reasoning=recommendation.get('reasoning', '')
                )
                self.portfolio.trades.append(trade)

                logger.info(f"📊 Paper BUY: {quantity:.2f} {symbol} @ ${price:.2f} (Total: ${cost:.2f})")

        except Exception as e:
            logger.error(f"Error executing BUY for {symbol}: {e}")

    async def _execute_sell(self, symbol: str, price: float, recommendation: Dict[str, Any]):
        """Execute a SELL order (close position)"""
        try:
            if symbol not in self.portfolio.positions:
                logger.debug(f"No position in {symbol} to sell")
                return

            position = self.portfolio.positions[symbol]

            # Calculate P&L
            cost_basis = position.quantity * position.entry_price
            sale_value = position.quantity * price
            realized_pnl = sale_value - cost_basis

            # Update position
            position.status = 'closed'
            position.exit_price = price
            position.exit_time = datetime.now()
            position.realized_pnl = realized_pnl

            # Update portfolio
            self.portfolio.cash += sale_value
            self.portfolio.total_pnl += realized_pnl

            # Record trade
            trade = Trade(
                symbol=symbol,
                side='SELL',
                quantity=position.quantity,
                price=price,
                timestamp=datetime.now(),
                agent_recommendation=recommendation.get('recommendation', 'SELL'),
                agent_confidence=recommendation.get('confidence', 0.0),
                reasoning=recommendation.get('reasoning', '')
            )
            self.portfolio.trades.append(trade)

            # Remove position
            del self.portfolio.positions[symbol]

            logger.info(f"Executed SELL: {position.quantity:.2f} {symbol} @ ${price:.2f} (P&L: ${realized_pnl:.2f})")

        except Exception as e:
            logger.error(f"Error executing SELL for {symbol}: {e}")

    async def _update_portfolio(self, current_prices: Optional[Dict[str, float]] = None):
        """Update portfolio with latest prices"""
        try:
            if current_prices is None:
                current_prices = {}

                # Get current prices for all positions
                for symbol in self.portfolio.positions.keys():
                    if symbol not in current_prices:
                        price_data = await self.cache_manager.get_stock_price(symbol)
                        if price_data and price_data.get('price'):
                            current_prices[symbol] = price_data['price']

            # Update positions
            for symbol, position in self.portfolio.positions.items():
                current_price = current_prices.get(symbol, position.current_price)
                position.current_price = current_price

                # Calculate unrealized P&L
                cost_basis = position.quantity * position.entry_price
                current_value = position.quantity * current_price
                position.unrealized_pnl = current_value - cost_basis

            # Update total portfolio value
            self.portfolio.total_value = self.portfolio.calculate_total_value(current_prices)

            # Calculate performance metrics
            self._calculate_performance_metrics()

        except Exception as e:
            logger.error(f"Error updating portfolio: {e}")

    def _calculate_performance_metrics(self):
        """Calculate portfolio performance metrics"""
        try:
            # Win rate
            if self.portfolio.trades:
                winning_trades = sum(1 for trade in self.portfolio.trades
                                    if trade.side == 'SELL' and trade.price > 0)  # Simplified
                total_closed_trades = len([t for t in self.portfolio.trades if t.side == 'SELL'])
                if total_closed_trades > 0:
                    self.portfolio.win_rate = winning_trades / total_closed_trades

            # Sharpe ratio (simplified calculation)
            if len(self.portfolio.trades) > 1:
                returns = []
                for i in range(1, len(self.portfolio.trades)):
                    if self.portfolio.trades[i-1].price > 0:
                        ret = (self.portfolio.trades[i].price - self.portfolio.trades[i-1].price) / self.portfolio.trades[i-1].price
                        returns.append(ret)

                if returns:
                    avg_return = sum(returns) / len(returns)
                    std_return = (sum((r - avg_return)**2 for r in returns) / len(returns))**0.5
                    if std_return > 0:
                        self.portfolio.sharpe_ratio = avg_return / std_return

        except Exception as e:
            logger.error(f"Error calculating performance metrics: {e}")

    async def check_stop_loss_take_profit(self):
        """Check for stop loss and take profit conditions"""
        try:
            for symbol, position in list(self.portfolio.positions.items()):
                if position.status != 'open':
                    continue

                current_price = position.current_price
                entry_price = position.entry_price

                # Calculate percentage change
                pct_change = (current_price - entry_price) / entry_price

                # Check stop loss
                if pct_change <= -self.stop_loss_pct:
                    logger.info(f"Stop loss triggered for {symbol}: {pct_change:.2%}")
                    await self._execute_sell(symbol, current_price, {
                        'recommendation': 'SELL',
                        'confidence': 0.9,
                        'reasoning': f'Stop loss triggered at {pct_change:.2%}'
                    })

                # Check take profit
                elif pct_change >= self.take_profit_pct:
                    logger.info(f"Take profit triggered for {symbol}: {pct_change:.2%}")
                    await self._execute_sell(symbol, current_price, {
                        'recommendation': 'SELL',
                        'confidence': 0.9,
                        'reasoning': f'Take profit triggered at {pct_change:.2%}'
                    })

        except Exception as e:
            logger.error(f"Error checking stop loss/take profit: {e}")

    async def get_portfolio_summary(self) -> Dict[str, Any]:
        """Get portfolio summary"""
        try:
            # Update portfolio first
            await self._update_portfolio()

            # Calculate returns
            initial_value = 100000.0
            current_value = self.portfolio.total_value
            total_return = (current_value - initial_value) / initial_value

            summary = {
                'cash': self.portfolio.cash,
                'total_value': self.portfolio.total_value,
                'total_pnl': self.portfolio.total_pnl,
                'total_return_pct': total_return * 100,
                'open_positions': len(self.portfolio.positions),
                'total_trades': len(self.portfolio.trades),
                'win_rate': self.portfolio.win_rate * 100,
                'sharpe_ratio': self.portfolio.sharpe_ratio,
                'positions': []
            }

            # Add position details
            for symbol, position in self.portfolio.positions.items():
                position_info = {
                    'symbol': symbol,
                    'quantity': position.quantity,
                    'entry_price': position.entry_price,
                    'current_price': position.current_price,
                    'unrealized_pnl': position.unrealized_pnl,
                    'pnl_pct': (position.unrealized_pnl / (position.quantity * position.entry_price)) * 100
                }
                summary['positions'].append(position_info)

            return summary

        except Exception as e:
            logger.error(f"Error getting portfolio summary: {e}")
            return {}

    async def get_trading_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get trading history"""
        try:
            history = []
            for trade in self.portfolio.trades[-limit:]:
                trade_info = {
                    'symbol': trade.symbol,
                    'side': trade.side,
                    'quantity': trade.quantity,
                    'price': trade.price,
                    'timestamp': trade.timestamp.isoformat(),
                    'agent_recommendation': trade.agent_recommendation,
                    'agent_confidence': trade.agent_confidence,
                    'reasoning': trade.reasoning
                }
                history.append(trade_info)

            return history

        except Exception as e:
            logger.error(f"Error getting trading history: {e}")
            return []

    async def reset_portfolio(self):
        """Reset portfolio to initial state"""
        self.portfolio = Portfolio(cash=100000.0)
        logger.info("Portfolio reset to initial state")

# Global instance
_paper_trading_engine = None

async def get_paper_trading_engine() -> PaperTradingEngine:
    """Get global paper trading engine instance"""
    global _paper_trading_engine
    if _paper_trading_engine is None:
        _paper_trading_engine = PaperTradingEngine()
        await _paper_trading_engine.initialize()
    return _paper_trading_engine

if __name__ == "__main__":
    # Test paper trading engine
    async def test():
        logging.basicConfig(level=logging.INFO)

        engine = PaperTradingEngine()
        await engine.initialize()

        # Test portfolio summary
        summary = await engine.get_portfolio_summary()
        print(f"Portfolio Summary: {summary}")

        # Test trading history
        history = await engine.get_trading_history()
        print(f"Trading History: {len(history)} trades")

    asyncio.run(test())
