import aiohttp, asyncio, sqlite3, logging
import pandas as pd
from datetime import datetime
from dataclasses import asdict
from typing import List
from models import Candle
from config import Config
from loguru import logger

class UpbitDataPipeline:
    def __init__(self):
        self.base_url = "https://api.upbit.com/v1"
        self.session = None
        self.db_conn = sqlite3.connect(Config.DB_PATH, check_same_thread=False)
        self._init_database()

    def _init_database(self):
        cursor = self.db_conn.cursor()
        # 15분봉 OHLCV 적제 테이블
        cursor.execute(
        """
            CREATE TABLE IF NOT EXISTS candles_15m (
                timestamp INTEGER PRIMARY KEY,
                market TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL
            )
        """
        )
        # 1일봉 OHLCV 적제 테이블
        cursor.execute(
        """
            CREATE TABLE IF NOT EXISTS candles_1d (
                timestamp INTEGER PRIMARY KEY,
                market TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL
            )
        """
        )
        # upbit-binance간 김치프리미엄 적제 테이블
        cursor.execute(
        """
            CREATE TABLE IF NOT EXISTS kimchi_premium (
                timestamp INTEGER PRIMARY KEY,
                upbit_price REAL, binance_price REAL, premium_rate REAL
            )
        """
        )
        self.db_conn.commit()

    async def __aenter__(self):
        # self.session = aiohttp.ClientSession()
        self.session = aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(ssl=Config.SSL_CONTEXT)
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def fetch_candles(self, market="KRW-USDT", interval="15", count=200) -> List[Candle]:
        if interval == "15":
            endpoint = f"{self.base_url}/candles/minutes/15"
        elif interval == "1440":
            endpoint = f"{self.base_url}/candles/days"
        else:
            raise ValueError(f"Invalid interval: {interval}")

        params = {"market": market, "count": min(count, 200)}

        async with self.session.get(endpoint, params=params) as resp:
            if resp.status != 200:
                logger.error(f"Failed to fetch candles: {resp.status}")
                return []
            data = await resp.json()
            candles = [
                Candle(
                    timestamp=datetime.fromisoformat(item['candle_date_time_kst'].replace('+09:00', '')),
                    open=float(item['opening_price']),
                    high=float(item['high_price']),
                    low=float(item['low_price']),
                    close=float(item['trade_price']),
                    volume=float(item['candle_acc_trade_volume'])
                ) for item in data
            ]
            return candles

    """
    지정된 일수만큼 과거 데이터를 수집하여 데이터프레임으로 반환
    기본값: market="KRW-USDT", days_back=30
    15분봉과 1일봉 데이터를 각각 candles_15m, candles_1d 테이블에 저장
    반환값: pandas DataFrame
    """
    async def fetch_historical_data(self, market="KRW-USDT", days_back=30) -> pd.DataFrame:
        all_candles = []
        for _ in range(days_back // 7):
            candles_15m = await self.fetch_candles(market, "15", 200)
            candles_1d = await self.fetch_candles(market, "1440", 200)
            for c in candles_15m: self._save_candle(c, market, "15m")
            for c in candles_1d: self._save_candle(c, market, "1d")
            all_candles.extend(candles_15m)
            await asyncio.sleep(0.1)
        df = pd.DataFrame([asdict(c) for c in all_candles])
        df.set_index('timestamp', inplace=True)
        return df

    def _save_candle(self, candle: Candle, market: str, timeframe: str):
        table = f"candles_{timeframe}"
        cursor = self.db_conn.cursor()
        cursor.execute(f"""
            INSERT OR REPLACE INTO {table}
            (timestamp, market, open, high, low, close, volume)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            int(candle.timestamp.timestamp()), market,
            candle.open, candle.high, candle.low, candle.close, candle.volume
        ))
        self.db_conn.commit()