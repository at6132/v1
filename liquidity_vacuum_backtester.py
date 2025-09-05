#!/usr/bin/env python3
"""
Liquidity Vacuum Detection Strategy Backtester
==============================================

A sophisticated backtester for the Liquidity Vacuum Detection strategy that exploits
temporary liquidity imbalances during momentum shifts.

Key Features:
- Microstructure Imbalance Score (MIS) calculation
- Sweep detection algorithm
- Liquidity refill pattern recognition
- 1500ms delay compensation
- Dynamic position sizing
- Adaptive risk management
- Comprehensive performance metrics

Author: ATQ Ventures
Date: 2025-01-04
"""

import json
import time
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, NamedTuple
from dataclasses import dataclass
from enum import Enum
import asyncio
import logging
from collections import deque
import math
import statistics

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class SignalType(Enum):
    BUY_STRONG = "BUY_STRONG"
    BUY_MODERATE = "BUY_MODERATE"
    SELL_STRONG = "SELL_STRONG"
    SELL_MODERATE = "SELL_MODERATE"

class OrderSide(Enum):
    BUY = "buy"
    SELL = "sell"

@dataclass
class OrderBookLevel:
    price: float
    size: float
    timestamp: int

@dataclass
class Trade:
    price: float
    size: float
    side: str
    timestamp: int
    is_sweep: bool = False
    sweep_score: float = 0.0

@dataclass
class OrderBook:
    bids: List[OrderBookLevel]
    asks: List[OrderBookLevel]
    timestamp: int
    mid_price: float = 0.0
    
    def __post_init__(self):
        if self.bids and self.asks:
            self.mid_price = (self.bids[0].price + self.asks[0].price) / 2

@dataclass
class Position:
    side: OrderSide
    entry_price: float
    size: float
    entry_time: int
    stop_loss: float
    take_profit: float
    signal_strength: str
    mis_score: float
    sweep_score: float

@dataclass
class TradeResult:
    side: OrderSide
    entry_price: float
    exit_price: float
    size: float
    pnl: float
    pnl_pct: float
    entry_time: int
    exit_time: int
    duration_ms: int
    exit_reason: str
    signal_strength: str
    mis_score: float
    sweep_score: float

