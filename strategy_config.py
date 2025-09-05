#!/usr/bin/env python3
"""
Strategy Configuration for Liquidity Vacuum Detection
====================================================

Centralized configuration for all strategy parameters.
Modify these values to optimize the strategy performance.
"""

# Strategy Parameters
STRATEGY_CONFIG = {
    # Sweep Detection
    "min_sweep_size": 5000,           # Minimum trade size to consider as sweep
    "sweep_threshold_strong": 5.0,    # Strong signal threshold
    "sweep_threshold_moderate": 3.0,  # Moderate signal threshold
    
    # Microstructure Imbalance Score (MIS) Thresholds
    "mis_threshold_strong": 0.6,      # Strong MIS threshold
    "mis_threshold_moderate": 0.4,    # Moderate MIS threshold
    
    # Refill Pattern Thresholds
    "refill_threshold_strong": 0.3,   # Strong refill asymmetry threshold
    "refill_threshold_moderate": 0.2, # Moderate refill asymmetry threshold
    
    # Position Sizing
    "base_position_size": 0.02,       # 2% of balance per trade
    "max_position_size": 0.05,        # 5% maximum position size
    "kelly_enabled": True,            # Enable Kelly Criterion position sizing
    
    # Risk Management
    "stop_loss_base": 0.001,          # 0.1% base stop loss
    "take_profit_base": 0.001,        # 0.1% base take profit
    "max_hold_time": 300000,          # 5 minutes max hold time (ms)
    "max_positions": 3,               # Maximum concurrent positions
    
    # Execution
    "delay_ms": 1500,                 # Execution delay compensation
    "price_buffer_bps": 2,            # Price buffer in basis points
    
    # Data Processing
    "order_book_levels": 10,          # Number of order book levels to analyze
    "trade_window_size": 50,          # Number of recent trades for analysis
    "volatility_window": 20,          # Window for volatility calculation
    "refill_analysis_snapshots": 10,  # Snapshots to analyze for refill pattern
    
    # Performance Tracking
    "min_trades_for_metrics": 10,     # Minimum trades before calculating metrics
    "performance_update_interval": 100, # Update performance every N trades
}

# Symbol-specific configurations
SYMBOL_CONFIGS = {
    "DOGE_USDT": {
        "min_sweep_size": 3000,       # Lower threshold for DOGE
        "volatility_multiplier": 1.0,
        "liquidity_factor": 1.0,
    },
    "PEPE_USDT": {
        "min_sweep_size": 10000,      # Higher threshold for PEPE
        "volatility_multiplier": 1.2,
        "liquidity_factor": 0.8,
    },
    "SEI_USDT": {
        "min_sweep_size": 5000,
        "volatility_multiplier": 1.1,
        "liquidity_factor": 0.9,
    },
    "SHIB_USDT": {
        "min_sweep_size": 2000,       # Lower threshold for SHIB
        "volatility_multiplier": 1.3,
        "liquidity_factor": 0.7,
    }
}

# Risk Management Rules
RISK_RULES = {
    "max_daily_loss": 0.05,           # 5% maximum daily loss
    "max_drawdown": 0.15,             # 15% maximum drawdown
    "correlation_threshold": 0.7,     # Maximum correlation with BTC
    "volatility_threshold": 0.05,     # Maximum volatility threshold
    "min_win_rate": 0.45,             # Minimum win rate to continue trading
}

# Performance Targets
PERFORMANCE_TARGETS = {
    "target_win_rate": 0.58,          # Target win rate
    "target_sharpe": 1.5,             # Target Sharpe ratio
    "target_profit_factor": 1.5,      # Target profit factor
    "max_avg_duration": 300,          # Maximum average trade duration (seconds)
    "min_trades_per_day": 5,          # Minimum trades per day
}

# Logging Configuration
LOGGING_CONFIG = {
    "level": "INFO",                  # DEBUG, INFO, WARNING, ERROR
    "log_trades": True,               # Log individual trades
    "log_signals": True,              # Log signal generation
    "log_performance": True,          # Log performance updates
    "log_file": "backtest.log",       # Log file name
}

# Data Processing Configuration
DATA_CONFIG = {
    "max_memory_trades": 1000,        # Maximum trades to keep in memory
    "max_memory_orderbooks": 1000,    # Maximum order books to keep in memory
    "data_compression": False,        # Enable data compression
    "cache_size": 10000,              # Cache size for processed data
}

