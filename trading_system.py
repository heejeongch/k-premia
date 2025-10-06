import logging
from datetime import datetime
from typing import Dict, Any
from data_pipeline import UpbitDataPipeline
from execution_engine import UpbitExecutionEngine
from models import OrderResult

logger = logging.getLogger(__name__)

class TradingSystem:
    def __init__(self):
        self.data_pipeline = UpbitDataPipeline()
        self.execution_engine = None
        self.is_running = False

    async def initialize(self, access_key=None, secret_key=None):
        self.execution_engine = UpbitExecutionEngine(access_key, secret_key)
        logger.info("Trading system initialized")

    async def collect_historical_data(self, days_back=30):
        async with self.data_pipeline as pipeline:
            return await pipeline.fetch_historical_data(days_back=days_back)

    async def execute_action(self, action: Dict[str, Any]) -> OrderResult:
        if action.get('action') == 'hold':
            return OrderResult("hold", "hold", 0, 0, 0, datetime.now())
        async with self.execution_engine as engine:
            return await engine.execute_order(action)