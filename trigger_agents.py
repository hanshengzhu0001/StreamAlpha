#!/usr/bin/env python3
"""
Script to trigger agents and show their recommendations
"""
import asyncio
import sys
from datetime import datetime

sys.path.insert(0, '.')

from event_driven_agents.coordinator_agent import get_coordinator_agent

async def trigger_agents():
    """Trigger agents to analyze symbols"""
    print("🤖 TRIGGERING MULTI-AGENT SYSTEM")
    print("=" * 60)
    print()
    
    symbols = ['AAPL', 'MSFT', 'NVDA']
    coordinator = await get_coordinator_agent()
    
    for symbol in symbols:
        print(f"📊 Analyzing {symbol}...")
        print("-" * 60)
        
        try:
            # Trigger coordinator analysis (which triggers all agents)
            signal = await coordinator.coordinate_analysis(symbol, trigger_event={'type': 'price_update'})
            
            if signal:
                print(f"✅ {symbol} Analysis Complete!")
                print(f"   🎯 FINAL RECOMMENDATION: {signal.recommendation}")
                print(f"   📈 Confidence: {signal.confidence:.2%}")
                print(f"   💭 Reasoning: {signal.reasoning[:150]}...")
                print()
                
                if signal.agent_contributions:
                    print(f"   🤖 Agent Contributions:")
                    for agent_name, contrib in signal.agent_contributions.items():
                        rec = contrib.get('recommendation', 'N/A')
                        conf = contrib.get('confidence', 0)
                        print(f"      - {agent_name.upper()}: {rec} (confidence: {conf:.2%})")
                print()
            else:
                print(f"   ⚠️  No signal generated (may need more data)")
                print()
        
        except Exception as e:
            print(f"   ❌ Error analyzing {symbol}: {e}")
            print()
    
    print("=" * 60)
    print("✅ Agent analysis complete!")

if __name__ == "__main__":
    asyncio.run(trigger_agents())