def get_config(symbol: str = None) -> dict:
    """
    Get configuration for a specific symbol or default configuration.
    
    Args:
        symbol: Trading symbol (e.g., 'DOGE_USDT')
        
    Returns:
        Merged configuration dictionary
    """
    config = STRATEGY_CONFIG.copy()
    
    if symbol and symbol in SYMBOL_CONFIGS:
        symbol_config = SYMBOL_CONFIGS[symbol]
        config.update(symbol_config)
    
    return config

def validate_config(config: dict) -> bool:
    """
    Validate configuration parameters.
    
    Args:
        config: Configuration dictionary to validate
        
    Returns:
        True if valid, False otherwise
    """
    required_keys = [
        "min_sweep_size", "sweep_threshold_strong", "sweep_threshold_moderate",
        "mis_threshold_strong", "mis_threshold_moderate",
        "refill_threshold_strong", "refill_threshold_moderate",
        "base_position_size", "max_position_size", "stop_loss_base", "take_profit_base"
    ]
    
    for key in required_keys:
        if key not in config:
            print(f"❌ Missing required configuration key: {key}")
            return False
        
        if not isinstance(config[key], (int, float)):
            print(f"❌ Invalid type for {key}: {type(config[key])}")
            return False
    
    # Validate ranges
    if not 0 < config["base_position_size"] <= 0.1:
        print(f"❌ base_position_size must be between 0 and 0.1, got {config['base_position_size']}")
        return False
    
    if not 0 < config["max_position_size"] <= 0.2:
        print(f"❌ max_position_size must be between 0 and 0.2, got {config['max_position_size']}")
        return False
    
    if config["base_position_size"] > config["max_position_size"]:
        print(f"❌ base_position_size ({config['base_position_size']}) cannot be greater than max_position_size ({config['max_position_size']})")
        return False
    
    return True

def print_config(config: dict, symbol: str = None):
    """
    Print configuration in a readable format.
    
    Args:
        config: Configuration dictionary
        symbol: Trading symbol (optional)
    """
    print(f"\n📋 Strategy Configuration{' for ' + symbol if symbol else ''}")
    print("=" * 50)
    
    print(f"\n🔍 Sweep Detection:")
    print(f"   Min Sweep Size: {config['min_sweep_size']:,}")
    print(f"   Strong Threshold: {config['sweep_threshold_strong']}")
    print(f"   Moderate Threshold: {config['sweep_threshold_moderate']}")
    
    print(f"\n📊 MIS Thresholds:")
    print(f"   Strong: {config['mis_threshold_strong']}")
    print(f"   Moderate: {config['mis_threshold_moderate']}")
    
    print(f"\n🔄 Refill Pattern:")
    print(f"   Strong: {config['refill_threshold_strong']}")
    print(f"   Moderate: {config['refill_threshold_moderate']}")
    
    print(f"\n💰 Position Sizing:")
    print(f"   Base Size: {config['base_position_size']:.1%}")
    print(f"   Max Size: {config['max_position_size']:.1%}")
    print(f"   Kelly Criterion: {'Enabled' if config.get('kelly_enabled', True) else 'Disabled'}")
    
    print(f"\n🛡️  Risk Management:")
    print(f"   Stop Loss: {config['stop_loss_base']:.3%}")
    print(f"   Take Profit: {config['take_profit_base']:.3%}")
    print(f"   Max Hold Time: {config['max_hold_time']/1000:.0f}s")
    print(f"   Max Positions: {config['max_positions']}")
    
    print(f"\n⚡ Execution:")
    print(f"   Delay Compensation: {config['delay_ms']}ms")
    print(f"   Price Buffer: {config['price_buffer_bps']} bps")

if __name__ == "__main__":
    # Test configuration
    print("Testing configuration...")
    
    for symbol in ["DOGE_USDT", "PEPE_USDT", "SEI_USDT", "SHIB_USDT"]:
        config = get_config(symbol)
        print(f"\n{symbol}:")
        if validate_config(config):
            print("✅ Configuration valid")
        else:
            print("❌ Configuration invalid")
    
    # Print sample configuration
    print_config(get_config("DOGE_USDT"), "DOGE_USDT")
