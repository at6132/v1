#!/usr/bin/env python3
"""
DOGE_USDT Market Data Collector
Single-symbol script for collecting live market data from MEXC public WebSocket endpoints
"""

import asyncio
import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
import websockets


# Configuration - Single symbol only
SYMBOL = "DOGE_USDT"
MAX_FILE_SIZE_MB = 200
ROLLOVER_INTERVAL_HOURS = 12
HEARTBEAT_INTERVAL = 30  # Send heartbeat every 30 seconds

# MEXC WebSocket endpoints (updated 2025-08-09)
WS_ENDPOINTS = {
    "depth_full": "wss://contract.mexc.com/edge",
    "depth_diff": "wss://contract.mexc.com/edge", 
    "trades": "wss://contract.mexc.com/edge",
    "ticker": "wss://contract.mexc.com/edge"
}

# MEXC stream names
STREAMS = {
    "depth_full": "push.depth.full",
    "depth_diff": "push.depth", 
    "trades": "push.deal",
    "ticker": "push.ticker"
}

class DOGEDataCollector:
    def __init__(self):
        self.base_dir = Path("data") / SYMBOL
        self.file_handles = {}
        self.last_rotation = {}
        self.order_book_versions = {SYMBOL: 0}  # Initialize with 0
        self.last_heartbeat = {}
        self.reseeding = False  # Track reseed state
        
        # Create directories
        for data_type in ["depth_full", "depth_diff", "trades", "ticker"]:
            (self.base_dir / data_type).mkdir(parents=True, exist_ok=True)
        
        # Setup logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)
        
    async def send_heartbeat(self, websocket, data_type: str):
        """Send heartbeat to keep connection alive"""
        try:
            current_time = time.time()
            last_heartbeat = self.last_heartbeat.get(data_type, 0)
            
            if current_time - last_heartbeat >= HEARTBEAT_INTERVAL:
                # MEXC uses ping/pong for heartbeat
                await websocket.ping()
                self.last_heartbeat[data_type] = current_time
                print(f"💓 Heartbeat sent for {data_type}")
                
        except Exception as e:
            self.logger.error(f"Error sending heartbeat for {data_type}: {e}")

    async def write_raw_json(self, data_type, message):
        """Write raw JSON to file immediately for sub-5ms performance"""
        try:
            # Get current timestamp for filename
            now = datetime.now()
            timestamp = now.strftime("%Y-%m-%d-%H-%M")
            date_str = now.strftime("%Y-%m-%d")
            
            # Create directory structure
            base_dir = Path("data") / "DOGE_USDT" / f"{data_type}_raw" / f"dt={date_str}"
            base_dir.mkdir(parents=True, exist_ok=True)
            
            # Write raw JSON immediately
            file_path = base_dir / f"{timestamp}.jsonl"
            with open(file_path, "a", encoding="utf-8") as f:
                f.write(message + "\n")
                
        except Exception as e:
            self.logger.error(f"Failed to write raw JSON for {data_type}: {e}")
    
    async def collect_depth_full(self):
        """Collect full order book snapshots"""
        uri = WS_ENDPOINTS["depth_full"]
        stream = STREAMS["depth_full"]
        reconnect_delay = 5  # Start with 5 seconds
        
        while True:
            try:
                async with websockets.connect(uri) as websocket:
                    print(f"🔌 Connected to depth_full WebSocket")
                    reconnect_delay = 5  # Reset delay on successful connection
                    
                    # Subscribe to depth full stream
                    subscribe_msg = {
                        "method": "sub.depth.full",
                        "param": {
                            "symbol": SYMBOL,
                            "limit": 20
                        }
                    }
                    await websocket.send(json.dumps(subscribe_msg))
                    print(f"📡 Subscribed to depth.full.{SYMBOL}")
                    
                    async for message in websocket:
                        try:
                            # Send heartbeat periodically
                            await self.send_heartbeat(websocket, "depth_full")
                            
                            # Write raw JSON to file immediately (sub-5ms)
                            await self.write_raw_json("depth_full", message)
                            
                            data = json.loads(message)
                            
                            # Check for subscription response first
                            if data.get("channel") == "rs.sub.depth.full":
                                print(f"✅ DEPTH_FULL: Subscription successful")
                                continue
                            elif data.get("channel") == "rs.error":
                                error_msg = data.get('data', 'Unknown error')
                                self.logger.error(f"DEPTH_FULL subscription failed: {error_msg}")
                                print(f"❌ DEPTH_FULL: Subscription failed: {error_msg}")
                                break  # Break to reconnect
                            
                            # MEXC sends depth data in push.depth.full channel for full snapshots
                            if data.get("channel") == "push.depth.full":
                                processed = self.process_depth_full(data)
                                if processed:
                                    await self._write_data("depth_full", processed)
                                    
                                    # Print update
                                    print(f"📊 DEPTH_FULL: v{processed['version']} | "
                                          f"Bids: {len(processed['bids'])} levels | "
                                          f"Asks: {len(processed['asks'])} levels | "
                                          f"Best bid: {processed['bids'][0][0] if processed['bids'] else 'N/A'} | "
                                          f"Best ask: {processed['asks'][0][0] if processed['asks'] else 'N/A'}")
                                    
                                else:
                                    print(f"⚠️  DEPTH_FULL: Processing failed")
                            elif data.get("channel") == "rs.sub.depth.full":
                                # Subscription confirmation - ignore
                                continue
                            else:
                                # Only log unknown channels occasionally to reduce spam
                                if not hasattr(self, '_unknown_channels'):
                                    self._unknown_channels = set()
                                
                                channel = data.get('channel', 'unknown')
                                if channel not in self._unknown_channels:
                                    self._unknown_channels.add(channel)
                                    print(f"ℹ️  DEPTH_FULL: New channel type: {channel}")
                                
                        except json.JSONDecodeError:
                            self.logger.warning(f"Invalid JSON in depth_full: {message}")
                            print(f"❌ DEPTH_FULL: Invalid JSON: {message}")
                        except Exception as e:
                            self.logger.error(f"Error processing depth_full: {e}")
                            print(f"❌ DEPTH_FULL: Error: {e}")
                            break  # Break to reconnect
                            
            except Exception as e:
                self.logger.error(f"WebSocket error in depth_full: {e}")
                print(f"❌ Connection lost for depth_full, reconnecting in {reconnect_delay}s...")
                await asyncio.sleep(reconnect_delay)
                # Cap the delay at 60 seconds
                reconnect_delay = min(reconnect_delay * 1.5, 60)
    
    async def collect_depth_diff(self):
        """Collect incremental order book updates"""
        uri = WS_ENDPOINTS["depth_diff"]
        stream = STREAMS["depth_diff"]
        reconnect_delay = 5  # Start with 5 seconds
        
        while True:
            try:
                async with websockets.connect(uri) as websocket:
                    print(f"🔌 Connected to depth_diff WebSocket")
                    reconnect_delay = 5  # Reset delay on successful connection
                    
                    # Subscribe to depth diff stream
                    subscribe_msg = {
                        "method": "sub.depth",
                        "param": {
                            "symbol": SYMBOL
                        }
                    }
                    await websocket.send(json.dumps(subscribe_msg))
                    print(f"📡 Subscribed to depth.{SYMBOL}")
                    
                    async for message in websocket:
                        try:
                            # Send heartbeat periodically
                            await self.send_heartbeat(websocket, "depth_diff")
                            
                            # Write raw JSON to file immediately (sub-5ms)
                            await self.write_raw_json("depth_diff", message)
                            
                            data = json.loads(message)
                            
                            # Check for subscription response first
                            if data.get("channel") == "rs.sub.depth":
                                print(f"✅ DEPTH_DIFF: Subscription successful")
                                continue
                            elif data.get("channel") == "rs.error":
                                error_msg = data.get('data', 'Unknown error')
                                self.logger.error(f"DEPTH_DIFF subscription failed: {error_msg}")
                                print(f"❌ DEPTH_DIFF: Subscription failed: {error_msg}")
                                break  # Break to reconnect
                            
                            # MEXC sends depth data in push.depth channel
                            if data.get("channel") == "push.depth":
                                # Skip diffs while reseeding
                                if self.reseeding:
                                    print(f"⏭️  Skipping diff while reseeding...")
                                    continue
                                
                                processed = self.process_depth_diff(data)
                                if processed:
                                    # Check if we need to reseed
                                    if processed.get("_reseed"):
                                        print(f"🔄 Requesting full depth snapshot for reseed...")
                                        await websocket.send(json.dumps({
                                            "method": "sub.depth.full",
                                            "param": {"symbol": SYMBOL, "limit": 20}
                                        }))
                                        self.order_book_versions[SYMBOL] = 0
                                        self.reseeding = True
                                        continue
                                    
                                    await self._write_data("depth_diff", processed)
                                    
                                    # Print update
                                    bid_changes = len(processed['bids_delta'])
                                    ask_changes = len(processed['asks_delta'])
                                    print(f"🔄 DEPTH_DIFF: v{processed['version']} | "
                                          f"Bid changes: {bid_changes} | "
                                          f"Ask changes: {ask_changes}")
                                    
                                else:
                                    print(f"⚠️  DEPTH_DIFF: Processing failed")
                            elif data.get("channel") == "rs.sub.depth":
                                # Subscription confirmation - ignore
                                continue
                            else:
                                # Only log unknown channels occasionally to reduce spam
                                if not hasattr(self, '_unknown_channels_diff'):
                                    self._unknown_channels_diff = set()
                                
                                channel = data.get('channel', 'unknown')
                                if channel not in self._unknown_channels_diff:
                                    self._unknown_channels_diff.add(channel)
                                    print(f"ℹ️  DEPTH_DIFF: New channel type: {channel}")
                                
                        except json.JSONDecodeError:
                            self.logger.warning(f"Invalid JSON in depth_diff: {message}")
                            print(f"❌ DEPTH_DIFF: Invalid JSON: {message}")
                        except Exception as e:
                            self.logger.error(f"Error processing depth_diff: {e}")
                            print(f"❌ DEPTH_DIFF: Error: {e}")
                            break  # Break to reconnect
                            
            except Exception as e:
                self.logger.error(f"WebSocket error in depth_diff: {e}")
                print(f"❌ Connection lost for depth_diff, reconnecting in {reconnect_delay}s...")
                await asyncio.sleep(reconnect_delay)
                # Cap the delay at 60 seconds
                reconnect_delay = min(reconnect_delay * 1.5, 60)
    
    async def collect_trades(self):
        """Collect trade data"""
        uri = WS_ENDPOINTS["trades"]
        stream = STREAMS["trades"]
        reconnect_delay = 5  # Start with 5 seconds
        
        while True:
            try:
                async with websockets.connect(uri) as websocket:
                    print(f"🔌 Connected to trades WebSocket")
                    reconnect_delay = 5  # Reset delay on successful connection
                    
                    # Subscribe to trades stream
                    subscribe_msg = {
                        "method": "sub.deal",
                        "param": {
                            "symbol": SYMBOL
                        }
                    }
                    await websocket.send(json.dumps(subscribe_msg))
                    print(f"📡 Subscribed to deal.{SYMBOL}")
                    
                    async for message in websocket:
                        try:
                            # Send heartbeat periodically
                            await self.send_heartbeat(websocket, "trades")
                            
                            # Write raw JSON to file immediately (sub-5ms)
                            await self.write_raw_json("trades", message)
                            
                            data = json.loads(message)
                            
                            # Check for subscription response first
                            if data.get("channel") == "rs.sub.deal":
                                print(f"✅ TRADES: Subscription successful")
                                continue
                            elif data.get("channel") == "rs.error":
                                error_msg = data.get('data', 'Unknown error')
                                self.logger.error(f"TRADES subscription failed: {error_msg}")
                                print(f"❌ TRADES: Subscription failed: {error_msg}")
                                break  # Break to reconnect
                            
                            # MEXC sends trade data in push.deal channel
                            if data.get("channel") == "push.deal":
                                processed = self.process_trades(data["data"])
                                if processed:
                                    await self._write_data("trades", processed)
                                    
                                    # Print update
                                    side_emoji = "🟢" if processed['side'] == 'buy' else "🔴"
                                    print(f"{side_emoji} TRADE: {processed['price']} | "
                                          f"Size: {processed['size']} | "
                                          f"Side: {processed['side'].upper()}")
                                    
                                else:
                                    print(f"⚠️  TRADES: Processing failed")
                            elif data.get("channel") == "rs.sub.deal":
                                # Subscription confirmation - ignore
                                continue
                            else:
                                # Only log unknown channels occasionally to reduce spam
                                if not hasattr(self, '_unknown_channels_trades'):
                                    self._unknown_channels_trades = set()
                                
                                channel = data.get('channel', 'unknown')
                                if channel not in self._unknown_channels_trades:
                                    self._unknown_channels_trades.add(channel)
                                    print(f"ℹ️  TRADES: New channel type: {channel}")
                                
                        except json.JSONDecodeError:
                            self.logger.warning(f"Invalid JSON in trades: {message}")
                            print(f"❌ TRADES: Invalid JSON: {message}")
                        except Exception as e:
                            self.logger.error(f"Error processing trades: {e}")
                            print(f"❌ TRADES: Error: {e}")
                            break  # Break to reconnect
                            
            except Exception as e:
                self.logger.error(f"WebSocket error in trades: {e}")
                print(f"❌ Connection lost for trades, reconnecting in {reconnect_delay}s...")
                await asyncio.sleep(reconnect_delay)
                # Cap the delay at 60 seconds
                reconnect_delay = min(reconnect_delay * 1.5, 60)
    
    async def collect_ticker(self):
        """Collect ticker data"""
        uri = WS_ENDPOINTS["ticker"]
        stream = STREAMS["ticker"]
        reconnect_delay = 5  # Start with 5 seconds
        
        while True:
            try:
                async with websockets.connect(uri) as websocket:
                    print(f"🔌 Connected to ticker WebSocket")
                    reconnect_delay = 5  # Reset delay on successful connection
                    
                    # Subscribe to ticker stream
                    subscribe_msg = {
                        "method": "sub.ticker",
                        "param": {
                            "symbol": SYMBOL
                        }
                    }
                    await websocket.send(json.dumps(subscribe_msg))
                    print(f"📡 Subscribed to ticker.{SYMBOL}")
                    
                    async for message in websocket:
                        try:
                            # Send heartbeat periodically
                            await self.send_heartbeat(websocket, "ticker")
                            
                            # Write raw JSON to file immediately (sub-5ms)
                            await self.write_raw_json("ticker", message)
                            
                            data = json.loads(message)
                            
                            # Check for subscription response first
                            if data.get("channel") == "rs.sub.ticker":
                                print(f"✅ TICKER: Subscription successful")
                                continue
                            elif data.get("channel") == "rs.error":
                                error_msg = data.get('data', 'Unknown error')
                                self.logger.error(f"TICKER subscription failed: {error_msg}")
                                print(f"❌ TICKER: Subscription failed: {error_msg}")
                                break  # Break to reconnect
                            
                            # MEXC sends ticker data in push.ticker channel
                            if data.get("channel") == "push.ticker":
                                processed = self.process_ticker(data["data"])
                                if processed:
                                    await self._write_data("ticker", processed)
                                    
                                    # Print update
                                    print(f"📈 TICKER: {processed['lastPrice']} | "
                                          f"Bid: {processed['bid1']} | "
                                          f"Ask: {processed['ask1']} | "
                                          f"24h Vol: {processed['volume24']:,.0f}")
                                    
                                else:
                                    print(f"⚠️  TICKER: Processing failed")
                            elif data.get("channel") == "rs.sub.ticker":
                                # Subscription confirmation - ignore
                                continue
                            else:
                                # Only log unknown channels occasionally to reduce spam
                                if not hasattr(self, '_unknown_channels_ticker'):
                                    self._unknown_channels_ticker = set()
                                
                                channel = data.get('channel', 'unknown')
                                if channel not in self._unknown_channels_ticker:
                                    self._unknown_channels_ticker.add(channel)
                                    print(f"ℹ️  TICKER: New channel type: {channel}")
                                
                        except json.JSONDecodeError:
                            self.logger.warning(f"Invalid JSON in ticker: {message}")
                            print(f"❌ TICKER: Invalid JSON: {message}")
                        except Exception as e:
                            self.logger.error(f"Error processing ticker: {e}")
                            print(f"❌ TICKER: Error: {e}")
                            break  # Break to reconnect
                            
            except Exception as e:
                self.logger.error(f"WebSocket error in ticker: {e}")
                print(f"❌ Connection lost for ticker, reconnecting in {reconnect_delay}s...")
                await asyncio.sleep(reconnect_delay)
                # Cap the delay at 60 seconds
                reconnect_delay = min(reconnect_delay * 1.5, 60)
    
    def process_depth_full(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Process full depth snapshot"""
        try:
            # Extract order book data from MEXC format
            # MEXC sends: [price, quantity, count] for each level
            # According to docs: [411.8, 10, 1] where 411.8 is price, 10 is quantity, 1 is count
            # Data is nested under 'data' field
            order_book = data.get("data", {})
            bids = [[float(level[0]), float(level[1])] for level in order_book.get("bids", [])]
            asks = [[float(level[0]), float(level[1])] for level in order_book.get("asks", [])]
            
            # Keep only top 20 levels
            bids = bids[:20]
            asks = asks[:20]
            
            processed = {
                "ts_exch_ms": int(data.get("ts", time.time() * 1000)),
                "ts_recv_ms": int(time.time() * 1000),
                "symbol": SYMBOL,
                "version": int(order_book.get("version", 0)),
                "bids": bids,
                "asks": asks
            }
            
            # Store version for gap detection
            self.order_book_versions[SYMBOL] = processed["version"]
            
            # Clear reseed flag when we get a full snapshot
            if self.reseeding:
                self.reseeding = False
                print(f"✅ Reseed complete - depth book restored to v{processed['version']}")
            
            return processed
            
        except Exception as e:
            self.logger.error(f"Error processing depth_full: {e}")
            return None
    
    def process_depth_diff(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Process depth diff update"""
        try:
            # Data is nested under 'data' field
            depth_data = data.get("data", {})
            current_version = int(depth_data.get("version", 0))
            last_version = self.order_book_versions.get(SYMBOL, 0)
            
            # Check for version gaps - only reseed if version goes backwards or stays the same
            # MEXC diffs are absolute upserts, so versions just need to be strictly increasing
            if current_version <= last_version and last_version != 0:
                # Version went backwards or stayed the same - need to reseed
                print(f"🔄 RESEED: Version regression v{last_version} -> v{current_version}")
                return {"_reseed": True}
            
            # Process bid/ask deltas
            bids_delta = []
            asks_delta = []
            
            # Extract delta information from MEXC format
            # MEXC sends: [price, quantity, count] for each level
            for bid in depth_data.get("bids", []):
                price, size = float(bid[0]), float(bid[1])
                if size > 0:
                    bids_delta.append([price, size, "set"])
                else:
                    bids_delta.append([price, 0.0, "delete"])
            
            for ask in depth_data.get("asks", []):
                price, size = float(ask[0]), float(ask[1])
                if size > 0:
                    asks_delta.append([price, size, "set"])
                else:
                    asks_delta.append([price, 0.0, "delete"])
            
            processed = {
                "ts_exch_ms": int(data.get("ts", time.time() * 1000)),
                "ts_recv_ms": int(time.time() * 1000),
                "symbol": SYMBOL,
                "version": current_version,
                "bids_delta": bids_delta,
                "asks_delta": asks_delta
            }
            
            # Update version
            self.order_book_versions[SYMBOL] = current_version
            
            return processed
            
        except Exception as e:
            self.logger.error(f"Error processing depth_diff: {e}")
            return None
    
    def process_trades(self, data: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Process trade data"""
        try:
            # MEXC sends trade data as a list of trades
            # Process the first trade in the list
            if not data or len(data) == 0:
                return None
                
            trade = data[0]  # Get the first trade
            
            # Extract trade information from MEXC format
            # MEXC sends: p=price, v=volume, T=direction (1=buy, 2=sell)
            side = "buy" if trade.get("T", 0) == 1 else "sell"
            
            processed = {
                "ts_exch_ms": int(trade.get("t", time.time() * 1000)),
                "ts_recv_ms": int(time.time() * 1000),
                "symbol": SYMBOL,
                "price": float(trade.get("p", 0)),
                "size": float(trade.get("v", 0)),
                "side": side,
                "is_liquidation": False,  # MEXC may not provide this
                "raw": trade  # Store original data
            }
            
            return processed
            
        except Exception as e:
            self.logger.error(f"Error processing trades: {e}")
            return None
    
    def process_ticker(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Process ticker data"""
        try:
            # Extract ticker information from MEXC format
            # MEXC sends: bid1, ask1, lastPrice, high24Price, low24Price, volume24, etc.
            processed = {
                "ts_exch_ms": int(data.get("timestamp", time.time() * 1000)),
                "ts_recv_ms": int(time.time() * 1000),
                "symbol": SYMBOL,
                "bid1": float(data.get("bid1", 0)),
                "ask1": float(data.get("ask1", 0)),
                "lastPrice": float(data.get("lastPrice", 0)),
                "fairPrice": float(data.get("fairPrice", 0)),
                "indexPrice": float(data.get("indexPrice", 0)),
                "fundingRate": float(data.get("fundingRate", 0)),
                "high24Price": float(data.get("high24Price", 0)),
                "low24Price": float(data.get("lower24Price", 0)),  # MEXC uses lower24Price
                "volume24": float(data.get("volume24", 0))
            }
            
            return processed
            
        except Exception as e:
            self.logger.error(f"Error processing ticker: {e}")
            return None
    
    async def _write_data(self, data_type: str, data: Dict[str, Any]):
        """Write processed data to compressed JSONL file"""
        try:
            current_date = datetime.now().strftime("%Y-%m-%d")
            file_path = self.base_dir / data_type / f"dt={current_date}"
            file_path.mkdir(parents=True, exist_ok=True)
            
            # Check if we need to rotate the file
            await self._check_file_rotation(data_type, file_path)
            
            # Get or create file handle
            if data_type not in self.file_handles:
                await self._rotate_file(data_type, file_path)
            
            # Write plain JSON line
            json_line = json.dumps(data) + "\n"
            self.file_handles[data_type].write(json_line)
            self.file_handles[data_type].flush()
            
        except Exception as e:
            self.logger.error(f"Error writing data: {e}")
    

    
    async def _check_file_rotation(self, data_type: str, file_path: Path):
        """Check if file needs rotation"""
        if data_type not in self.file_handles:
            return
        
        current_time = time.time()
        last_rot = self.last_rotation.get(data_type, 0)
        
        # Check time-based rotation
        if current_time - last_rot > ROLLOVER_INTERVAL_HOURS * 3600:
            await self._rotate_file(data_type, file_path)
            return
        
        # Check size-based rotation
        try:
            current_file = self.file_handles[data_type].name
            if os.path.exists(current_file) and os.path.getsize(current_file) > MAX_FILE_SIZE_MB * 1024 * 1024:
                await self._rotate_file(data_type, file_path)
        except Exception as e:
            self.logger.error(f"Error checking file size: {e}")
    
    async def _rotate_file(self, data_type: str, file_path: Path):
        """Rotate to a new file"""
        try:
            # Close existing file (streaming compressor)
            if data_type in self.file_handles:
                try:
                    self.file_handles[data_type].close()
                except Exception as e:
                    self.logger.error(f"Error closing file handle for {data_type}: {e}")
            
            # Create new filename
            current_time = datetime.now()
            filename = f"{current_time.strftime('%Y-%m-%d')}-{current_time.hour:02d}-{current_time.minute:02d}.jsonl"
            file_path = file_path / filename
            
            # Create plain text file (no compression)
            file_handle = open(file_path, 'w', encoding='utf-8')
            self.file_handles[data_type] = file_handle
            
            self.last_rotation[data_type] = time.time()  # Store as timestamp
            self.logger.info(f"Rotated {data_type} file to {file_path}")
            print(f"📁 File rotated: {data_type} -> {filename}")
            
        except Exception as e:
            self.logger.error(f"Error rotating file: {e}")
    
    async def run(self):
        """Run all data collection tasks concurrently"""
        print(f"🚀 Starting DOGE_USDT data collection...")
        print(f"📁 Data will be saved to: {self.base_dir}")
        print(f"🔌 Connecting to MEXC WebSocket endpoints...")
        print(f"💓 Heartbeat interval: {HEARTBEAT_INTERVAL}s")
        print(f"📊 Collecting: depth_full, depth_diff, trades, ticker")
        print("=" * 60)
        
        tasks = [
            self.collect_depth_full(),
            self.collect_depth_diff(),
            self.collect_trades(),
            self.collect_ticker()
        ]
        
        try:
            await asyncio.gather(*tasks)
        except KeyboardInterrupt:
            print("\n🛑 Shutting down...")
            self.logger.info("Shutting down...")
        finally:
            # Close all file handles (streaming compressors need to be closed properly)
            for handle in self.file_handles.values():
                try:
                    handle.close()
                except Exception as e:
                    self.logger.error(f"Error closing file handle: {e}")
            print("✅ All connections closed")

if __name__ == "__main__":
    collector = DOGEDataCollector()
    asyncio.run(collector.run())
