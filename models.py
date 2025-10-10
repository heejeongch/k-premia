from dataclasses import dataclass
from datetime import datetime
from enum import Enum

@dataclass
class Candle:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

@dataclass
class OrderResult:
    order_id: str
    status: str       # 'filled', 'partial', 'pending', 'cancelled'
    filled_amount: float
    filled_price: float
    fee: float
    timestamp: datetime
    slippage: float = 0.0  # 슬리피지 필드 추가

class OrderSide(Enum):
    BUY = "bid"
    SELL = "ask"