import asyncio
from trading_system import TradingSystem
from config import logger

async def main():
    system = TradingSystem()
    await system.initialize()

    data = await system.collect_historical_data(10)
    logger.info(f"Historical data loaded: {len(data)} rows")

    action = {"action": "buy", "size": 0.1}
    result = await system.execute_action(action)
    logger.info(f"Order result: {result}")


if __name__ == "__main__":
    asyncio.run(main())