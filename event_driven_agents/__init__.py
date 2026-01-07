"""
Event-driven multi-agent system for financial analysis
"""
from .sentiment_agent import SentimentAgent
from .technical_agent import TechnicalAgent
from .fundamental_agent import FundamentalAgent
from .risk_agent import RiskAgent
from .coordinator_agent import CoordinatorAgent

__all__ = [
    'SentimentAgent',
    'TechnicalAgent',
    'FundamentalAgent',
    'RiskAgent',
    'CoordinatorAgent'
]
