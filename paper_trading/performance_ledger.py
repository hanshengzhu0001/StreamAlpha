"""
Performance ledger for tracking agent accuracy and updating dynamic weights
"""
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
import statistics

from realtime_storage.database import DatabaseManager

logger = logging.getLogger(__name__)

@dataclass
class PerformanceRecord:
    """Record of agent performance on a recommendation"""
    agent_type: str
    symbol: str
    recommendation: str
    confidence: float
    timestamp: datetime
    actual_direction: str  # UP, DOWN, SIDEWAYS
    accuracy_score: float  # 1.0 for correct, 0.0 for wrong, 0.5 for partial
    price_at_recommendation: float
    price_after_period: float
    period_days: int = 1

class PerformanceLedger:
    """Tracks agent performance and updates dynamic weighting"""

    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        self.db_manager = db_manager or DatabaseManager()
        self.performance_history: Dict[str, List[PerformanceRecord]] = {}
        self.evaluation_period_days = 1  # Days to wait before evaluating performance

    async def record_recommendation(self, agent_type: str, symbol: str,
                                  recommendation: Dict[str, Any], price_at_rec: float):
        """Record an agent recommendation for later evaluation"""
        try:
            record = PerformanceRecord(
                agent_type=agent_type,
                symbol=symbol,
                recommendation=recommendation.get('recommendation', 'HOLD'),
                confidence=recommendation.get('confidence', 0.0),
                timestamp=datetime.now(),
                actual_direction='PENDING',  # Will be evaluated later
                accuracy_score=0.0,  # Will be calculated later
                price_at_recommendation=price_at_rec,
                price_after_period=0.0
            )

            if agent_type not in self.performance_history:
                self.performance_history[agent_type] = []

            self.performance_history[agent_type].append(record)

            # Store in database
            db_data = {
                'agent_type': agent_type,
                'symbol': symbol,
                'recommendation': record.recommendation,
                'confidence': record.confidence,
                'timestamp': record.timestamp.timestamp(),
                'price_at_recommendation': price_at_rec
            }

            # Note: This is a pending record, will be updated later
            logger.debug(f"Recorded {agent_type} recommendation for {symbol}: {record.recommendation}")

        except Exception as e:
            logger.error(f"Error recording recommendation: {e}")

    async def evaluate_performance(self, agent_type: str, symbol: str,
                                 price_after_period: float, period_days: int = 1):
        """Evaluate the performance of past recommendations"""
        try:
            if agent_type not in self.performance_history:
                return

            # Find pending records for this agent/symbol that are old enough
            cutoff_time = datetime.now() - timedelta(days=period_days)

            for record in self.performance_history[agent_type]:
                if (record.symbol == symbol and
                    record.actual_direction == 'PENDING' and
                    record.timestamp <= cutoff_time):

                    # Evaluate performance
                    record.price_after_period = price_after_period
                    record.period_days = period_days
                    record.actual_direction = self._determine_actual_direction(
                        record.price_at_recommendation, price_after_period
                    )
                    record.accuracy_score = self._calculate_accuracy_score(
                        record.recommendation, record.actual_direction
                    )

                    # Store evaluated performance in database
                    await self._store_performance_record(record)

                    logger.debug(f"Evaluated {agent_type} performance for {symbol}: "
                               f"{record.accuracy_score} accuracy")

        except Exception as e:
            logger.error(f"Error evaluating performance: {e}")

    def _determine_actual_direction(self, price_at_rec: float, price_after: float) -> str:
        """Determine the actual price direction"""
        pct_change = (price_after - price_at_rec) / price_at_rec

        if pct_change > 0.02:  # >2% up
            return 'UP'
        elif pct_change < -0.02:  # >2% down
            return 'DOWN'
        else:
            return 'SIDEWAYS'

    def _calculate_accuracy_score(self, recommendation: str, actual_direction: str) -> float:
        """Calculate accuracy score for a recommendation"""
        if recommendation == 'BUY':
            if actual_direction == 'UP':
                return 1.0  # Perfect
            elif actual_direction == 'SIDEWAYS':
                return 0.5  # Partial credit
            else:  # DOWN
                return 0.0  # Wrong

        elif recommendation == 'SELL':
            if actual_direction == 'DOWN':
                return 1.0  # Perfect
            elif actual_direction == 'SIDEWAYS':
                return 0.5  # Partial credit
            else:  # UP
                return 0.0  # Wrong

        else:  # HOLD
            if actual_direction == 'SIDEWAYS':
                return 1.0  # Correct
            elif actual_direction in ['UP', 'DOWN']:
                return 0.5  # Neutral was okay
            else:
                return 0.0

    async def _store_performance_record(self, record: PerformanceRecord):
        """Store performance record in database"""
        try:
            performance_data = {
                'symbol': record.symbol,
                'agent_type': record.agent_type,
                'recommendation_id': None,  # Would link to actual recommendation if available
                'actual_direction': record.actual_direction,
                'accuracy_score': record.accuracy_score,
                'timestamp': record.timestamp.timestamp()
            }

            self.db_manager.save_agent_performance(performance_data)

        except Exception as e:
            logger.error(f"Error storing performance record: {e}")

    async def get_agent_performance_summary(self, agent_type: str,
                                          days: int = 30) -> Dict[str, Any]:
        """Get performance summary for an agent"""
        try:
            # Get performance data from database
            performance_data = self.db_manager.get_agent_performance_history(agent_type, limit=100)

            if not performance_data:
                return {
                    'agent_type': agent_type,
                    'total_evaluations': 0,
                    'avg_accuracy': 0.0,
                    'win_rate': 0.0,
                    'period_days': days
                }

            # Filter by time period
            cutoff = datetime.now().timestamp() - (days * 24 * 60 * 60)
            recent_data = [p for p in performance_data if p['timestamp'] > cutoff]

            if not recent_data:
                return {
                    'agent_type': agent_type,
                    'total_evaluations': 0,
                    'avg_accuracy': 0.0,
                    'win_rate': 0.0,
                    'period_days': days
                }

            accuracy_scores = [p['accuracy_score'] for p in recent_data]

            # Calculate metrics
            avg_accuracy = statistics.mean(accuracy_scores)
            win_rate = sum(1 for score in accuracy_scores if score >= 0.8) / len(accuracy_scores)

            return {
                'agent_type': agent_type,
                'total_evaluations': len(recent_data),
                'avg_accuracy': avg_accuracy,
                'win_rate': win_rate,
                'period_days': days,
                'accuracy_trend': accuracy_scores[-10:] if len(accuracy_scores) >= 10 else accuracy_scores
            }

        except Exception as e:
            logger.error(f"Error getting performance summary for {agent_type}: {e}")
            return {}

    async def update_agent_weights(self, coordinator_agent) -> Dict[str, float]:
        """Update agent weights based on recent performance"""
        try:
            weights = {}
            agent_types = ['sentiment', 'technical', 'fundamental', 'risk']

            for agent_type in agent_types:
                summary = await self.get_agent_performance_summary(agent_type, days=30)

                if summary.get('total_evaluations', 0) > 5:
                    # Weight based on accuracy (0.5 to 1.0 range)
                    accuracy = summary.get('avg_accuracy', 0.5)
                    weight = 0.5 + (accuracy * 0.5)
                else:
                    # Default weight for agents with insufficient data
                    weight = 0.75

                weights[agent_type] = weight

            # Update coordinator agent weights
            if hasattr(coordinator_agent, 'agent_weights'):
                coordinator_agent.agent_weights.update(weights)

            logger.info(f"Updated agent weights: {weights}")
            return weights

        except Exception as e:
            logger.error(f"Error updating agent weights: {e}")
            return {}

    async def get_leaderboard(self, days: int = 30) -> List[Dict[str, Any]]:
        """Get agent performance leaderboard"""
        try:
            agent_types = ['sentiment', 'technical', 'fundamental', 'risk', 'coordinator']
            leaderboard = []

            for agent_type in agent_types:
                summary = await self.get_agent_performance_summary(agent_type, days)
                if summary.get('total_evaluations', 0) > 0:
                    leaderboard.append(summary)

            # Sort by average accuracy
            leaderboard.sort(key=lambda x: x.get('avg_accuracy', 0), reverse=True)

            return leaderboard

        except Exception as e:
            logger.error(f"Error getting leaderboard: {e}")
            return []

    async def generate_performance_report(self, days: int = 30) -> Dict[str, Any]:
        """Generate comprehensive performance report"""
        try:
            leaderboard = await self.get_leaderboard(days)

            # Calculate system-wide metrics
            all_accuracies = []
            for agent in leaderboard:
                if agent.get('total_evaluations', 0) > 0:
                    all_accuracies.extend(agent.get('accuracy_trend', []))

            report = {
                'period_days': days,
                'total_agents': len(leaderboard),
                'system_avg_accuracy': statistics.mean(all_accuracies) if all_accuracies else 0.0,
                'best_performing_agent': leaderboard[0] if leaderboard else None,
                'leaderboard': leaderboard,
                'generated_at': datetime.now().isoformat()
            }

            return report

        except Exception as e:
            logger.error(f"Error generating performance report: {e}")
            return {}

# Global instance
_performance_ledger = None

def get_performance_ledger() -> PerformanceLedger:
    """Get global performance ledger instance"""
    global _performance_ledger
    if _performance_ledger is None:
        _performance_ledger = PerformanceLedger()
    return _performance_ledger

if __name__ == "__main__":
    # Test performance ledger
    async def test():
        logging.basicConfig(level=logging.INFO)

        ledger = PerformanceLedger()

        # Test leaderboard
        leaderboard = await ledger.get_leaderboard()
        print(f"Performance Leaderboard: {leaderboard}")

        # Test report
        report = await ledger.generate_performance_report()
        print(f"Performance Report: {report}")

    asyncio.run(test())
