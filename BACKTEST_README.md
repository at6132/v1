# Liquidity Vacuum Detection Strategy Backtester

A sophisticated backtester for the Liquidity Vacuum Detection strategy that exploits temporary liquidity imbalances during momentum shifts.

## 🎯 Strategy Overview

The strategy identifies when large aggressive orders consume multiple price levels, creating a "vacuum" that attracts refill flow in a predictable pattern. It focuses on momentum shifts rather than mean reversion scenarios.

### Key Components

1. **Microstructure Imbalance Score (MIS)** - Analyzes order book shape asymmetry
2. **Sweep Detection** - Identifies large trades that consume multiple price levels
3. **Liquidity Refill Pattern Recognition** - Analyzes how the order book refills after sweeps
4. **1500ms Delay Compensation** - Adjusts for execution delays
5. **Dynamic Position Sizing** - Uses Kelly Criterion for optimal sizing
6. **Adaptive Risk Management** - Dynamic stop loss and take profit levels

## 🚀 Quick Start

### 1. Prerequisites

Make sure you have collected data using your data collection scripts:

```bash
# Run data collection (in separate terminals)
python datadoge.py
python datapepe.py
python datasei.py
python datashib.py
```

### 2. Run Backtest

```bash
# Basic backtest for DOGE_USDT
python run_backtest.py --symbol DOGE_USDT --start 2025-01-01 --end 2025-01-04

# Backtest with custom parameters
python run_backtest.py --symbol PEPE_USDT --start 2025-01-01 --end 2025-01-04 --balance 50000 --delay 2000

# Backtest all symbols
python run_backtest.py --symbol DOGE_USDT --start 2025-01-01 --end 2025-01-04
python run_backtest.py --symbol PEPE_USDT --start 2025-01-01 --end 2025-01-04
python run_backtest.py --symbol SEI_USDT --start 2025-01-01 --end 2025-01-04
python run_backtest.py --symbol SHIB_USDT --start 2025-01-01 --end 2025-01-04
```

### 3. Advanced Usage

```python
from liquidity_vacuum_backtester import LiquidityVacuumBacktester

# Initialize with custom parameters
backtester = LiquidityVacuumBacktester(
    data_dir="data",
    symbol="DOGE_USDT",
    initial_balance=10000.0,
    delay_ms=1500,
    max_positions=3
)

# Run backtest
backtester.run_backtest("2025-01-01", "2025-01-04")

# Get performance metrics
metrics = backtester.get_performance_metrics()
print(f"Win Rate: {metrics['win_rate']:.2%}")
print(f"Sharpe Ratio: {metrics['sharpe_ratio']:.2f}")
```

## 📊 Performance Metrics

The backtester provides comprehensive performance analysis:

### Trade Statistics
- Total Trades
- Winning/Losing Trades
- Win Rate
- Average Win/Loss

### P&L Analysis
- Total PnL
- Total Return
- Average Win/Loss Amounts
- Average Win/Loss Percentages

### Risk Metrics
- Volatility
- Sharpe Ratio
- Maximum Drawdown
- Profit Factor

### Timing Analysis
- Average Trade Duration
- Trade Frequency

## ⚙️ Configuration

### Strategy Parameters

Edit `strategy_config.py` to adjust strategy parameters:

```python
STRATEGY_CONFIG = {
    # Sweep Detection
    "min_sweep_size": 5000,           # Minimum trade size for sweep
    "sweep_threshold_strong": 5.0,    # Strong signal threshold
    "sweep_threshold_moderate": 3.0,  # Moderate signal threshold
    
    # Position Sizing
    "base_position_size": 0.02,       # 2% of balance per trade
    "max_position_size": 0.05,        # 5% maximum position size
    
    # Risk Management
    "stop_loss_base": 0.001,          # 0.1% base stop loss
    "take_profit_base": 0.001,        # 0.1% base take profit
    "max_hold_time": 300000,          # 5 minutes max hold time
}
```

### Symbol-Specific Settings

Each symbol can have customized parameters:

```python
SYMBOL_CONFIGS = {
    "DOGE_USDT": {
        "min_sweep_size": 3000,       # Lower threshold for DOGE
        "volatility_multiplier": 1.0,
    },
    "PEPE_USDT": {
        "min_sweep_size": 10000,      # Higher threshold for PEPE
        "volatility_multiplier": 1.2,
    },
}
```

## 🔧 Strategy Logic

### 1. Microstructure Imbalance Score (MIS)

