"""
Technical Agent - Analyzes technical indicators and generates trading signals
"""
import logging
import asyncio
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

from streaming_processing.technical_indicators import get_technical_indicators
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager
from config import RSI_OVERBOUGHT, RSI_OVERSOLD

logger = logging.getLogger(__name__)

@dataclass
class TechnicalSignal:
    """Technical analysis signal"""
    symbol: str
    indicators: Dict[str, Any]
    signals: Dict[str, str]
    recommendation: str
    reasoning: str
    confidence: float
    evidence: List[str]
    timestamp: float

class TechnicalAgent:
    """Agent that analyzes technical indicators and generates trading signals"""

    def __init__(self,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None):
        self.cache_manager = cache_manager or CacheManager()
        self.db_manager = db_manager or DatabaseManager()
        self.technical_indicators = get_technical_indicators()
        self.last_analysis: Dict[str, float] = {}

    async def initialize(self):
        """Initialize the technical agent"""
        logger.info("Initializing Technical Agent...")

        await self.cache_manager.connect()
        logger.info("Technical Agent initialized")

    async def analyze_symbol(self, symbol: str) -> Optional[TechnicalSignal]:
        """Analyze technical indicators for a symbol"""
        try:
            # Check if we've analyzed recently (avoid spam)
            now = datetime.now().timestamp()
            if symbol in self.last_analysis:
                time_since_last = now - self.last_analysis[symbol]
                if time_since_last < 30:  # Minimum 30 seconds between analyses
                    return None

            self.last_analysis[symbol] = now

            # Get current price for indicators calculation
            price_data = await self.cache_manager.get_stock_price(symbol)
            current_price = price_data.get('price') if price_data else None

            if not current_price:
                logger.warning(f"No price data available for {symbol}")
                return None

            # Calculate technical indicators
            indicators_result = self.technical_indicators.get_indicators(symbol, current_price)

            # Generate signal
            signal = await self._generate_signal(symbol, indicators_result)
            return signal

        except Exception as e:
            logger.error(f"Error analyzing {symbol} in technical agent: {e}")
            return None

    async def _generate_signal(self, symbol: str, indicators_result: Dict[str, Any]) -> Optional[TechnicalSignal]:
        """Generate trading signal based on technical indicators"""
        try:
            indicators = indicators_result['indicators']
            signals = indicators_result['signals']

            # Analyze different indicators
            analysis_results = self._analyze_indicators(indicators, signals)

            # Determine overall recommendation
            recommendation, confidence, reasoning = self._determine_recommendation(analysis_results)

            # Gather evidence
            evidence = self._gather_evidence(indicators, signals, analysis_results)

            signal = TechnicalSignal(
                symbol=symbol,
                indicators=indicators,
                signals=signals,
                recommendation=recommendation,
                reasoning=reasoning,
                confidence=confidence,
                evidence=evidence,
                timestamp=datetime.now().timestamp()
            )

            # Store signal
            await self._store_signal(signal)

            return signal

        except Exception as e:
            logger.error(f"Error generating technical signal for {symbol}: {e}")
            return None

    def _analyze_indicators(self, indicators: Dict[str, Any], signals: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze individual indicators and their signals"""
        analysis = {}

        # RSI Analysis
        rsi = indicators.get('rsi')
        if rsi is not None:
            if rsi >= RSI_OVERBOUGHT:
                analysis['rsi'] = {'signal': 'SELL', 'strength': 'strong', 'reason': f'RSI overbought at {rsi:.1f}'}
            elif rsi <= RSI_OVERSOLD:
                analysis['rsi'] = {'signal': 'BUY', 'strength': 'strong', 'reason': f'RSI oversold at {rsi:.1f}'}
            else:
                analysis['rsi'] = {'signal': 'HOLD', 'strength': 'neutral', 'reason': f'RSI neutral at {rsi:.1f}'}

        # MACD Analysis
        macd = indicators.get('macd')
        macd_signal = indicators.get('macd_signal')
        if macd is not None and macd_signal is not None:
            if macd > macd_signal:
                analysis['macd'] = {'signal': 'BUY', 'strength': 'medium', 'reason': 'MACD above signal line'}
            elif macd < macd_signal:
                analysis['macd'] = {'signal': 'SELL', 'strength': 'medium', 'reason': 'MACD below signal line'}
            else:
                analysis['macd'] = {'signal': 'HOLD', 'strength': 'neutral', 'reason': 'MACD at signal line'}

        # Bollinger Bands Analysis
        bb_upper = indicators.get('bollinger_upper')
        bb_lower = indicators.get('bollinger_lower')
        if bb_upper is not None and bb_lower is not None:
            # This would need current price comparison, handled in signals
            bb_signal = signals.get('bollinger', 'neutral')
            if bb_signal == 'overbought':
                analysis['bollinger'] = {'signal': 'SELL', 'strength': 'weak', 'reason': 'Price at upper Bollinger Band'}
            elif bb_signal == 'oversold':
                analysis['bollinger'] = {'signal': 'BUY', 'strength': 'weak', 'reason': 'Price at lower Bollinger Band'}
            else:
                analysis['bollinger'] = {'signal': 'HOLD', 'strength': 'neutral', 'reason': 'Price within Bollinger Bands'}

        return analysis

    def _determine_recommendation(self, analysis_results: Dict[str, Any]) -> tuple[str, float, str]:
        """Determine overall recommendation from indicator analysis"""
        buy_signals = 0
        sell_signals = 0
        hold_signals = 0

        strong_signals = 0
        total_signals = 0

        reasoning_parts = []

        for indicator, result in analysis_results.items():
            signal = result['signal']
            strength = result['strength']
            reason = result['reason']

            if signal == 'BUY':
                buy_signals += 1
            elif signal == 'SELL':
                sell_signals += 1
            else:
                hold_signals += 1

            if strength == 'strong':
                strong_signals += 1

            total_signals += 1
            reasoning_parts.append(f"{indicator.upper()}: {reason}")

        # Determine recommendation
        if buy_signals > sell_signals and buy_signals > hold_signals:
            recommendation = 'BUY'
            confidence = min(0.8, 0.5 + (buy_signals / total_signals) * 0.3)
        elif sell_signals > buy_signals and sell_signals > hold_signals:
            recommendation = 'SELL'
            confidence = min(0.8, 0.5 + (sell_signals / total_signals) * 0.3)
        else:
            recommendation = 'HOLD'
            confidence = 0.5

        # Boost confidence for strong signals
        if strong_signals > 0:
            confidence = min(0.9, confidence + 0.1 * (strong_signals / total_signals))

        reasoning = f"Technical analysis shows {buy_signals} buy, {sell_signals} sell, {hold_signals} hold signals. " + " | ".join(reasoning_parts[:3])

        return recommendation, confidence, reasoning

    def _gather_evidence(self, indicators: Dict[str, Any], signals: Dict[str, Any],
                        analysis_results: Dict[str, Any]) -> List[str]:
        """Gather evidence for the technical analysis"""
        evidence = []

        # Add indicator values
        if indicators.get('rsi') is not None:
            evidence.append(f"RSI: {indicators['rsi']:.1f}")

        if indicators.get('macd') is not None:
            evidence.append(f"MACD: {indicators['macd']:.4f} (Signal: {indicators.get('macd_signal', 'N/A'):.4f})")

        if indicators.get('bollinger_upper') is not None:
            evidence.append(f"Bollinger Bands: Upper={indicators['bollinger_upper']:.2f}, "
                          f"Middle={indicators['bollinger_middle']:.2f}, "
                          f"Lower={indicators['bollinger_lower']:.2f}")

        # Add analysis results
        for indicator, result in analysis_results.items():
            evidence.append(f"{indicator.upper()} Analysis: {result['reason']}")

        return evidence

    async def _store_signal(self, signal: TechnicalSignal):
        """Store signal in cache and database"""
        try:
            signal_data = {
                'timestamp': signal.timestamp,
                'symbol': signal.symbol,
                'agent_type': 'technical',
                'recommendation': signal.recommendation,
                'confidence': signal.confidence,
                'reasoning': signal.reasoning,
                'evidence': signal.evidence,
                'indicators': signal.indicators,
                'signals': signal.signals
            }

            # Store in cache
            await self.cache_manager.save_agent_signal(
                signal.symbol,
                'technical',
                signal_data
            )

            # Store in database
            if self.db_manager:
                self.db_manager.save_agent_recommendation(signal_data)

        except Exception as e:
            logger.error(f"Error storing technical signal: {e}")

    async def get_technical_summary(self, symbol: str) -> Dict[str, Any]:
        """Get technical analysis summary for a symbol"""
        try:
            # Get latest indicators from cache
            indicators = await self.cache_manager.get_technical_indicators(symbol)

            if not indicators:
                return {'symbol': symbol, 'status': 'no_data'}

            # Get recent signals
            signals_history = await self.cache_manager.get_agent_signals_history(symbol, limit=5)

            return {
                'symbol': symbol,
                'latest_indicators': indicators,
                'recent_signals': signals_history,
                'status': 'active'
            }

        except Exception as e:
            logger.error(f"Error getting technical summary for {symbol}: {e}")
            return {'symbol': symbol, 'status': 'error', 'error': str(e)}

# Global instance
_technical_agent = None

async def get_technical_agent() -> TechnicalAgent:
    """Get global technical agent instance"""
    global _technical_agent
    if _technical_agent is None:
        _technical_agent = TechnicalAgent()
        await _technical_agent.initialize()
    return _technical_agent

if __name__ == "__main__":
    # Test technical agent
    async def test():
        logging.basicConfig(level=logging.INFO)

        agent = TechnicalAgent()
        await agent.initialize()

        # Test with AAPL (would need real price data in cache)
        print("Testing technical agent (needs real price data)...")

        # For testing, we would need to add some price data first
        # This is mainly for integration testing

        summary = await agent.get_technical_summary('AAPL')
        print(f"Technical summary: {summary}")

    asyncio.run(test())
