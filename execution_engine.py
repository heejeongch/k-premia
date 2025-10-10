import aiohttp
from datetime import datetime
from typing import Dict, Any
from config import Config
from models import OrderResult
import jwt
import uuid
import hashlib

class UpbitExecutionEngine:
    def __init__(self, access_key=None, secret_key=None):
        self.access_key = access_key or Config.UPBIT_ACCESS_KEY
        self.secret_key = secret_key or Config.UPBIT_SECRET_KEY
        self.base_url = "https://api.upbit.com/v1"
        self.session = None
        self.pending_orders = {}

    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(ssl=Config.SSL_CONTEXT)
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    def _calc_fee(self, amount: float, price: float, taker=False) -> float:
        fee_rate = Config.TAKER_FEE if taker else Config.MAKER_FEE
        return amount * price * fee_rate

    def _make_auth_headers(self, params: dict):
        access_key = self.access_key
        secret_key = self.secret_key

        query_hash = hashlib.sha512(
            "&".join([f"{k}={v}" for k, v in sorted(params.items())]).encode()
        ).hexdigest()
        payload = {
            'access_key': access_key,
            'nonce': str(uuid.uuid4()),
            'query_hash': query_hash,
            'query_hash_alg': 'SHA512',
        }
        jwt_token = jwt.encode(payload, secret_key)
        headers = {
            'Authorization': f'Bearer {jwt_token}',
            'Content-Type': 'application/json'
        }
        return headers

    async def execute_order(self, action: Dict[str, Any]) -> OrderResult:
        side = action.get('action')
        size_ratio = action.get('size', 0.1)
        market = "KRW-USDT"

        # 1. 잔고 조회 (Upbit API)
        url_balance = f"{self.base_url}/accounts"
        headers = self._make_auth_headers({})
        async with self.session.get(url_balance, headers=headers) as resp:
            if resp.status != 200:
                return OrderResult(
                    order_id="",
                    status="error",
                    filled_amount=0,
                    filled_price=0,
                    fee=0,
                    timestamp=datetime.now()
                )
            balances = await resp.json()
            krw_balance = 0
            usdt_balance = 0
            for b in balances:
                if b["currency"] == "KRW":
                    krw_balance = float(b["balance"])
                if b["currency"] == "USDT":
                    usdt_balance = float(b["balance"])

        # 2. 주문량 계산
        if side == "buy":
            # KRW로 USDT 매수
            order_krw = krw_balance * size_ratio
            if order_krw < Config.MIN_ORDER_SIZE:
                return OrderResult(
                    order_id="",
                    status="insufficient_balance",
                    filled_amount=0,
                    filled_price=0,
                    fee=0,
                    timestamp=datetime.now()
                )
            volume = round(order_krw, 2)
        elif side == "sell":
            # USDT 매도
            order_usdt = usdt_balance * size_ratio
            if order_usdt < 0.0001:
                return OrderResult(
                    order_id="",
                    status="insufficient_balance",
                    filled_amount=0,
                    filled_price=0,
                    fee=0,
                    timestamp=datetime.now()
                )
            volume = round(order_usdt, 6)
        else:
            return OrderResult(
                order_id="",
                status="invalid_action",
                filled_amount=0,
                filled_price=0,
                fee=0,
                timestamp=datetime.now()
            )

        # 3. 주문 실행 (시장가)
        params = {
            "market": market,
            "side": "bid" if side == "buy" else "ask",
            "ord_type": "market",
            "volume": str(volume) if side == "sell" else None,
            "price": str(volume) if side == "buy" else None,
        }
        # Upbit API는 매수시 price, 매도시 volume 필수
        if side == "buy":
            params.pop("volume")
        else:
            params.pop("price")

        headers = self._make_auth_headers(params)
        url_order = f"{self.base_url}/orders"
        async with self.session.post(url_order, headers=headers, json=params) as resp:
            result = await resp.json()
            if resp.status != 201:
                return OrderResult(
                    order_id=result.get("uuid", ""),
                    status="error",
                    filled_amount=0,
                    filled_price=0,
                    fee=0,
                    timestamp=datetime.now()
                )
            # 체결 결과 파싱
            order_id = result.get("uuid", "")
            filled_amount = float(result.get("volume", 0))
            filled_price = float(result.get("price", 0))
            fee = self._calc_fee(filled_amount, filled_price, taker=True)
            return OrderResult(
                order_id=order_id,
                status="filled",
                filled_amount=filled_amount,
                filled_price=filled_price,
                fee=fee,
                timestamp=datetime.now()
            )