class LiquidityVacuumBacktester:
    """
    Advanced backtester for Liquidity Vacuum Detection strategy
    """
    
    def __init__(self, 
                 data_dir: str = "data",
                 symbol: str = "DOGE_USDT",
                 initial_balance: float = 10000.0,
                 delay_ms: int = 1500,
                 max_positions: int = 3):
        
        self.data_dir = Path(data_dir)
        self.symbol = symbol
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        self.delay_ms = delay_ms
        self.max_positions = max_positions
        
        # Strategy parameters
        self.min_sweep_size = 5000
        self.sweep_threshold_strong = 5.0
        self.sweep_threshold_moderate = 3.0
        self.mis_threshold_strong = 0.6
        self.mis_threshold_moderate = 0.4
        self.refill_threshold_strong = 0.3
        self.refill_threshold_moderate = 0.2
        
        # Risk management
        self.base_position_size = 0.02  # 2% of balance
        self.max_position_size = 0.05   # 5% max
        self.stop_loss_base = 0.001     # 0.1% base stop
        self.take_profit_base = 0.001   # 0.1% base target
        self.max_hold_time = 300000     # 5 minutes in ms
        
        # Data storage
        self.order_books: deque = deque(maxlen=1000)
        self.trades: deque = deque(maxlen=1000)
        self.positions: List[Position] = []
        self.trade_results: List[TradeResult] = []
        
        # Performance tracking
        self.total_trades = 0
        self.winning_trades = 0
        self.losing_trades = 0
        self.total_pnl = 0.0
        self.max_drawdown = 0.0
        self.peak_balance = initial_balance
        
        # Volatility tracking
        self.price_history: deque = deque(maxlen=100)
        self.volatility_window = 20
        
        logger.info(f"Initialized backtester for {symbol} with ${initial_balance:,.2f}")

    def calculate_mis(self, order_book: OrderBook, trades_window: List[Trade]) -> float:
        """
        Calculate Microstructure Imbalance Score (MIS)
        """
        try:
            if not order_book.bids or not order_book.asks:
                return 0.0
            
            # Analyze order book shape asymmetry (top 10 levels)
            bid_depth_weighted = sum([level.price * level.size for level in order_book.bids[:10]])
            ask_depth_weighted = sum([level.price * level.size for level in order_book.asks[:10]])
            
            if bid_depth_weighted + ask_depth_weighted == 0:
                return 0.0
                
            bid_pressure = bid_depth_weighted / (bid_depth_weighted + ask_depth_weighted)
            
            # Weighted order book imbalance (top 5 levels)
            total_bid_size = sum([level.size for level in order_book.bids[:5]])
            total_ask_size = sum([level.size for level in order_book.asks[:5]])
            
            if total_bid_size + total_ask_size == 0:
                book_imbalance = 0.0
            else:
                book_imbalance = (total_bid_size - total_ask_size) / (total_bid_size + total_ask_size)
            
            # Trade flow imbalance (last 50 trades)
            if not trades_window:
                flow_imbalance = 0.0
            else:
                buy_volume = sum([t.size for t in trades_window if t.side == 'buy'])
                sell_volume = sum([t.size for t in trades_window if t.side == 'sell'])
                
                if buy_volume + sell_volume == 0:
                    flow_imbalance = 0.0
                else:
                    flow_imbalance = (buy_volume - sell_volume) / (buy_volume + sell_volume)
            
            # Weighted combination
            mis = bid_pressure * 0.3 + book_imbalance * 0.3 + flow_imbalance * 0.4
            return mis
            
        except Exception as e:
            logger.error(f"Error calculating MIS: {e}")
            return 0.0

    def detect_sweep(self, trade: Trade, order_book_before: OrderBook, order_book_after: OrderBook) -> Tuple[bool, float]:
        """
        Detect if a trade was a sweep that consumed multiple price levels
        """
        try:
            if trade.size < self.min_sweep_size:
                return False, 0.0
            
            # Calculate levels consumed
            if trade.side == 'buy':
                levels_consumed = self._count_consumed_levels(
                    order_book_before.asks, 
                    order_book_after.asks,
                    trade.price
                )
            else:
                levels_consumed = self._count_consumed_levels(
                    order_book_before.bids,
                    order_book_after.bids,
                    trade.price
                )
            
            # Calculate average trade size for normalization
            if len(self.trades) > 0:
                avg_trade_size = statistics.mean([t.size for t in list(self.trades)[-100:]])
            else:
                avg_trade_size = trade.size
            
            # Sweep score based on size and levels consumed
            sweep_score = (trade.size / avg_trade_size) * levels_consumed
            
            return sweep_score > 2.0, sweep_score
            
        except Exception as e:
            logger.error(f"Error detecting sweep: {e}")
            return False, 0.0

    def _count_consumed_levels(self, levels_before: List[OrderBookLevel], 
                              levels_after: List[OrderBookLevel], 
                              trade_price: float) -> int:
        """Count how many price levels were consumed by the trade"""
        try:
            if not levels_before or not levels_after:
                return 0
            
            # Find levels that existed before but not after
            before_prices = {level.price for level in levels_before}
            after_prices = {level.price for level in levels_after}
            
            consumed_levels = before_prices - after_prices
            
            # Count levels consumed at or better than trade price
            if levels_before[0].price <= levels_after[0].price:  # For asks
                consumed_at_price = sum(1 for price in consumed_levels if price <= trade_price)
            else:  # For bids
                consumed_at_price = sum(1 for price in consumed_levels if price >= trade_price)
            
            return consumed_at_price
            
        except Exception as e:
            logger.error(f"Error counting consumed levels: {e}")
            return 0

    def analyze_refill_pattern(self, order_book_snapshots: List[OrderBook], sweep_time: int) -> float:
        """
        Analyze liquidity refill pattern after a sweep
        """
        try:
            if len(order_book_snapshots) < 2:
                return 0.0
            
            refill_speeds = []
            sweep_snapshot = None
            
            # Find the snapshot closest to sweep time
            for snapshot in order_book_snapshots:
                if abs(snapshot.timestamp - sweep_time) < 1000:  # Within 1 second
                    sweep_snapshot = snapshot
                    break
            
            if not sweep_snapshot:
                return 0.0
            
            # Analyze refill over next 10 snapshots
            for i, snapshot in enumerate(order_book_snapshots[1:11], 1):
                time_delta = (snapshot.timestamp - sweep_snapshot.timestamp) / 1000.0  # Convert to seconds
                if time_delta <= 0:
                    continue
                
                # Measure refill speed at different distances from mid
                for distance_bps in [5, 10, 20]:  # 0.05%, 0.1%, 0.2% from mid
                    liquidity_before = self._get_liquidity_at_distance(sweep_snapshot, distance_bps)
                    liquidity_after = self._get_liquidity_at_distance(snapshot, distance_bps)
                    
                    if liquidity_before > 0:
                        refill_speed = (liquidity_after - liquidity_before) / time_delta
                        refill_speeds.append(refill_speed)
            
            if not refill_speeds:
                return 0.0
            
            # Calculate asymmetry in refill speeds
            return self._calculate_refill_asymmetry(refill_speeds)
            
        except Exception as e:
            logger.error(f"Error analyzing refill pattern: {e}")
            return 0.0

    def _get_liquidity_at_distance(self, order_book: OrderBook, distance_bps: float) -> float:
        """Get liquidity at a specific distance from mid price"""
        try:
            if not order_book.bids or not order_book.asks:
                return 0.0
            
            mid = order_book.mid_price
            distance = mid * distance_bps / 10000  # Convert bps to decimal
            
            # For bids, look below mid
            bid_liquidity = sum(level.size for level in order_book.bids 
                              if level.price >= mid - distance)
            
            # For asks, look above mid
            ask_liquidity = sum(level.size for level in order_book.asks 
                              if level.price <= mid + distance)
            
            return bid_liquidity + ask_liquidity
            
        except Exception as e:
            logger.error(f"Error getting liquidity at distance: {e}")
            return 0.0

    def _calculate_refill_asymmetry(self, refill_speeds: List[float]) -> float:
        """Calculate asymmetry in refill speeds"""
        try:
            if not refill_speeds:
                return 0.0
            
            # Simple asymmetry measure: difference between positive and negative refill speeds
            positive_speeds = [s for s in refill_speeds if s > 0]
            negative_speeds = [s for s in refill_speeds if s < 0]
            
            if not positive_speeds and not negative_speeds:
                return 0.0
            
            avg_positive = statistics.mean(positive_speeds) if positive_speeds else 0
            avg_negative = abs(statistics.mean(negative_speeds)) if negative_speeds else 0
            
            if avg_positive + avg_negative == 0:
                return 0.0
            
            asymmetry = (avg_positive - avg_negative) / (avg_positive + avg_negative)
            return asymmetry
            
        except Exception as e:
            logger.error(f"Error calculating refill asymmetry: {e}")
            return 0.0

    def generate_signal(self, current_order_book: OrderBook, recent_trades: List[Trade]) -> Optional[SignalType]:
        """
        Generate trading signal based on current market state
        """
        try:
            # Calculate MIS
            mis = self.calculate_mis(current_order_book, recent_trades)
            
            # Check for recent sweep
            if len(self.trades) < 2 or len(self.order_books) < 2:
                return None
            
            last_trade = self.trades[-1]
            prev_order_book = self.order_books[-2]
            
            sweep_detected, sweep_score = self.detect_sweep(
                last_trade, prev_order_book, current_order_book
            )
            
            if not sweep_detected:
                return None
            
            # Analyze post-sweep refill
            refill_asymmetry = self.analyze_refill_pattern(
                list(self.order_books)[-10:],  # Last 10 snapshots
                last_trade.timestamp
            )
            
            # Entry conditions
            if (sweep_score > self.sweep_threshold_strong and 
                abs(mis) > self.mis_threshold_strong and 
                abs(refill_asymmetry) > self.refill_threshold_strong):
                
                # Strong signal
                if mis > 0 and refill_asymmetry > 0:
                    return SignalType.BUY_STRONG
                elif mis < 0 and refill_asymmetry < 0:
                    return SignalType.SELL_STRONG
            
            elif (sweep_score > self.sweep_threshold_moderate and 
                  abs(mis) > self.mis_threshold_moderate and 
                  abs(refill_asymmetry) > self.refill_threshold_moderate):
                
                # Moderate signal
                if mis > 0 and refill_asymmetry > 0:
                    return SignalType.BUY_MODERATE
                elif mis < 0 and refill_asymmetry < 0:
                    return SignalType.SELL_MODERATE
            
            return None
            
        except Exception as e:
            logger.error(f"Error generating signal: {e}")
            return None

    def calculate_entry_price(self, signal: SignalType, current_mid: float, recent_volatility: float) -> float:
        """
        Calculate entry price with 1500ms delay compensation
        """
        try:
            # Estimate price drift during delay
            expected_drift = recent_volatility * math.sqrt(self.delay_ms / 1000.0) * 0.5
            
            if signal in [SignalType.BUY_STRONG, SignalType.BUY_MODERATE]:
                # For buys, place limit order above expected arrival price
                entry_price = current_mid * (1 + expected_drift + 0.0002)  # +2bps buffer
            else:
                # For sells, place limit order below expected arrival price
                entry_price = current_mid * (1 - expected_drift - 0.0002)  # -2bps buffer
            
            return entry_price
            
        except Exception as e:
            logger.error(f"Error calculating entry price: {e}")
            return current_mid

    def calculate_position_size(self, signal_strength: str, recent_win_rate: float) -> float:
        """
        Calculate position size using Kelly Criterion
        """
        try:
            base_size = self.current_balance * self.base_position_size
            
            # Adjust based on signal strength
            if 'STRONG' in signal_strength:
                size_multiplier = 2.0
            else:
                size_multiplier = 1.0
            
            # Kelly Criterion adjustment
            if recent_win_rate > 0.55:
                kelly_multiplier = (recent_win_rate - 0.5) * 4  # Max 1.2x at 80% win rate
                size_multiplier *= min(1.2, 1 + kelly_multiplier)
            
            position_size = base_size * size_multiplier
            return min(position_size, self.current_balance * self.max_position_size)
            
        except Exception as e:
            logger.error(f"Error calculating position size: {e}")
            return self.current_balance * self.base_position_size

    def calculate_stop_loss(self, entry_price: float, current_volatility: float, mis_score: float) -> float:
        """
        Calculate adaptive stop loss
        """
        try:
            # Base stop at 0.1%
            base_stop = self.stop_loss_base
            
            # Widen for high volatility
            volatility_adjustment = current_volatility * 2
            
            # Tighten for weak signals
            signal_adjustment = max(0.0005, self.stop_loss_base * (1 - abs(mis_score)))
            
            stop_distance = base_stop + volatility_adjustment + signal_adjustment
            return entry_price * (1 - stop_distance)
            
        except Exception as e:
            logger.error(f"Error calculating stop loss: {e}")
            return entry_price * 0.999

    def calculate_take_profit(self, entry_price: float, sweep_score: float, refill_asymmetry: float) -> float:
        """
        Calculate momentum-based take profit
        """
        try:
            # Minimum target must cover fees + profit
            min_target = self.take_profit_base
            
            # Scale target with signal strength
            signal_based_target = min_target * (1 + sweep_score / 10)
            
            # Extend target if refill pattern is strongly asymmetric
            if abs(refill_asymmetry) > 0.5:
                signal_based_target *= 1.5
            
            return entry_price * (1 + signal_based_target)
            
        except Exception as e:
            logger.error(f"Error calculating take profit: {e}")
            return entry_price * 1.001

    def update_volatility(self, current_price: float):
        """Update volatility calculation"""
        self.price_history.append(current_price)
        
        if len(self.price_history) >= self.volatility_window:
            prices = list(self.price_history)
            returns = [prices[i] / prices[i-1] - 1 for i in range(1, len(prices))]
            self.current_volatility = statistics.stdev(returns) if len(returns) > 1 else 0.0
        else:
            self.current_volatility = 0.0

    def process_market_data(self, order_book_data: dict, trades_data: dict):
        """
        Process incoming market data and generate signals
        """
        try:
            # Parse order book data
            if order_book_data.get("channel") == "rs.depth.full":
                order_book = self._parse_order_book(order_book_data)
                if order_book:
                    self.order_books.append(order_book)
                    self.update_volatility(order_book.mid_price)
            
            # Parse trades data
            if trades_data.get("channel") == "rs.deal":
                trades = self._parse_trades(trades_data)
                for trade in trades:
                    self.trades.append(trade)
            
            # Generate signals if we have enough data
            if len(self.order_books) >= 10 and len(self.trades) >= 10:
                recent_trades = list(self.trades)[-50:]  # Last 50 trades
                signal = self.generate_signal(self.order_books[-1], recent_trades)
                
                if signal and len(self.positions) < self.max_positions:
                    self._execute_signal(signal, recent_trades)
            
            # Update existing positions
            self._update_positions()
            
        except Exception as e:
            logger.error(f"Error processing market data: {e}")

    def _parse_order_book(self, data: dict) -> Optional[OrderBook]:
        """Parse order book data from MEXC format"""
        try:
            if "data" not in data:
                return None
            
            book_data = data["data"]
            timestamp = int(data.get("ts", time.time() * 1000))
            
            bids = []
            asks = []
            
            # Parse bids
            if "b" in book_data:
                for level in book_data["b"]:
                    bids.append(OrderBookLevel(
                        price=float(level[0]),
                        size=float(level[1]),
                        timestamp=timestamp
                    ))
            
            # Parse asks
            if "a" in book_data:
                for level in book_data["a"]:
                    asks.append(OrderBookLevel(
                        price=float(level[0]),
                        size=float(level[1]),
                        timestamp=timestamp
                    ))
            
            return OrderBook(bids=bids, asks=asks, timestamp=timestamp)
            
        except Exception as e:
            logger.error(f"Error parsing order book: {e}")
            return None

    def _parse_trades(self, data: dict) -> List[Trade]:
        """Parse trades data from MEXC format"""
        try:
            trades = []
            if "data" not in data:
                return trades
            
            trades_data = data["data"]
            timestamp = int(data.get("ts", time.time() * 1000))
            
            for trade_data in trades_data:
                side = "buy" if trade_data.get("T", 0) == 1 else "sell"
                
                trade = Trade(
                    price=float(trade_data.get("p", 0)),
                    size=float(trade_data.get("v", 0)),
                    side=side,
                    timestamp=timestamp
                )
                trades.append(trade)
            
            return trades
            
        except Exception as e:
            logger.error(f"Error parsing trades: {e}")
            return []

    def _execute_signal(self, signal: SignalType, recent_trades: List[Trade]):
        """Execute a trading signal"""
        try:
            current_order_book = self.order_books[-1]
            current_mid = current_order_book.mid_price
            
            # Calculate entry price with delay compensation
            entry_price = self.calculate_entry_price(signal, current_mid, self.current_volatility)
            
            # Calculate position size
            recent_win_rate = self.winning_trades / max(1, self.total_trades)
            position_size = self.calculate_position_size(signal.value, recent_win_rate)
            
            # Calculate stop loss and take profit
            mis = self.calculate_mis(current_order_book, recent_trades)
            stop_loss = self.calculate_stop_loss(entry_price, self.current_volatility, mis)
            take_profit = self.calculate_take_profit(entry_price, 5.0, 0.3)  # Default values
            
            # Create position
            side = OrderSide.BUY if "BUY" in signal.value else OrderSide.SELL
            position = Position(
                side=side,
                entry_price=entry_price,
                size=position_size,
                entry_time=current_order_book.timestamp,
                stop_loss=stop_loss,
                take_profit=take_profit,
                signal_strength=signal.value,
                mis_score=mis,
                sweep_score=5.0  # Default for now
            )
            
            self.positions.append(position)
            logger.info(f"Opened {side.value} position at {entry_price:.6f} with size {position_size:.2f}")
            
        except Exception as e:
            logger.error(f"Error executing signal: {e}")

    def _update_positions(self):
        """Update existing positions and check for exits"""
        try:
            if not self.positions or not self.order_books:
                return
            
            current_order_book = self.order_books[-1]
            current_mid = current_order_book.mid_price
            current_time = current_order_book.timestamp
            
            positions_to_close = []
            
            for i, position in enumerate(self.positions):
                # Check stop loss
                if position.side == OrderSide.BUY and current_mid <= position.stop_loss:
                    positions_to_close.append((i, "stop_loss"))
                elif position.side == OrderSide.SELL and current_mid >= position.stop_loss:
                    positions_to_close.append((i, "stop_loss"))
                
                # Check take profit
                elif position.side == OrderSide.BUY and current_mid >= position.take_profit:
                    positions_to_close.append((i, "take_profit"))
                elif position.side == OrderSide.SELL and current_mid <= position.take_profit:
                    positions_to_close.append((i, "take_profit"))
                
                # Check time-based exit
                elif current_time - position.entry_time > self.max_hold_time:
                    positions_to_close.append((i, "time_exit"))
            
            # Close positions (in reverse order to maintain indices)
            for i, exit_reason in reversed(positions_to_close):
                self._close_position(i, exit_reason, current_mid, current_time)
                
        except Exception as e:
            logger.error(f"Error updating positions: {e}")

    def _close_position(self, position_index: int, exit_reason: str, exit_price: float, exit_time: int):
        """Close a position and record the result"""
        try:
            position = self.positions.pop(position_index)
            
            # Calculate PnL
            if position.side == OrderSide.BUY:
                pnl_pct = (exit_price - position.entry_price) / position.entry_price
            else:
                pnl_pct = (position.entry_price - exit_price) / position.entry_price
            
            pnl = position.size * pnl_pct
            duration_ms = exit_time - position.entry_time
            
            # Create trade result
            trade_result = TradeResult(
                side=position.side,
                entry_price=position.entry_price,
                exit_price=exit_price,
                size=position.size,
                pnl=pnl,
                pnl_pct=pnl_pct,
                entry_time=position.entry_time,
                exit_time=exit_time,
                duration_ms=duration_ms,
                exit_reason=exit_reason,
                signal_strength=position.signal_strength,
                mis_score=position.mis_score,
                sweep_score=position.sweep_score
            )
            
            self.trade_results.append(trade_result)
            
            # Update balance and statistics
            self.current_balance += pnl
            self.total_trades += 1
            self.total_pnl += pnl
            
            if pnl > 0:
                self.winning_trades += 1
            else:
                self.losing_trades += 1
            
            # Update drawdown
            if self.current_balance > self.peak_balance:
                self.peak_balance = self.current_balance
            else:
                drawdown = (self.peak_balance - self.current_balance) / self.peak_balance
                self.max_drawdown = max(self.max_drawdown, drawdown)
            
            logger.info(f"Closed {position.side.value} position: {pnl_pct:.4f}% PnL, {exit_reason}")
            
        except Exception as e:
            logger.error(f"Error closing position: {e}")

    def get_performance_metrics(self) -> Dict:
        """Calculate comprehensive performance metrics"""
        try:
            if not self.trade_results:
                return {"error": "No trades completed"}
            
            # Basic metrics
            total_trades = len(self.trade_results)
            winning_trades = sum(1 for t in self.trade_results if t.pnl > 0)
            losing_trades = total_trades - winning_trades
            
            win_rate = winning_trades / total_trades if total_trades > 0 else 0
            
            # PnL metrics
            total_pnl = sum(t.pnl for t in self.trade_results)
            avg_win = statistics.mean([t.pnl for t in self.trade_results if t.pnl > 0]) if winning_trades > 0 else 0
            avg_loss = statistics.mean([t.pnl for t in self.trade_results if t.pnl < 0]) if losing_trades > 0 else 0
            
            # Risk metrics
            returns = [t.pnl_pct for t in self.trade_results]
            volatility = statistics.stdev(returns) if len(returns) > 1 else 0
            sharpe_ratio = (statistics.mean(returns) / volatility) if volatility > 0 else 0
            
            # Time metrics
            avg_duration = statistics.mean([t.duration_ms for t in self.trade_results]) / 1000  # Convert to seconds
            
            # Profit factor
            gross_profit = sum(t.pnl for t in self.trade_results if t.pnl > 0)
            gross_loss = abs(sum(t.pnl for t in self.trade_results if t.pnl < 0))
            profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
            
            return {
                "total_trades": total_trades,
                "winning_trades": winning_trades,
                "losing_trades": losing_trades,
                "win_rate": win_rate,
                "total_pnl": total_pnl,
                "total_pnl_pct": (self.current_balance - self.initial_balance) / self.initial_balance,
                "avg_win": avg_win,
                "avg_loss": avg_loss,
                "avg_win_pct": statistics.mean([t.pnl_pct for t in self.trade_results if t.pnl > 0]) if winning_trades > 0 else 0,
                "avg_loss_pct": statistics.mean([t.pnl_pct for t in self.trade_results if t.pnl < 0]) if losing_trades > 0 else 0,
                "volatility": volatility,
                "sharpe_ratio": sharpe_ratio,
                "max_drawdown": self.max_drawdown,
                "profit_factor": profit_factor,
                "avg_duration_seconds": avg_duration,
                "current_balance": self.current_balance,
                "initial_balance": self.initial_balance
            }
            
        except Exception as e:
            logger.error(f"Error calculating performance metrics: {e}")
            return {"error": str(e)}

    def run_backtest(self, start_date: str, end_date: str):
        """
        Run the backtest on historical data
        """
        try:
            logger.info(f"Starting backtest from {start_date} to {end_date}")
            
            # Load data files
            data_files = self._load_data_files(start_date, end_date)
            
            if not data_files:
                logger.error("No data files found for the specified date range")
                return
            
            # Process data chronologically
            for file_path in data_files:
                logger.info(f"Processing {file_path}")
                self._process_data_file(file_path)
            
            # Generate final report
            metrics = self.get_performance_metrics()
            self._print_performance_report(metrics)
            
        except Exception as e:
            logger.error(f"Error running backtest: {e}")

    def _load_data_files(self, start_date: str, end_date: str) -> List[Path]:
        """Load data files for the specified date range"""
        try:
            files = []
            start_dt = datetime.strptime(start_date, "%Y-%m-%d")
            end_dt = datetime.strptime(end_date, "%Y-%m-%d")
            
            # Look for data files in the data directory
            for data_type in ["depth_full", "depth_diff", "trades", "ticker"]:
                data_dir = self.data_dir / self.symbol / data_type
                if data_dir.exists():
                    for date_dir in data_dir.iterdir():
                        if date_dir.is_dir() and date_dir.name.startswith("dt="):
                            date_str = date_dir.name[3:]  # Remove "dt=" prefix
                            try:
                                file_date = datetime.strptime(date_str, "%Y-%m-%d")
                                if start_dt <= file_date <= end_dt:
                                    for file_path in date_dir.glob("*.jsonl"):
                                        files.append(file_path)
                            except ValueError:
                                continue
            
            return sorted(files)
            
        except Exception as e:
            logger.error(f"Error loading data files: {e}")
            return []

    def _process_data_file(self, file_path: Path):
        """Process a single data file"""
        try:
            with open(file_path, 'r') as f:
                for line in f:
                    try:
                        data = json.loads(line.strip())
                        self.process_market_data(data, data)
                    except json.JSONDecodeError:
                        continue
                    except Exception as e:
                        logger.error(f"Error processing line: {e}")
                        continue
                        
        except Exception as e:
            logger.error(f"Error processing file {file_path}: {e}")

    def _print_performance_report(self, metrics: Dict):
        """Print comprehensive performance report"""
        print("\n" + "="*80)
        print("LIQUIDITY VACUUM DETECTION STRATEGY - BACKTEST RESULTS")
        print("="*80)
        
        print(f"\n📊 TRADE STATISTICS:")
        print(f"   Total Trades: {metrics.get('total_trades', 0)}")
        print(f"   Winning Trades: {metrics.get('winning_trades', 0)}")
        print(f"   Losing Trades: {metrics.get('losing_trades', 0)}")
        print(f"   Win Rate: {metrics.get('win_rate', 0):.2%}")
        
        print(f"\n💰 P&L ANALYSIS:")
        print(f"   Total PnL: ${metrics.get('total_pnl', 0):,.2f}")
        print(f"   Total Return: {metrics.get('total_pnl_pct', 0):.2%}")
        print(f"   Average Win: ${metrics.get('avg_win', 0):,.2f} ({metrics.get('avg_win_pct', 0):.2%})")
        print(f"   Average Loss: ${metrics.get('avg_loss', 0):,.2f} ({metrics.get('avg_loss_pct', 0):.2%})")
        
        print(f"\n📈 RISK METRICS:")
        print(f"   Volatility: {metrics.get('volatility', 0):.4f}")
        print(f"   Sharpe Ratio: {metrics.get('sharpe_ratio', 0):.2f}")
        print(f"   Max Drawdown: {metrics.get('max_drawdown', 0):.2%}")
        print(f"   Profit Factor: {metrics.get('profit_factor', 0):.2f}")
        
        print(f"\n⏱️  TIMING:")
        print(f"   Average Duration: {metrics.get('avg_duration_seconds', 0):.1f} seconds")
        
        print(f"\n💵 BALANCE:")
        print(f"   Initial Balance: ${metrics.get('initial_balance', 0):,.2f}")
        print(f"   Final Balance: ${metrics.get('current_balance', 0):,.2f}")
        
        print("\n" + "="*80)

# Example usage
if __name__ == "__main__":
    # Initialize backtester
    backtester = LiquidityVacuumBacktester(
        data_dir="data",
        symbol="DOGE_USDT",
        initial_balance=10000.0,
        delay_ms=1500,
        max_positions=3
    )
    
    # Run backtest
    backtester.run_backtest("2025-01-01", "2025-01-04")
