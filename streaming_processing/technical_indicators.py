"""
Real-time technical indicators calculation (simplified)
"""
import logging
from typing import Dict, List, Any, Optional
from collections import deque
from config import RSI_OVERBOUGHT, RSI_OVERSOLD

# Disable all complex libraries due to environment issues
TALIB_AVAILABLE = False
PANDAS_TA_AVAILABLE = False

logger = logging.getLogger(__name__)

class TechnicalIndicators:
    """Calculate real-time technical indicators"""

    def __init__(self, window_size: int = 100):
        self.window_size = window_size
        self.price_history: Dict[str, deque] = {}
        self.indicators_cache: Dict[str, Dict[str, Any]] = {}

    def _get_price_history(self, symbol: str) -> List[float]:
        """Get price history for a symbol"""
        if symbol not in self.price_history:
            self.price_history[symbol] = deque(maxlen=self.window_size)

        return list(self.price_history[symbol])

    def add_price(self, symbol: str, price: float):
        """Add new price to history"""
        if symbol not in self.price_history:
            self.price_history[symbol] = deque(maxlen=self.window_size)

        self.price_history[symbol].append(price)

    def calculate_rsi(self, prices: List[float], period: int = 14) -> Optional[float]:
        """Calculate RSI (Relative Strength Index) - simplified"""
        if len(prices) < period + 1:
            return None

        try:
            return self._calculate_rsi_manual(prices, period)
        except Exception as e:
            logger.error(f"Error calculating RSI: {e}")
            return None

    def _calculate_rsi_manual(self, prices: List[float], period: int = 14) -> Optional[float]:
        """Manual RSI calculation without numpy"""
        if len(prices) < period + 1:
            return None

        try:
            # Calculate price changes
            deltas = []
            for i in range(1, len(prices)):
                deltas.append(prices[i] - prices[i-1])

            # Get gains and losses
            gains = []
            losses = []
            for delta in deltas:
                if delta > 0:
                    gains.append(delta)
                    losses.append(0)
                else:
                    gains.append(0)
                    losses.append(-delta)

            # Calculate average gains and losses (use last 'period' values)
            recent_gains = gains[-period:] if len(gains) >= period else gains
            recent_losses = losses[-period:] if len(losses) >= period else losses

            if not recent_gains or not recent_losses:
                return None

            avg_gain = sum(recent_gains) / len(recent_gains)
            avg_loss = sum(recent_losses) / len(recent_losses)

            if avg_loss == 0:
                return 100.0

            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))

            return float(rsi)

        except Exception as e:
            logger.error(f"Error in manual RSI calculation: {e}")
            return None

    def calculate_macd(self, prices: List[float],
                       fast_period: int = 12,
                       slow_period: int = 26,
                       signal_period: int = 9) -> Dict[str, Optional[float]]:
        """Calculate MACD (Moving Average Convergence Divergence) - simplified"""
        if len(prices) < slow_period + signal_period:
            return {'macd': None, 'signal': None, 'histogram': None}

        try:
            return self._calculate_macd_manual(prices, fast_period, slow_period, signal_period)
        except Exception as e:
            logger.error(f"Error calculating MACD: {e}")
            return {'macd': None, 'signal': None, 'histogram': None}

    def _calculate_macd_manual(self, prices: List[float],
                              fast_period: int = 12,
                              slow_period: int = 26,
                              signal_period: int = 9) -> Dict[str, Optional[float]]:
        """Manual MACD calculation without numpy"""
        if len(prices) < slow_period + signal_period:
            return {'macd': None, 'signal': None, 'histogram': None}

        try:
            # Calculate EMAs
            fast_ema = self._calculate_ema(prices, fast_period)
            slow_ema = self._calculate_ema(prices, slow_period)

            if fast_ema is None or slow_ema is None:
                return {'macd': None, 'signal': None, 'histogram': None}

            # MACD line
            macd_line = []
            for i in range(len(fast_ema)):
                if i < len(slow_ema):
                    macd_line.append(fast_ema[i] - slow_ema[i])

            if len(macd_line) < signal_period:
                return {'macd': None, 'signal': None, 'histogram': None}

            # Signal line (EMA of MACD)
            signal_line = self._calculate_ema(macd_line, signal_period)

            if signal_line is None or len(signal_line) == 0:
                return {'macd': None, 'signal': None, 'histogram': None}

            # Histogram
            histogram = []
            start_idx = len(macd_line) - len(signal_line)
            for i in range(len(signal_line)):
                histogram.append(macd_line[start_idx + i] - signal_line[i])

            return {
                'macd': float(macd_line[-1]),
                'signal': float(signal_line[-1]),
                'histogram': float(histogram[-1])
            }

        except Exception as e:
            logger.error(f"Error in manual MACD calculation: {e}")
            return {'macd': None, 'signal': None, 'histogram': None}

    def _calculate_ema(self, data: List[float], period: int) -> Optional[List[float]]:
        """Calculate Exponential Moving Average"""
        if len(data) < period:
            return None

        try:
            multiplier = 2 / (period + 1)
            ema = [0.0] * len(data)

            # Calculate initial SMA
            ema[period-1] = sum(data[:period]) / period

            # Calculate EMA for remaining values
            for i in range(period, len(data)):
                ema[i] = (data[i] * multiplier) + (ema[i-1] * (1 - multiplier))

            return ema

        except Exception as e:
            logger.error(f"Error calculating EMA: {e}")
            return None

    def calculate_bollinger_bands(self, prices: List[float],
                                 period: int = 20,
                                 std_dev: float = 2.0) -> Dict[str, Optional[float]]:
        """Calculate Bollinger Bands - simplified"""
        if len(prices) < period:
            return {'upper': None, 'middle': None, 'lower': None}

        try:
            # Manual calculation without numpy
            recent_prices = prices[-period:]

            # Calculate SMA
            sma = sum(recent_prices) / len(recent_prices)

            # Calculate standard deviation
            variance = sum((price - sma) ** 2 for price in recent_prices) / len(recent_prices)
            std = variance ** 0.5

            return {
                'upper': float(sma + (std_dev * std)),
                'middle': float(sma),
                'lower': float(sma - (std_dev * std))
            }

        except Exception as e:
            logger.error(f"Error calculating Bollinger Bands: {e}")
            return {'upper': None, 'middle': None, 'lower': None}

    def get_indicators(self, symbol: str, current_price: float = None) -> Dict[str, Any]:
        """Get all technical indicators for a symbol"""
        prices = self._get_price_history(symbol)

        if not prices:
            return {
                'symbol': symbol,
                'timestamp': None,
                'indicators': {},
                'signals': {}
            }

        # Add current price if provided
        if current_price is not None and (not prices or prices[-1] != current_price):
            prices = prices + [current_price]

        # Calculate indicators
        rsi = self.calculate_rsi(prices)
        macd_data = self.calculate_macd(prices)
        bb_data = self.calculate_bollinger_bands(prices)

        indicators = {
            'rsi': rsi,
            'macd': macd_data['macd'],
            'macd_signal': macd_data['signal'],
            'macd_histogram': macd_data['histogram'],
            'bollinger_upper': bb_data['upper'],
            'bollinger_middle': bb_data['middle'],
            'bollinger_lower': bb_data['lower']
        }

        # Generate signals
        signals = self._generate_signals(indicators, current_price or prices[-1])

        result = {
            'symbol': symbol,
            'timestamp': None,  # Will be set by caller
            'indicators': indicators,
            'signals': signals,
            'data_points': len(prices)
        }

        return result

    def _generate_signals(self, indicators: Dict[str, Any], current_price: float) -> Dict[str, Any]:
        """Generate trading signals based on indicators"""
        signals = {}

        # RSI signals
        rsi = indicators.get('rsi')
        if rsi is not None:
            if rsi >= RSI_OVERBOUGHT:
                signals['rsi'] = 'overbought'
            elif rsi <= RSI_OVERSOLD:
                signals['rsi'] = 'oversold'
            else:
                signals['rsi'] = 'neutral'

        # MACD signals
        macd = indicators.get('macd')
        signal = indicators.get('macd_signal')
        if macd is not None and signal is not None:
            if macd > signal:
                signals['macd'] = 'bullish'
            elif macd < signal:
                signals['macd'] = 'bearish'
            else:
                signals['macd'] = 'neutral'

        # Bollinger Band signals
        upper = indicators.get('bollinger_upper')
        lower = indicators.get('bollinger_lower')
        if upper is not None and lower is not None and current_price is not None:
            if current_price >= upper:
                signals['bollinger'] = 'overbought'
            elif current_price <= lower:
                signals['bollinger'] = 'oversold'
            else:
                signals['bollinger'] = 'neutral'

        return signals

    def get_available_libraries(self) -> Dict[str, bool]:
        """Check which technical analysis libraries are available"""
        return {
            'talib': TALIB_AVAILABLE,
            'pandas_ta': PANDAS_TA_AVAILABLE,
            'manual': True
        }

# Global instance
_technical_indicators = None

def get_technical_indicators() -> TechnicalIndicators:
    """Get global technical indicators instance"""
    global _technical_indicators
    if _technical_indicators is None:
        _technical_indicators = TechnicalIndicators()
    return _technical_indicators

if __name__ == "__main__":
    # Test technical indicators
    import random

    # Create sample price data
    base_price = 150.0
    prices = []
    for i in range(100):
        change = random.uniform(-2, 2)
        base_price += change
        prices.append(base_price)

    indicators = TechnicalIndicators()
    indicators.price_history['TEST'] = deque(prices, maxlen=100)

    result = indicators.get_indicators('TEST')
    print("Technical Indicators Test:")
    print(f"Available libraries: {indicators.get_available_libraries()}")
    print(f"RSI: {result['indicators']['rsi']}")
    print(f"MACD: {result['indicators']['macd']}")
    print(f"Bollinger Upper: {result['indicators']['bollinger_upper']}")
    print(f"Signals: {result['signals']}")
