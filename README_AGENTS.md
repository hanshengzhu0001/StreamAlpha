# StreamAlpha - Event-Driven Agent System

## System Architecture

The StreamAlpha system runs continuously with the following components:

### 1. **Data Pipeline** (Always Running)
- **Price Consumer**: Polls Alpaca API every 5 seconds
  - Updates cache in real-time
  - Samples to database every 5 minutes
  - Logs with timestamps: `[YYYY-MM-DD HH:MM:SS]`
  
- **News Consumer**: Fetches news from NewsAPI every 5 minutes
  - All news saved to database with timestamps
  - Logs with timestamps: `[YYYY-MM-DD HH:MM:SS]`

### 2. **Processing Engine** (Always Running)
- Monitors price and news data
- Calculates technical indicators
- Detects market events (price spikes, sentiment changes, technical signals)
- **Triggers agents only when events occur**

### 3. **AI Agents** (Triggered on Events Only)
Agents are **NOT** running continuously. They are triggered automatically when:

- **Price Events**: Significant price movements (>threshold)
- **Sentiment Events**: Negative sentiment spikes
- **Technical Events**: RSI overbought/oversold, MACD crossovers

When an event is detected:
1. Event is logged with timestamp
2. Event is stored in cache
3. Coordinator Agent is triggered automatically
4. Coordinator coordinates all specialized agents:
   - Sentiment Agent
   - Technical Agent
   - Fundamental Agent
   - Risk Agent
5. Final recommendation is generated and logged

## Logging

All logs include timestamps in format: `[YYYY-MM-DD HH:MM:SS]`

### Price Logs
- **INFO level**: When saved to DB (every 5 minutes)
  - Format: `[2026-01-05 20:00:00] ✅ Price: AAPL = $272.10 (bid: $272.00, ask: $272.20) [Saved to DB]`
- **DEBUG level**: Cache-only updates (every 5 seconds)

### News Logs
- **INFO level**: All news articles
  - Format: `[2026-01-05 20:00:00] 📰 News: Headline... | Source: NewsAPI | Symbols: AAPL, MSFT | Article Time: 2026-01-05 19:55:00`

### Event Logs
- **INFO level**: Market events detected
  - Format: `[2026-01-05 20:00:00] 📢 Market event detected: price_spike_up for AAPL (severity: high)`

### Agent Logs
- **INFO level**: Agent triggers and results
  - Format: `[2026-01-05 20:00:00] 🤖 Triggering agents for AAPL (event: price_spike_up)`
  - Format: `[2026-01-05 20:00:15] ✅ Agent analysis complete for AAPL: BUY (confidence: 0.85)`

## Running the System

```bash
# On the server
cd ~/StreamAlpha
source venv/bin/activate
python3 main.py --mode full --symbols AAPL MSFT NVDA
```

The system will:
- ✅ Run continuously
- ✅ Log all activity with timestamps
- ✅ Trigger agents automatically on events
- ✅ Store all data with timestamps for historical analysis

## Monitoring

Check system status:
```bash
# Check if running
ps aux | grep 'python.*main.py'

# View logs
tail -f streamalpha.log

# Check for events
tail -f streamalpha.log | grep -E '(Event|Triggering|Agent)'
```

## Data Storage

- **Cache**: Real-time data (updated every 5 seconds for prices)
- **Database**: Sampled data (every 5 minutes for prices, all news)
- **All data includes timestamps** for agents to use in analysis

