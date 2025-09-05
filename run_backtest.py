#!/usr/bin/env python3
"""
Backtest Runner for Liquidity Vacuum Detection Strategy
======================================================

Simple script to run the backtester with different configurations.

Usage:
    python run_backtest.py --symbol DOGE_USDT --start 2025-01-01 --end 2025-01-04
    python run_backtest.py --symbol PEPE_USDT --start 2025-01-01 --end 2025-01-04
    python run_backtest.py --symbol SEI_USDT --start 2025-01-01 --end 2025-01-04
    python run_backtest.py --symbol SHIB_USDT --start 2025-01-01 --end 2025-01-04
"""

import argparse
import sys
from pathlib import Path
from liquidity_vacuum_backtester import LiquidityVacuumBacktester

def main():
    parser = argparse.ArgumentParser(description='Run Liquidity Vacuum Detection Strategy Backtest')
    
    parser.add_argument('--symbol', 
                       choices=['DOGE_USDT', 'PEPE_USDT', 'SEI_USDT', 'SHIB_USDT'],
                       default='DOGE_USDT',
                       help='Trading symbol to backtest')
    
    parser.add_argument('--start', 
                       type=str,
                       default='2025-01-01',
                       help='Start date (YYYY-MM-DD)')
    
    parser.add_argument('--end', 
                       type=str,
                       default='2025-01-04',
                       help='End date (YYYY-MM-DD)')
    
    parser.add_argument('--balance', 
                       type=float,
                       default=10000.0,
                       help='Initial balance for backtest')
    
    parser.add_argument('--delay', 
                       type=int,
                       default=1500,
                       help='Execution delay in milliseconds')
    
    parser.add_argument('--max-positions', 
                       type=int,
                       default=3,
                       help='Maximum concurrent positions')
    
    parser.add_argument('--data-dir', 
                       type=str,
                       default='data',
                       help='Data directory path')
    
    args = parser.parse_args()
    
    # Validate data directory exists
    data_path = Path(args.data_dir)
    if not data_path.exists():
        print(f"❌ Error: Data directory '{args.data_dir}' does not exist")
        print(f"   Make sure you have collected data using your data collection scripts")
        sys.exit(1)
    
    # Check if symbol data exists
    symbol_path = data_path / args.symbol
    if not symbol_path.exists():
        print(f"❌ Error: No data found for symbol '{args.symbol}'")
        print(f"   Expected data directory: {symbol_path}")
        print(f"   Available symbols: {[d.name for d in data_path.iterdir() if d.is_dir()]}")
        sys.exit(1)
    
    print(f"🚀 Starting Liquidity Vacuum Detection Backtest")
    print(f"   Symbol: {args.symbol}")
    print(f"   Date Range: {args.start} to {args.end}")
    print(f"   Initial Balance: ${args.balance:,.2f}")
    print(f"   Execution Delay: {args.delay}ms")
    print(f"   Max Positions: {args.max_positions}")
    print(f"   Data Directory: {args.data_dir}")
    print()
    
    try:
        # Initialize backtester
        backtester = LiquidityVacuumBacktester(
            data_dir=args.data_dir,
            symbol=args.symbol,
            initial_balance=args.balance,
            delay_ms=args.delay,
            max_positions=args.max_positions
        )
        
        # Run backtest
        backtester.run_backtest(args.start, args.end)
        
        print(f"\n✅ Backtest completed successfully!")
        
    except KeyboardInterrupt:
        print(f"\n⏹️  Backtest interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error running backtest: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
