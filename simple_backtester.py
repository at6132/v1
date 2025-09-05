#!/usr/bin/env python3
"""
Simple Liquidity Vacuum Backtester
==================================

One script that automatically finds and uses all available data for any symbol.
No configuration files, no complex setup - just run it!

Usage:
    python simple_backtester.py DOGE_USDT
    python simple_backtester.py PEPE_USDT
    python simple_backtester.py SEI_USDT
    python simple_backtester.py SHIB_USDT
"""

import json
import time
import math
import statistics
from pathlib import Path
from datetime import datetime
from collections import deque
from typing import List, Dict, Optional, Tuple

class SimpleBacktester:
    def __init__(self, symbol: str, initial_balance: float = 10000.0):
        self.symbol = symbol
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        
        # Data storage
        self.order_books = deque(maxlen=1000)
        self.trades = deque(maxlen=1000)
        self.positions = []
        self.trade_results = []
        
        # Performance tracking
        self.total_trades = 0
        self.winning_trades = 0
        self.total_pnl = 0.0
        self.peak_balance = initial_balance
        self.max_drawdown = 0.0
        
        print(f"🚀 Simple Backtester for {symbol}")
        print(f"   Initial Balance: ${initial_balance:,.2f}")

    def find_data_files(self) -> List[Path]:
        """Find all data files for the symbol"""
        data_dir = Path("data") / self.symbol
        if not data_dir.exists():
            print(f"❌ No data found for {self.symbol}")
            print(f"   Expected: {data_dir}")
            return []
        
        files = []
        for data_type in ["depth_full", "depth_diff", "trades", "ticker"]:
            type_dir = data_dir / data_type
            if type_dir.exists():
                for date_dir in type_dir.iterdir():
                    if date_dir.is_dir() and date_dir.name.startswith("dt="):
                        for file_path in date_dir.glob("*.jsonl"):
                            files.append(file_path)
        
        files.sort()
        print(f"📁 Found {len(files)} data files")
        return files

    def calculate_mis(self, order_book: Dict) -> float:
        """Calculate Microstructure Imbalance Score"""
        try:
            bids = order_book.get("b", [])
            asks = order_book.get("a", [])
            
            if not bids or not asks:
                return 0.0
            
            # Order book imbalance (top 5 levels)
            bid_size = sum(float(level[1]) for level in bids[:5])
            ask_size = sum(float(level[1]) for level in asks[:5])
            
            if bid_size + ask_size == 0:
                return 0.0
            
            book_imbalance = (bid_size - ask_size) / (bid_size + ask_size)
            
            # Recent trade flow (last 20 trades)
            recent_trades = list(self.trades)[-20:]
            if not recent_trades:
                return book_imbalance
            
            buy_volume = sum(t["size"] for t in recent_trades if t["side"] == "buy")
            sell_volume = sum(t["size"] for t in recent_trades if t["side"] == "sell")
            
            if buy_volume + sell_volume == 0:
                return book_imbalance
            
            flow_imbalance = (buy_volume - sell_volume) / (buy_volume + sell_volume)
            
            # Combined score
            return book_imbalance * 0.6 + flow_imbalance * 0.4
            
        except Exception as e:
            return 0.0

    def detect_sweep(self, trade: Dict, prev_order_book: Dict, current_order_book: Dict) -> Tuple[bool, float]:
        """Detect if trade was a sweep"""
        try:
            if trade["size"] < 5000:  # Min size threshold
                return False, 0.0
            
            # Simple sweep detection: large trade with significant size
            avg_trade_size = statistics.mean([t["size"] for t in list(self.trades)[-50:]]) if len(self.trades) > 0 else trade["size"]
            sweep_score = trade["size"] / max(avg_trade_size, 1000)
            
            return sweep_score > 3.0, sweep_score
            
        except Exception as e:
            return False, 0.0

    def generate_signal(self, order_book: Dict, recent_trades: List[Dict]) -> Optional[str]:
        """Generate trading signal"""
        try:
            # Calculate MIS
            mis = self.calculate_mis(order_book)
            
            # Check for recent sweep
            if len(self.trades) < 2 or len(self.order_books) < 2:
                return None
            
            last_trade = self.trades[-1]
            prev_order_book = self.order_books[-2]
            
            is_sweep, sweep_score = self.detect_sweep(last_trade, prev_order_book, order_book)
            
            if not is_sweep:
                return None
            
            # Signal conditions
            if sweep_score > 5.0 and abs(mis) > 0.6:
                return "BUY_STRONG" if mis > 0 else "SELL_STRONG"
            elif sweep_score > 3.0 and abs(mis) > 0.4:
                return "BUY_MODERATE" if mis > 0 else "SELL_MODERATE"
            
            return None
            
        except Exception as e:
            return None

    def execute_signal(self, signal: str, order_book: Dict):
        """Execute trading signal"""
        try:
            if len(self.positions) >= 3:  # Max 3 positions
                return
            
            # Get mid price
            bids = order_book.get("b", [])
            asks = order_book.get("a", [])
            if not bids or not asks:
                return
            
            mid_price = (float(bids[0][0]) + float(asks[0][0])) / 2
            
            # Calculate position size (2% of balance)
            position_size = self.current_balance * 0.02
            
            # Calculate entry price with delay compensation
            if "BUY" in signal:
                entry_price = mid_price * 1.0002  # +2 bps buffer
                side = "buy"
            else:
                entry_price = mid_price * 0.9998  # -2 bps buffer
                side = "sell"
            
            # Calculate stop loss and take profit
            stop_loss = entry_price * 0.999 if side == "buy" else entry_price * 1.001
            take_profit = entry_price * 1.001 if side == "buy" else entry_price * 0.999
            
            # Create position
            position = {
                "side": side,
                "entry_price": entry_price,
                "size": position_size,
                "entry_time": order_book.get("ts", int(time.time() * 1000)),
                "stop_loss": stop_loss,
                "take_profit": take_profit,
                "signal": signal
            }
            
            self.positions.append(position)
            print(f"📈 Opened {side} position at {entry_price:.6f} (Signal: {signal})")
            
        except Exception as e:
            print(f"❌ Error executing signal: {e}")

    def update_positions(self, current_price: float, current_time: int):
        """Update existing positions"""
        try:
            positions_to_close = []
            
            for i, position in enumerate(self.positions):
                # Check stop loss
                if position["side"] == "buy" and current_price <= position["stop_loss"]:
                    positions_to_close.append((i, "stop_loss"))
                elif position["side"] == "sell" and current_price >= position["stop_loss"]:
                    positions_to_close.append((i, "stop_loss"))
                
                # Check take profit
                elif position["side"] == "buy" and current_price >= position["take_profit"]:
                    positions_to_close.append((i, "take_profit"))
                elif position["side"] == "sell" and current_price <= position["take_profit"]:
                    positions_to_close.append((i, "take_profit"))
                
                # Check time-based exit (5 minutes)
                elif current_time - position["entry_time"] > 300000:  # 5 minutes
                    positions_to_close.append((i, "time_exit"))
            
            # Close positions
            for i, exit_reason in reversed(positions_to_close):
                self.close_position(i, exit_reason, current_price, current_time)
                
        except Exception as e:
            print(f"❌ Error updating positions: {e}")

    def close_position(self, position_index: int, exit_reason: str, exit_price: float, exit_time: int):
        """Close a position and record result"""
        try:
            position = self.positions.pop(position_index)
            
            # Calculate PnL
            if position["side"] == "buy":
                pnl_pct = (exit_price - position["entry_price"]) / position["entry_price"]
            else:
                pnl_pct = (position["entry_price"] - exit_price) / position["entry_price"]
            
            pnl = position["size"] * pnl_pct
            duration_ms = exit_time - position["entry_time"]
            
            # Record trade result
            trade_result = {
                "side": position["side"],
                "entry_price": position["entry_price"],
                "exit_price": exit_price,
                "size": position["size"],
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "duration_ms": duration_ms,
                "exit_reason": exit_reason,
                "signal": position["signal"]
            }
            
            self.trade_results.append(trade_result)
            
            # Update balance and stats
            self.current_balance += pnl
            self.total_trades += 1
            self.total_pnl += pnl
            
            if pnl > 0:
                self.winning_trades += 1
            else:
                self.losing_trades = getattr(self, 'losing_trades', 0) + 1
            
            # Update drawdown
            if self.current_balance > self.peak_balance:
                self.peak_balance = self.current_balance
            else:
                drawdown = (self.peak_balance - self.current_balance) / self.peak_balance
                self.max_drawdown = max(self.max_drawdown, drawdown)
            
            print(f"📉 Closed {position['side']} position: {pnl_pct:.4f}% PnL ({exit_reason})")
            
        except Exception as e:
            print(f"❌ Error closing position: {e}")

    def process_data_file(self, file_path: Path):
        """Process a single data file"""
        try:
            with open(file_path, 'r') as f:
                for line in f:
                    try:
                        data = json.loads(line.strip())
                        
                        # Process order book data
                        if data.get("channel") == "rs.depth.full":
                            order_book = data.get("data", {})
                            if order_book:
                                self.order_books.append(order_book)
                                
                                # Generate signal
                                recent_trades = list(self.trades)[-20:]
                                signal = self.generate_signal(order_book, recent_trades)
                                
                                if signal:
                                    self.execute_signal(signal, order_book)
                                
                                # Update positions
                                bids = order_book.get("b", [])
                                asks = order_book.get("a", [])
                                if bids and asks:
                                    current_price = (float(bids[0][0]) + float(asks[0][0])) / 2
                                    current_time = data.get("ts", int(time.time() * 1000))
                                    self.update_positions(current_price, current_time)
                        
                        # Process trades data
                        elif data.get("channel") == "rs.deal":
                            trades_data = data.get("data", [])
                            for trade_data in trades_data:
                                trade = {
                                    "price": float(trade_data.get("p", 0)),
                                    "size": float(trade_data.get("v", 0)),
                                    "side": "buy" if trade_data.get("T", 0) == 1 else "sell",
                                    "timestamp": data.get("ts", int(time.time() * 1000))
                                }
                                self.trades.append(trade)
                        
                    except json.JSONDecodeError:
                        continue
                    except Exception as e:
                        continue
                        
        except Exception as e:
            print(f"❌ Error processing {file_path}: {e}")

    def run_backtest(self):
        """Run the complete backtest"""
        print(f"\n🔍 Looking for data files...")
        files = self.find_data_files()
        
        if not files:
            return
        
        print(f"\n📊 Processing {len(files)} files...")
        
        for i, file_path in enumerate(files, 1):
            print(f"   Processing {i}/{len(files)}: {file_path.name}")
            self.process_data_file(file_path)
        
        # Print results
        self.print_results()

    def print_results(self):
        """Print backtest results"""
        print(f"\n" + "="*60)
        print(f"🎯 BACKTEST RESULTS FOR {self.symbol}")
        print(f"="*60)
        
        if not self.trade_results:
            print("❌ No trades completed")
            return
        
        # Basic stats
        total_trades = len(self.trade_results)
        winning_trades = sum(1 for t in self.trade_results if t["pnl"] > 0)
        losing_trades = total_trades - winning_trades
        win_rate = winning_trades / total_trades if total_trades > 0 else 0
        
        # PnL stats
        total_pnl = sum(t["pnl"] for t in self.trade_results)
        total_return = (self.current_balance - self.initial_balance) / self.initial_balance
        
        avg_win = statistics.mean([t["pnl"] for t in self.trade_results if t["pnl"] > 0]) if winning_trades > 0 else 0
        avg_loss = statistics.mean([t["pnl"] for t in self.trade_results if t["pnl"] < 0]) if losing_trades > 0 else 0
        
        # Risk metrics
        returns = [t["pnl_pct"] for t in self.trade_results]
        volatility = statistics.stdev(returns) if len(returns) > 1 else 0
        sharpe_ratio = (statistics.mean(returns) / volatility) if volatility > 0 else 0
        
        # Time stats
        avg_duration = statistics.mean([t["duration_ms"] for t in self.trade_results]) / 1000
        
        print(f"\n📊 TRADE STATISTICS:")
        print(f"   Total Trades: {total_trades}")
        print(f"   Winning Trades: {winning_trades}")
        print(f"   Losing Trades: {losing_trades}")
        print(f"   Win Rate: {win_rate:.2%}")
        
        print(f"\n💰 P&L ANALYSIS:")
        print(f"   Total PnL: ${total_pnl:,.2f}")
        print(f"   Total Return: {total_return:.2%}")
        print(f"   Average Win: ${avg_win:,.2f}")
        print(f"   Average Loss: ${avg_loss:,.2f}")
        
        print(f"\n📈 RISK METRICS:")
        print(f"   Volatility: {volatility:.4f}")
        print(f"   Sharpe Ratio: {sharpe_ratio:.2f}")
        print(f"   Max Drawdown: {self.max_drawdown:.2%}")
        
        print(f"\n⏱️  TIMING:")
        print(f"   Average Duration: {avg_duration:.1f} seconds")
        
        print(f"\n💵 BALANCE:")
        print(f"   Initial: ${self.initial_balance:,.2f}")
        print(f"   Final: ${self.current_balance:,.2f}")
        print(f"   Profit: ${self.current_balance - self.initial_balance:,.2f}")
        
        print(f"\n" + "="*60)

def main():
    import sys
    
    if len(sys.argv) != 2:
        print("Usage: python simple_backtester.py SYMBOL")
        print("Example: python simple_backtester.py DOGE_USDT")
        sys.exit(1)
    
    symbol = sys.argv[1].upper()
    
    # Validate symbol
    valid_symbols = ["DOGE_USDT", "PEPE_USDT", "SEI_USDT", "SHIB_USDT"]
    if symbol not in valid_symbols:
        print(f"❌ Invalid symbol: {symbol}")
        print(f"   Valid symbols: {', '.join(valid_symbols)}")
        sys.exit(1)
    
    # Run backtest
    backtester = SimpleBacktester(symbol)
    backtester.run_backtest()

if __name__ == "__main__":
    main()
