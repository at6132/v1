#!/usr/bin/env python3
"""
Test script for Liquidity Vacuum Detection Backtester
=====================================================

Simple test to verify the backtester is working correctly.
"""

import sys
from pathlib import Path
from liquidity_vacuum_backtester import LiquidityVacuumBacktester, OrderBook, OrderBookLevel, Trade
from strategy_config import get_config, validate_config

def test_configuration():
    """Test configuration loading and validation"""
    print("🧪 Testing configuration...")
    
    for symbol in ["DOGE_USDT", "PEPE_USDT", "SEI_USDT", "SHIB_USDT"]:
        config = get_config(symbol)
        if validate_config(config):
            print(f"   ✅ {symbol}: Configuration valid")
        else:
            print(f"   ❌ {symbol}: Configuration invalid")
            return False
    
    print("   ✅ All configurations valid")
    return True

def test_backtester_initialization():
    """Test backtester initialization"""
    print("🧪 Testing backtester initialization...")
    
    try:
        backtester = LiquidityVacuumBacktester(
            data_dir="data",
            symbol="DOGE_USDT",
            initial_balance=10000.0,
            delay_ms=1500,
            max_positions=3
        )
        print("   ✅ Backtester initialized successfully")
        return True
    except Exception as e:
        print(f"   ❌ Backtester initialization failed: {e}")
        return False

def test_mis_calculation():
    """Test MIS calculation"""
    print("🧪 Testing MIS calculation...")
    
    try:
        backtester = LiquidityVacuumBacktester(
            data_dir="data",
            symbol="DOGE_USDT",
            initial_balance=10000.0
        )
        
        # Create test order book
        bids = [
            OrderBookLevel(price=0.5, size=1000, timestamp=1000),
            OrderBookLevel(price=0.499, size=2000, timestamp=1000),
            OrderBookLevel(price=0.498, size=1500, timestamp=1000),
        ]
        asks = [
            OrderBookLevel(price=0.501, size=800, timestamp=1000),
            OrderBookLevel(price=0.502, size=1200, timestamp=1000),
            OrderBookLevel(price=0.503, size=900, timestamp=1000),
        ]
        
        order_book = OrderBook(bids=bids, asks=asks, timestamp=1000)
        
        # Create test trades
        trades = [
            Trade(price=0.501, size=100, side="buy", timestamp=1000),
            Trade(price=0.5, size=150, side="sell", timestamp=1000),
        ]
        
        mis = backtester.calculate_mis(order_book, trades)
        print(f"   ✅ MIS calculated: {mis:.4f}")
        return True
        
    except Exception as e:
        print(f"   ❌ MIS calculation failed: {e}")
        return False

def test_sweep_detection():
    """Test sweep detection"""
    print("🧪 Testing sweep detection...")
    
    try:
        backtester = LiquidityVacuumBacktester(
            data_dir="data",
            symbol="DOGE_USDT",
            initial_balance=10000.0
        )
        
        # Create test order books
        bids_before = [
            OrderBookLevel(price=0.5, size=1000, timestamp=1000),
            OrderBookLevel(price=0.499, size=2000, timestamp=1000),
        ]
        asks_before = [
            OrderBookLevel(price=0.501, size=800, timestamp=1000),
            OrderBookLevel(price=0.502, size=1200, timestamp=1000),
        ]
        
        bids_after = [
            OrderBookLevel(price=0.5, size=1000, timestamp=1000),
        ]
        asks_after = [
            OrderBookLevel(price=0.502, size=1200, timestamp=1000),
        ]
        
        order_book_before = OrderBook(bids=bids_before, asks=asks_before, timestamp=1000)
        order_book_after = OrderBook(bids=bids_after, asks=asks_after, timestamp=1000)
        
        # Create test trade
        trade = Trade(price=0.501, size=10000, side="buy", timestamp=1000)
        
        is_sweep, sweep_score = backtester.detect_sweep(trade, order_book_before, order_book_after)
        print(f"   ✅ Sweep detection: {is_sweep}, score: {sweep_score:.2f}")
        return True
        
    except Exception as e:
        print(f"   ❌ Sweep detection failed: {e}")
        return False

def test_data_directory():
    """Test if data directory exists and has data"""
    print("🧪 Testing data directory...")
    
    data_dir = Path("data")
    if not data_dir.exists():
        print("   ❌ Data directory does not exist")
        print("   💡 Run your data collection scripts first:")
        print("      python datadoge.py")
        print("      python datapepe.py")
        print("      python datasei.py")
        print("      python datashib.py")
        return False
    
    # Check for symbol directories
    symbols = ["DOGE_USDT", "PEPE_USDT", "SEI_USDT", "SHIB_USDT"]
    found_symbols = []
    
    for symbol in symbols:
        symbol_dir = data_dir / symbol
        if symbol_dir.exists():
            found_symbols.append(symbol)
            print(f"   ✅ Found data for {symbol}")
        else:
            print(f"   ⚠️  No data for {symbol}")
    
    if not found_symbols:
        print("   ❌ No symbol data found")
        return False
    
    print(f"   ✅ Found data for {len(found_symbols)} symbols: {', '.join(found_symbols)}")
    return True

def main():
    """Run all tests"""
    print("🚀 Running Liquidity Vacuum Backtester Tests")
    print("=" * 50)
    
    tests = [
        test_configuration,
        test_backtester_initialization,
        test_mis_calculation,
        test_sweep_detection,
        test_data_directory,
    ]
    
    passed = 0
    total = len(tests)
    
    for test in tests:
        try:
            if test():
                passed += 1
            print()
        except Exception as e:
            print(f"   ❌ Test failed with exception: {e}")
            print()
    
    print("=" * 50)
    print(f"📊 Test Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 All tests passed! Backtester is ready to use.")
        print("\n💡 Next steps:")
        print("   1. Run: python run_backtest.py --symbol DOGE_USDT --start 2025-01-01 --end 2025-01-04")
        print("   2. Check the results and adjust parameters in strategy_config.py")
        print("   3. Run backtests on different symbols and time periods")
        return True
    else:
        print("❌ Some tests failed. Please fix the issues before running backtests.")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