```python
def calculate_mis(order_book, trades_window):
    # Analyze order book shape asymmetry
    bid_depth_weighted = sum([price * size for price, size in bids[:10]])
    ask_depth_weighted = sum([price * size for price, size in asks[:10]])
    
    # Calculate pressure differential
    bid_pressure = bid_depth_weighted / (bid_depth_weighted + ask_depth_weighted)
    
    # Weighted order book imbalance (top 5 levels)
    total_bid_size = sum([size for _, size in bids[:5]])
    total_ask_size = sum([size for _, size in asks[:5]])
    book_imbalance = (total_bid_size - total_ask_size) / (total_bid_size + total_ask_size)
    
    # Trade flow imbalance (last 50 trades)
    buy_volume = sum([t.size for t in trades_window if t.side == 'buy'])
    sell_volume = sum([t.size for t in trades_window if t.side == 'sell'])
    flow_imbalance = (buy_volume - sell_volume) / (buy_volume + sell_volume)
    
    return bid_pressure * 0.3 + book_imbalance * 0.3 + flow_imbalance * 0.4
```

### 2. Sweep Detection

```python
def detect_sweep(trade, order_book_before, order_book_after):
    if trade.size < min_sweep_size:
        return False, 0
    
    # Calculate levels consumed
    levels_consumed = count_consumed_levels(
        order_book_before.asks, 
        order_book_after.asks,
        trade.price
    )
    
    # Sweep score based on size and levels consumed
    sweep_score = (trade.size / avg_trade_size) * levels_consumed
    
    return sweep_score > 3.0, sweep_score
```

### 3. Entry Signal Generation

```python
def generate_signal(current_state):
    mis = calculate_mis(current_state.order_book, current_state.recent_trades)
    sweep_detected, sweep_score = detect_sweep(...)
    refill_asymmetry = analyze_refill_pattern(...)
    
    # Strong signal conditions
    if (sweep_score > 5.0 and abs(mis) > 0.6 and abs(refill_asymmetry) > 0.3):
        if mis > 0 and refill_asymmetry > 0:
            return SignalType.BUY_STRONG
        elif mis < 0 and refill_asymmetry < 0:
            return SignalType.SELL_STRONG
    
    # Moderate signal conditions
    elif (sweep_score > 3.0 and abs(mis) > 0.4 and abs(refill_asymmetry) > 0.2):
        if mis > 0 and refill_asymmetry > 0:
            return SignalType.BUY_MODERATE
        elif mis < 0 and refill_asymmetry < 0:
            return SignalType.SELL_MODERATE
    
    return None
```

## 📈 Expected Performance

Based on strategy design and constraints:

- **Expected Win Rate**: 58-62%
- **Average Winning Trade**: +0.15% (after fees)
- **Average Losing Trade**: -0.08% (after fees)
- **Expected Trades per Day**: 15-25
- **Sharpe Ratio Target**: 1.5-2.0

## 🛡️ Risk Management

### Position Limits
- Maximum 3 concurrent positions
- 2% base position size (5% maximum)
- Kelly Criterion position sizing

### Stop Loss & Take Profit
- Adaptive stop loss based on volatility
- Momentum-based take profit targets
- Time-based exits (5 minutes max)

### Risk Filters
- Correlation filter with BTC
- Volatility threshold limits
- Minimum win rate requirements

## 📁 File Structure

```
├── liquidity_vacuum_backtester.py  # Main backtester class
├── run_backtest.py                 # Command-line runner
├── strategy_config.py              # Configuration parameters
├── BACKTEST_README.md              # This documentation
└── data/                           # Data directory
    ├── DOGE_USDT/
    │   ├── depth_full/
    │   ├── depth_diff/
    │   ├── trades/
    │   └── ticker/
    ├── PEPE_USDT/
    ├── SEI_USDT/
    └── SHIB_USDT/
```

## 🔍 Troubleshooting

### Common Issues

1. **No data files found**
   - Ensure data collection scripts are running
   - Check data directory structure
   - Verify date range has data

2. **Configuration errors**
   - Run `python strategy_config.py` to validate
   - Check parameter ranges and types

3. **Memory issues**
   - Reduce `max_memory_trades` and `max_memory_orderbooks`
   - Process data in smaller chunks

### Debug Mode

Enable debug logging:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## 📊 Sample Output

```
================================================================================
LIQUIDITY VACUUM DETECTION STRATEGY - BACKTEST RESULTS
================================================================================

📊 TRADE STATISTICS:
   Total Trades: 47
   Winning Trades: 28
   Losing Trades: 19
   Win Rate: 59.57%

💰 P&L ANALYSIS:
   Total PnL: $1,247.83
   Total Return: 12.48%
   Average Win: $89.45 (0.15%)
   Average Loss: $-45.23 (-0.08%)

📈 RISK METRICS:
   Volatility: 0.0234
   Sharpe Ratio: 1.67
   Max Drawdown: 3.2%
   Profit Factor: 1.89

⏱️  TIMING:
   Average Duration: 127.3 seconds

💵 BALANCE:
   Initial Balance: $10,000.00
   Final Balance: $11,247.83
================================================================================
```

## 🤝 Contributing

To improve the backtester:

1. Add new performance metrics
2. Implement additional risk management rules
3. Optimize data processing algorithms
4. Add more sophisticated signal generation
5. Implement machine learning features

## 📝 License

This backtester is part of the ATQ Ventures trading system.
