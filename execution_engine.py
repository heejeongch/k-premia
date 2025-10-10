import aiohttp
from datetime import datetime
from typing import Dict, Any, Tuple
from config import Config
from models import OrderResult
import jwt  # PyJWT가 설치되어 있어야 함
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

        if not access_key or not secret_key:
            raise ValueError("Upbit API 키가 설정되지 않았습니다. 환경변수를 확인하세요.")

        secret_key = str(secret_key)  # secret_key를 문자열로 강제 변환

        query_hash = hashlib.sha512(
            "&".join([f"{k}={v}" for k, v in sorted(params.items())]).encode()
        ).hexdigest()
        payload = {
            'access_key': access_key,
            'nonce': str(uuid.uuid4()),
            'query_hash': query_hash,
            'query_hash_alg': 'SHA512',
        }
        jwt_token = jwt.encode(payload, secret_key, algorithm="HS256")
        if isinstance(jwt_token, bytes):
            jwt_token = jwt_token.decode("utf-8")
        headers = {
            'Authorization': f'Bearer {jwt_token}',
            'Content-Type': 'application/json'
        }
        return headers

    async def get_balances(self) -> Tuple[float, float]:
        url_balance = f"{self.base_url}/accounts"
        headers = self._make_auth_headers({})
        async with self.session.get(url_balance, headers=headers) as resp:
            if resp.status != 200:
                return 0.0, 0.0
            balances = await resp.json()
            krw_balance = 0.0
            usdt_balance = 0.0
            for b in balances:
                if b["currency"] == "KRW":
                    krw_balance = float(b["balance"])
                if b["currency"] == "USDT":
                    usdt_balance = float(b["balance"])
            return krw_balance, usdt_balance

    def calculate_order_volume(self, side: str, size_ratio: float, krw_balance: float, usdt_balance: float) -> Tuple[float, str]:
        if side == "buy":
            order_krw = krw_balance * size_ratio
            if order_krw < Config.MIN_ORDER_SIZE:
                return 0.0, "insufficient_balance"
            volume = round(order_krw, 2)
        elif side == "sell":
            order_usdt = usdt_balance * size_ratio
            if order_usdt < 0.0001:
                return 0.0, "insufficient_balance"
            volume = round(order_usdt, 6)
        else:
            return 0.0, "invalid_action"
        return volume, "ok"

    async def get_market_price(self, market="KRW-USDT") -> float:
        url = f"{self.base_url}/ticker"
        params = {"markets": market}
        async with self.session.get(url, params=params) as resp:
            if resp.status != 200:
                return 0.0
            data = await resp.json()
            return float(data[0]["trade_price"])

    async def place_order(self, side: str, volume: float) -> Dict[str, Any]:
        market = "KRW-USDT"
        params = {
            "market": market,
            "side": "bid" if side == "buy" else "ask",
            "ord_type": "market",
            "volume": str(volume) if side == "sell" else None,
            "price": str(volume) if side == "buy" else None,
        }
        if side == "buy":
            params.pop("volume")
        else:
            params.pop("price")
        headers = self._make_auth_headers(params)
        url_order = f"{self.base_url}/orders"
        async with self.session.post(url_order, headers=headers, json=params) as resp:
            result = await resp.json()
            return {"status": resp.status, "result": result}

    async def execute_order(self, action: Dict[str, Any]) -> OrderResult:
        side = action.get('action')
        size_ratio = action.get('size', 0.1)
        market = "KRW-USDT"

        # 1. 잔고 조회
        krw_balance, usdt_balance = await self.get_balances()
        # 2. 주문량 계산
        volume, status = self.calculate_order_volume(side, size_ratio, krw_balance, usdt_balance)
        if status != "ok":
            return OrderResult(
                order_id="",
                status=status,
                filled_amount=0,
                filled_price=0,
                fee=0,
                timestamp=datetime.now(),
                slippage=0.0
            )

        # 3. 주문 전 시장가 조회 (슬리피지 계산용)
        pre_price = await self.get_market_price(market)

        # 4. 주문 실행
        order_resp = await self.place_order(side, volume)
        resp_status = order_resp["status"]
        result = order_resp["result"]
        if resp_status != 201:
            return OrderResult(
                order_id=result.get("uuid", ""),
                status="error",
                filled_amount=0,
                filled_price=0,
                fee=0,
                timestamp=datetime.now(),
                slippage=0.0
            )
        order_id = result.get("uuid", "")
        filled_amount = float(result.get("volume", 0))
        filled_price = float(result.get("price", 0))
        fee = self._calc_fee(filled_amount, filled_price, taker=True)

        # 5. 슬리피지 계산 및 체크 (비율 기준)
        slippage = filled_price - pre_price
        slippage_pct = abs(slippage) / pre_price if pre_price > 0 else 0.0
        if slippage_pct > Config.MAX_SLIPPAGE_PCT:
            return OrderResult(
                order_id=order_id,
                status="slippage_exceeded",
                filled_amount=filled_amount,
                filled_price=filled_price,
                fee=fee,
                timestamp=datetime.now(),
                slippage=slippage
            )

        return OrderResult(
            order_id=order_id,
            status="filled",
            filled_amount=filled_amount,
            filled_price=filled_price,
            fee=fee,
            timestamp=datetime.now(),
            slippage=slippage
        )
