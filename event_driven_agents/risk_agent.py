"""
Risk Agent - Assesses risk factors and provides risk management signals
"""
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

@dataclass
class RiskSignal:
    """Risk assessment signal"""
    symbol: str
    risk_level: str  # low, medium, high, extreme
    risk_score: float  # 0.0 to 1.0
    recommendation: str  # HOLD, REDUCE, SELL, EXIT
    reasoning: str
    risk_factors: List[str]
    mitigation_suggestions: List[str]
    timestamp: float

class RiskAgent:
    """Agent that assesses risk factors and provides risk management signals"""

    def __init__(self,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None):
        self.cache_manager = cache_manager or CacheManager()
        self.db_manager = db_manager or DatabaseManager()

        # Risk thresholds
        self.high_risk_threshold = 0.7
        self.extreme_risk_threshold = 0.85

    async def initialize(self):
        """Initialize the risk agent"""
        logger.info("Initializing Risk Agent...")

        await self.cache_manager.connect()
        logger.info("Risk Agent initialized")

    async def assess_risk(self, symbol: str, context: Optional[Dict[str, Any]] = None) -> Optional[RiskSignal]:
        """Assess risk for a symbol"""
        try:
            # Gather risk factors
            risk_factors = await self._gather_risk_factors(symbol, context)

            # Calculate risk score
            risk_score = self._calculate_risk_score(risk_factors)

            # Determine risk level and recommendation
            risk_level, recommendation, reasoning = self._determine_risk_assessment(risk_score, risk_factors)

            # Generate mitigation suggestions
            mitigation_suggestions = self._generate_mitigation_suggestions(risk_factors)

            signal = RiskSignal(
                symbol=symbol,
                risk_level=risk_level,
                risk_score=risk_score,
                recommendation=recommendation,
                reasoning=reasoning,
                risk_factors=list(risk_factors.keys()),
                mitigation_suggestions=mitigation_suggestions,
                timestamp=datetime.now().timestamp()
            )

            # Store signal
            await self._store_signal(signal)

            return signal

        except Exception as e:
            logger.error(f"Error assessing risk for {symbol}: {e}")
            return None

    async def _gather_risk_factors(self, symbol: str, context: Optional[Dict[str, Any]] = None) -> Dict[str, float]:
        """Gather various risk factors for assessment"""
        risk_factors = {}

        try:
            # Volatility risk (based on recent price movements)
            volatility_risk = await self._assess_volatility_risk(symbol)
            risk_factors['volatility'] = volatility_risk

            # Sentiment risk (based on recent news sentiment)
            sentiment_risk = await self._assess_sentiment_risk(symbol)
            risk_factors['sentiment'] = sentiment_risk

            # Technical risk (based on technical indicators)
            technical_risk = await self._assess_technical_risk(symbol)
            risk_factors['technical'] = technical_risk

            # Market risk (general market conditions)
            market_risk = await self._assess_market_risk(symbol)
            risk_factors['market'] = market_risk

            # Liquidity risk (trading volume)
            liquidity_risk = await self._assess_liquidity_risk(symbol)
            risk_factors['liquidity'] = liquidity_risk

        except Exception as e:
            logger.error(f"Error gathering risk factors for {symbol}: {e}")

        return risk_factors

    async def _assess_volatility_risk(self, symbol: str) -> float:
        """Assess volatility-based risk"""
        try:
            # Get recent price history
            prices = await self.cache_manager.get_price_history(symbol, limit=50)

            if len(prices) < 10:
                return 0.3  # Default moderate risk

            # Calculate price changes
            price_changes = []
            for i in range(1, len(prices)):
                if prices[i]['price'] and prices[i-1]['price']:
                    change = abs((prices[i]['price'] - prices[i-1]['price']) / prices[i-1]['price'])
                    price_changes.append(change)

            if not price_changes:
                return 0.3

            # Calculate average volatility
            avg_volatility = sum(price_changes) / len(price_changes)

            # Convert to risk score (higher volatility = higher risk)
            risk_score = min(1.0, avg_volatility * 10)  # Scale factor

            return risk_score

        except Exception as e:
            logger.error(f"Error assessing volatility risk: {e}")
            return 0.5

    async def _assess_sentiment_risk(self, symbol: str) -> float:
        """Assess sentiment-based risk"""
        try:
            # Get recent news
            news_items = await self.cache_manager.get_recent_news(symbol, limit=10)

            if not news_items:
                return 0.2  # Low risk if no recent news

            negative_count = 0
            total_count = 0

            for news in news_items:
                sentiment_data = news.get('sentiment_data', {})
                sentiment = sentiment_data.get('sentiment', 'neutral')

                if sentiment == 'negative':
                    negative_count += 1
                total_count += 1

            if total_count == 0:
                return 0.2

            # Risk increases with negative sentiment ratio
            negative_ratio = negative_count / total_count
            risk_score = min(1.0, negative_ratio * 2)  # Scale factor

            return risk_score

        except Exception as e:
            logger.error(f"Error assessing sentiment risk: {e}")
            return 0.3

    async def _assess_technical_risk(self, symbol: str) -> float:
        """Assess technical indicator-based risk"""
        try:
            # Get technical indicators
            indicators = await self.cache_manager.get_technical_indicators(symbol)

            if not indicators:
                return 0.4  # Moderate risk if no technical data

            risk_score = 0.0
            factors = 0

            # RSI risk (overbought/oversold conditions)
            rsi = indicators.get('indicators', {}).get('rsi')
            if rsi:
                if rsi > 70 or rsi < 30:  # Extreme RSI levels
                    risk_score += 0.3
                factors += 1

            # Bollinger Band risk (price near bands)
            bb_upper = indicators.get('indicators', {}).get('bollinger_upper')
            bb_lower = indicators.get('indicators', {}).get('bollinger_lower')

            # This would need current price comparison
            # For now, assume moderate risk
            risk_score += 0.2
            factors += 1

            return risk_score / factors if factors > 0 else 0.4

        except Exception as e:
            logger.error(f"Error assessing technical risk: {e}")
            return 0.4

    async def _assess_market_risk(self, symbol: str) -> float:
        """Assess general market risk"""
        # This would consider market-wide factors
        # For now, return moderate risk
        return 0.3

    async def _assess_liquidity_risk(self, symbol: str) -> float:
        """Assess liquidity-based risk"""
        try:
            # Get recent price data
            prices = await self.cache_manager.get_price_history(symbol, limit=10)

            if not prices:
                return 0.6  # High risk if no trading data

            # Check average volume
            volumes = [p.get('volume', 0) for p in prices if p.get('volume')]
            avg_volume = sum(volumes) / len(volumes) if volumes else 0

            # Low volume = high liquidity risk
            if avg_volume < 100000:  # Low volume threshold
                return 0.8
            elif avg_volume < 500000:
                return 0.5
            else:
                return 0.2

        except Exception as e:
            logger.error(f"Error assessing liquidity risk: {e}")
            return 0.5

    def _calculate_risk_score(self, risk_factors: Dict[str, float]) -> float:
        """Calculate overall risk score from individual factors"""
        if not risk_factors:
            return 0.5

        # Weighted average of risk factors
        weights = {
            'volatility': 0.25,
            'sentiment': 0.25,
            'technical': 0.2,
            'market': 0.15,
            'liquidity': 0.15
        }

        total_weight = 0
        weighted_score = 0

        for factor, score in risk_factors.items():
            weight = weights.get(factor, 0.2)
            weighted_score += score * weight
            total_weight += weight

        return weighted_score / total_weight if total_weight > 0 else 0.5

    def _determine_risk_assessment(self, risk_score: float, risk_factors: Dict[str, float]) -> tuple[str, str, str]:
        """Determine risk level and recommendation"""
        if risk_score >= self.extreme_risk_threshold:
            risk_level = 'extreme'
            recommendation = 'EXIT'
            reasoning = f"Extreme risk detected (score: {risk_score:.2f}). Immediate position reduction recommended."
        elif risk_score >= self.high_risk_threshold:
            risk_level = 'high'
            recommendation = 'SELL'
            reasoning = f"High risk detected (score: {risk_score:.2f}). Consider reducing position size."
        elif risk_score >= 0.4:
            risk_level = 'medium'
            recommendation = 'REDUCE'
            reasoning = f"Moderate risk detected (score: {risk_score:.2f}). Monitor closely."
        else:
            risk_level = 'low'
            recommendation = 'HOLD'
            reasoning = f"Low risk detected (score: {risk_score:.2f}). Position acceptable."

        return risk_level, recommendation, reasoning

    def _generate_mitigation_suggestions(self, risk_factors: Dict[str, float]) -> List[str]:
        """Generate risk mitigation suggestions"""
        suggestions = []

        # Sort risk factors by score
        sorted_factors = sorted(risk_factors.items(), key=lambda x: x[1], reverse=True)

        for factor, score in sorted_factors[:3]:  # Top 3 risk factors
            if factor == 'volatility' and score > 0.5:
                suggestions.append("Implement stop-loss orders to limit downside risk")
                suggestions.append("Consider options strategies for volatility hedging")

            elif factor == 'sentiment' and score > 0.5:
                suggestions.append("Monitor news flow closely and set price alerts")
                suggestions.append("Diversify across uncorrelated assets")

            elif factor == 'liquidity' and score > 0.6:
                suggestions.append("Avoid large position sizes that could impact liquidity")
                suggestions.append("Consider more liquid alternatives in same sector")

            elif factor == 'technical' and score > 0.5:
                suggestions.append("Wait for technical confirmation before entering positions")
                suggestions.append("Use trailing stops based on technical levels")

        if not suggestions:
            suggestions.append("Maintain diversified portfolio")
            suggestions.append("Regular portfolio rebalancing")
            suggestions.append("Stay informed about market conditions")

        return suggestions

    async def _store_signal(self, signal: RiskSignal):
        """Store signal in cache and database"""
        try:
            signal_data = {
                'timestamp': signal.timestamp,
                'symbol': signal.symbol,
                'agent_type': 'risk',
                'recommendation': signal.recommendation,
                'confidence': signal.risk_score,  # Use risk score as confidence
                'reasoning': signal.reasoning,
                'evidence': signal.risk_factors + signal.mitigation_suggestions,
                'risk_level': signal.risk_level,
                'risk_score': signal.risk_score
            }

            # Store in cache
            await self.cache_manager.save_agent_signal(
                signal.symbol,
                'risk',
                signal_data
            )

            # Store in database
            if self.db_manager:
                self.db_manager.save_agent_recommendation(signal_data)

        except Exception as e:
            logger.error(f"Error storing risk signal: {e}")

    async def get_risk_summary(self, symbol: str) -> Dict[str, Any]:
        """Get risk assessment summary for a symbol"""
        try:
            # Get latest risk signal
            risk_signal = await self.cache_manager.get_agent_signal(symbol, 'risk')

            if not risk_signal:
                return {
                    'symbol': symbol,
                    'status': 'no_assessment',
                    'message': 'No risk assessment available'
                }

            return {
                'symbol': symbol,
                'risk_level': risk_signal.get('risk_level'),
                'risk_score': risk_signal.get('risk_score'),
                'recommendation': risk_signal.get('recommendation'),
                'last_assessment': risk_signal.get('timestamp'),
                'status': 'active'
            }

        except Exception as e:
            logger.error(f"Error getting risk summary for {symbol}: {e}")
            return {'symbol': symbol, 'status': 'error', 'error': str(e)}

# Global instance
_risk_agent = None

async def get_risk_agent() -> RiskAgent:
    """Get global risk agent instance"""
    global _risk_agent
    if _risk_agent is None:
        _risk_agent = RiskAgent()
        await _risk_agent.initialize()
    return _risk_agent

if __name__ == "__main__":
    # Test risk agent
    async def test():
        logging.basicConfig(level=logging.INFO)

        agent = RiskAgent()
        await agent.initialize()

        # Test risk assessment
        signal = await agent.assess_risk('AAPL')
        if signal:
            print(f"Risk Assessment for {signal.symbol}: {signal.risk_level} risk")
            print(f"Risk Score: {signal.risk_score}")
            print(f"Recommendation: {signal.recommendation}")
            print(f"Risk Factors: {signal.risk_factors}")
        else:
            print("No risk signal generated")

        # Test summary
        summary = await agent.get_risk_summary('AAPL')
        print(f"Risk summary: {summary}")

    asyncio.run(test())
