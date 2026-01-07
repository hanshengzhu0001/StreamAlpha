"""
Coordinator Agent - Orchestrates multi-agent debate and synthesizes final recommendations
"""
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
import json

from .sentiment_agent import get_sentiment_agent, SentimentSignal
from .technical_agent import get_technical_agent, TechnicalSignal
from .fundamental_agent import get_fundamental_agent, FundamentalSignal
from .risk_agent import get_risk_agent, RiskSignal
from realtime_storage.cache import CacheManager
from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

@dataclass
class CoordinatorSignal:
    """Final coordinated signal from all agents"""
    symbol: str
    recommendation: str  # BUY, HOLD, SELL
    confidence: float
    reasoning: str
    agent_contributions: Dict[str, Any]
    debate_summary: str
    risk_adjusted: bool
    timestamp: float

class CoordinatorAgent:
    """Agent that coordinates multi-agent debate and produces final recommendations"""

    def __init__(self,
                 cache_manager: Optional[CacheManager] = None,
                 db_manager: Optional[DatabaseManager] = None):
        self.cache_manager = cache_manager or CacheManager()
        self.db_manager = db_manager or DatabaseManager()

        # Agent references
        self.sentiment_agent = None
        self.technical_agent = None
        self.fundamental_agent = None
        self.risk_agent = None

        # Dynamic weighting system
        self.agent_weights: Dict[str, float] = {
            'sentiment': 1.0,
            'technical': 1.0,
            'fundamental': 1.0,
            'risk': 1.0
        }

        self.agent_accuracy_history: Dict[str, List[bool]] = {
            'sentiment': [],
            'technical': [],
            'fundamental': [],
            'risk': []
        }

    async def initialize(self):
        """Initialize the coordinator agent and all sub-agents"""
        logger.info("Initializing Coordinator Agent...")

        await self.cache_manager.connect()

        # Initialize all agents
        self.sentiment_agent = await get_sentiment_agent()
        self.technical_agent = await get_technical_agent()
        self.fundamental_agent = await get_fundamental_agent()
        self.risk_agent = await get_risk_agent()

        # Load historical accuracy data
        await self._load_accuracy_history()

        logger.info("Coordinator Agent initialized")

    async def _load_accuracy_history(self):
        """Load historical agent accuracy for dynamic weighting"""
        try:
            if not self.db_manager:
                return

            # Get recent performance data for each agent type
            for agent_type in self.agent_weights.keys():
                performance_data = self.db_manager.get_agent_performance_history(agent_type, limit=20)

                # Convert to accuracy list
                accuracy_list = [p['accuracy_score'] for p in performance_data]
                self.agent_accuracy_history[agent_type] = accuracy_list

                # Update weights based on recent accuracy
                if accuracy_list:
                    recent_accuracy = sum(accuracy_list[-10:]) / len(accuracy_list[-10:])  # Last 10 predictions
                    # Weight = exponential moving average of accuracy
                    self.agent_weights[agent_type] = 0.5 + (recent_accuracy * 0.5)  # Range: 0.5 to 1.0

        except Exception as e:
            logger.error(f"Error loading accuracy history: {e}")

    async def coordinate_analysis(self, symbol: str, trigger_event: Optional[Dict[str, Any]] = None) -> Optional[CoordinatorSignal]:
        """Coordinate analysis across all agents and produce final recommendation"""
        try:
            # Collect signals from all agents
            agent_signals = await self._collect_agent_signals(symbol, trigger_event)

            if not agent_signals:
                logger.warning(f"No agent signals collected for {symbol}")
                return None

            # Conduct agent debate
            debate_result = await self._conduct_agent_debate(agent_signals, trigger_event)

            # Synthesize final recommendation
            final_signal = await self._synthesize_final_recommendation(symbol, agent_signals, debate_result)

            # Store final signal
            await self._store_signal(final_signal)

            return final_signal

        except Exception as e:
            logger.error(f"Error in coordinated analysis for {symbol}: {e}")
            return None

    async def _collect_agent_signals(self, symbol: str, trigger_event: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Collect signals from all specialized agents"""
        signals = {}

        try:
            # Sentiment Agent
            if trigger_event and trigger_event.get('type') in ['negative_sentiment_spike', 'news']:
                sentiment_signal = await self.sentiment_agent.analyze_news(trigger_event)
                if sentiment_signal:
                    signals['sentiment'] = {
                        'signal': sentiment_signal,
                        'weight': self.agent_weights['sentiment']
                    }

            # Technical Agent (always run for price/trigger events)
            if trigger_event and 'price' in trigger_event.get('type', '').lower():
                technical_signal = await self.technical_agent.analyze_symbol(symbol)
                if technical_signal:
                    signals['technical'] = {
                        'signal': technical_signal,
                        'weight': self.agent_weights['technical']
                    }

            # Fundamental Agent (run periodically or on specific events)
            if trigger_event and 'fundamental' in trigger_event.get('type', '').lower():
                fundamental_signal = await self.fundamental_agent.analyze_fundamentals(symbol)
                if fundamental_signal:
                    signals['fundamental'] = {
                        'signal': fundamental_signal,
                        'weight': self.agent_weights['fundamental']
                    }

            # Risk Agent (always assess risk)
            risk_signal = await self.risk_agent.assess_risk(symbol)
            if risk_signal:
                signals['risk'] = {
                    'signal': risk_signal,
                    'weight': self.agent_weights['risk']
                }

            # If no trigger-specific signals, run basic analysis
            if not signals:
                # Run technical and risk analysis as baseline
                technical_signal = await self.technical_agent.analyze_symbol(symbol)
                risk_signal = await self.risk_agent.assess_risk(symbol)

                if technical_signal:
                    signals['technical'] = {
                        'signal': technical_signal,
                        'weight': self.agent_weights['technical']
                    }

                if risk_signal:
                    signals['risk'] = {
                        'signal': risk_signal,
                        'weight': self.agent_weights['risk']
                    }

        except Exception as e:
            logger.error(f"Error collecting agent signals for {symbol}: {e}")

        return signals

    async def _conduct_agent_debate(self, agent_signals: Dict[str, Any],
                                   trigger_event: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Conduct a simulated debate between agents (AutoGen style)"""
        try:
            debate_rounds = []
            consensus_building = {}

            # Round 1: Initial positions
            for agent_type, agent_data in agent_signals.items():
                signal = agent_data['signal']
                weight = agent_data['weight']

                position = {
                    'agent': agent_type,
                    'recommendation': getattr(signal, 'recommendation', 'HOLD'),
                    'confidence': getattr(signal, 'confidence', getattr(signal, 'risk_score', 0.5)),
                    'reasoning': getattr(signal, 'reasoning', ''),
                    'weight': weight
                }

                debate_rounds.append({
                    'round': 1,
                    'agent': agent_type,
                    'position': position
                })

                consensus_building[agent_type] = position

            # Round 2: Cross-examination and adjustment
            # Agents consider other agents' positions
            for agent_type, agent_data in agent_signals.items():
                current_position = consensus_building[agent_type]

                # Risk agent always has veto power on high-risk situations
                if agent_type != 'risk':
                    risk_position = consensus_building.get('risk')
                    if risk_position and risk_position['recommendation'] in ['SELL', 'EXIT']:
                        # Adjust position based on risk assessment
                        if current_position['recommendation'] == 'BUY':
                            current_position['recommendation'] = 'HOLD'
                            current_position['reasoning'] += f" Adjusted due to risk concerns: {risk_position['reasoning']}"

                debate_rounds.append({
                    'round': 2,
                    'agent': agent_type,
                    'position': current_position,
                    'adjustments': 'Risk-adjusted' if agent_type != 'risk' else None
                })

            # Round 3: Consensus finding
            recommendations = {}
            for agent_type, position in consensus_building.items():
                rec = position['recommendation']
                weight = position['weight']
                confidence = position['confidence']

                if rec not in recommendations:
                    recommendations[rec] = []
                recommendations[rec].append((weight, confidence))

            # Calculate weighted consensus
            consensus_scores = {}
            for rec, weights_confidences in recommendations.items():
                total_weight = sum(w for w, c in weights_confidences)
                avg_confidence = sum(c for w, c in weights_confidences) / len(weights_confidences)
                consensus_scores[rec] = total_weight * avg_confidence

            # Determine winning recommendation
            winning_rec = max(consensus_scores.items(), key=lambda x: x[1])

            debate_result = {
                'rounds': debate_rounds,
                'consensus_scores': consensus_scores,
                'winning_recommendation': winning_rec[0],
                'winning_score': winning_rec[1],
                'participating_agents': list(agent_signals.keys()),
                'risk_adjusted': 'risk' in agent_signals
            }

            return debate_result

        except Exception as e:
            logger.error(f"Error in agent debate: {e}")
            return {
                'error': str(e),
                'fallback_recommendation': 'HOLD',
                'fallback_confidence': 0.5
            }

    async def _synthesize_final_recommendation(self, symbol: str, agent_signals: Dict[str, Any],
                                             debate_result: Dict[str, Any]) -> CoordinatorSignal:
        """Synthesize final recommendation from debate results"""
        try:
            # Get winning recommendation from debate
            if 'error' in debate_result:
                recommendation = debate_result['fallback_recommendation']
                confidence = debate_result['fallback_confidence']
                reasoning = f"Fallback recommendation due to debate error: {debate_result['error']}"
            else:
                recommendation = debate_result['winning_recommendation']
                confidence = min(1.0, debate_result['winning_score'] / len(agent_signals))
                reasoning = f"Consensus from {len(agent_signals)} agents with {len(debate_result['rounds'])} debate rounds."

            # Create agent contributions summary
            agent_contributions = {}
            for agent_type, agent_data in agent_signals.items():
                signal = agent_data['signal']
                agent_contributions[agent_type] = {
                    'recommendation': getattr(signal, 'recommendation', 'HOLD'),
                    'confidence': getattr(signal, 'confidence', getattr(signal, 'risk_score', 0.5)),
                    'weight': agent_data['weight'],
                    'reasoning': getattr(signal, 'reasoning', '')[:200]  # Truncate for summary
                }

            # Create debate summary
            debate_summary = f"Debate concluded with {recommendation} recommendation. "
            if 'consensus_scores' in debate_result:
                scores = debate_result['consensus_scores']
                debate_summary += f"Consensus scores: {', '.join([f'{rec}: {score:.2f}' for rec, score in scores.items()])}"

            signal = CoordinatorSignal(
                symbol=symbol,
                recommendation=recommendation,
                confidence=confidence,
                reasoning=reasoning,
                agent_contributions=agent_contributions,
                debate_summary=debate_summary,
                risk_adjusted=debate_result.get('risk_adjusted', False),
                timestamp=datetime.now().timestamp()
            )

            return signal

        except Exception as e:
            logger.error(f"Error synthesizing final recommendation: {e}")
            # Return safe fallback
            return CoordinatorSignal(
                symbol=symbol,
                recommendation='HOLD',
                confidence=0.5,
                reasoning=f"Error in synthesis: {str(e)}",
                agent_contributions={},
                debate_summary="Synthesis failed",
                risk_adjusted=False,
                timestamp=datetime.now().timestamp()
            )

    async def _store_signal(self, signal: CoordinatorSignal):
        """Store final coordinated signal"""
        try:
            signal_data = {
                'timestamp': signal.timestamp,
                'symbol': signal.symbol,
                'agent_type': 'coordinator',
                'recommendation': signal.recommendation,
                'confidence': signal.confidence,
                'reasoning': signal.reasoning,
                'evidence': [
                    signal.debate_summary,
                    f"Risk adjusted: {signal.risk_adjusted}",
                    f"Agent contributions: {len(signal.agent_contributions)}"
                ],
                'agent_contributions': signal.agent_contributions,
                'debate_summary': signal.debate_summary
            }

            # Store in cache
            await self.cache_manager.save_agent_signal(
                signal.symbol,
                'coordinator',
                signal_data
            )

            # Store in database
            if self.db_manager:
                self.db_manager.save_agent_recommendation(signal_data)

        except Exception as e:
            logger.error(f"Error storing coordinator signal: {e}")

    async def update_agent_weights(self, symbol: str, actual_performance: Dict[str, Any]):
        """Update agent weights based on actual performance (for learning)"""
        try:
            # This would be called with actual market performance data
            # to update the dynamic weighting system

            # Placeholder for weight update logic
            logger.info(f"Weight update placeholder for {symbol}")

        except Exception as e:
            logger.error(f"Error updating agent weights: {e}")

    async def get_coordination_summary(self, symbol: str) -> Dict[str, Any]:
        """Get coordination summary for a symbol"""
        try:
            # Get latest coordinator signal
            coordinator_signal = await self.cache_manager.get_agent_signal(symbol, 'coordinator')

            if not coordinator_signal:
                return {
                    'symbol': symbol,
                    'status': 'no_coordination',
                    'message': 'No coordinated analysis available'
                }

            return {
                'symbol': symbol,
                'recommendation': coordinator_signal.get('recommendation'),
                'confidence': coordinator_signal.get('confidence'),
                'agent_contributions': coordinator_signal.get('agent_contributions', {}),
                'debate_summary': coordinator_signal.get('debate_summary'),
                'last_analysis': coordinator_signal.get('timestamp'),
                'status': 'active'
            }

        except Exception as e:
            logger.error(f"Error getting coordination summary for {symbol}: {e}")
            return {'symbol': symbol, 'status': 'error', 'error': str(e)}

    def get_agent_weights(self) -> Dict[str, float]:
        """Get current agent weights"""
        return self.agent_weights.copy()

# Global instance
_coordinator_agent = None

async def get_coordinator_agent() -> CoordinatorAgent:
    """Get global coordinator agent instance"""
    global _coordinator_agent
    if _coordinator_agent is None:
        _coordinator_agent = CoordinatorAgent()
        await _coordinator_agent.initialize()
    return _coordinator_agent

if __name__ == "__main__":
    # Test coordinator agent
    async def test():
        logging.basicConfig(level=logging.INFO)

        agent = CoordinatorAgent()
        await agent.initialize()

        # Test coordinated analysis
        signal = await agent.coordinate_analysis('AAPL')
        if signal:
            print(f"Coordinated Signal for {signal.symbol}: {signal.recommendation}")
            print(f"Confidence: {signal.confidence}")
            print(f"Risk Adjusted: {signal.risk_adjusted}")
            print(f"Agent Contributions: {len(signal.agent_contributions)}")
        else:
            print("No coordinated signal generated")

        # Test summary
        summary = await agent.get_coordination_summary('AAPL')
        print(f"Coordination summary: {summary}")

        print(f"Agent weights: {agent.get_agent_weights()}")

    asyncio.run(test())
