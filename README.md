# K-Premia
> 해당 프로젝트는 Python 3.9+ 기반의 데이터 파이프라인 + 실거래 집행 엔진 프로젝트입니다.
강화학습(RL) 환경과 연동하여 김치프리미엄 기반 전략을 테스트/실거래 할 수 있도록 설계되었습니다.

## 프로젝트 구조
```bash
trading_system/
├── __init__.py
├── config.py              # 환경설정 (API Key, 수수료율, DB 경로 등)
├── models.py              # 데이터 모델 (Candle, OrderResult 등)
├── data_pipeline.py       # Upbit 데이터 수집 및 김치프리미엄 계산
├── execution_engine.py    # 실거래 집행부 (주문 실행, 슬리피지, 수수료 반영)
├── trading_system.py      # 메인 인터페이스 (Agent ↔ Execution 연결)
└── main.py                # 실행 예시 (백테스트 및 모의주문 예제)
```

## 주요 기능
### Data Pipeline (data_pipeline.py)
- Upbit API로 15분봉, 일봉 캔들 데이터 수집 및 DB 적재 (SQLite)
- Binance 가격 + 환율을 기반으로 김치프리미엄 계산/저장 
- 과거 데이터 수집 (days_back 설정 가능 → 백테스트용 데이터셋 생성)
- 최신 state 벡터 생성 (RL Agent 입력용)

### Execution Engine (execution_engine.py)
- Upbit API와 통신해 주문 실행 
- Maker 전략:
  - 지정가 주문 (스프레드 내 최적 가격)
  - TTL 지나면 시장가 전환
- 수수료 반영 
  - Config.MAKER_FEE (기본 0.05%)
  - Config.TAKER_FEE (기본 0.07%)
- 체결 결과(OrderResult)에 체결가격, 수수료, PnL 변화 포함

### Trading System (trading_system.py)
- Data Pipeline + Execution Engine을 하나로 묶은 통합 인터페이스
- 강화학습 Agent ↔ 실행부 연결
- Input: action = {"action": "buy/sell/hold", "size": 0.1}
- Output: OrderResult (체결 결과, 수수료 포함)

## 실행 방법
### 환경 설정
```bash
git clone <repo-url>
cd trading_system
python3.9 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 환경변수 설정
.env 파일 생성 후 Upbit API Key 설정 
```bash
UPBIT_ACCESS_KEY="your_access_key"
UPBIT_SECRET_KEY="your_secret_key"
```

### 실행
```bash
python main.py
```

## 사용 예시
### 과거 데이터 수집
```python
system = TradingSystem()
await system.initialize()
df = await system.collect_historical_data(days_back=30)
print(df.head())
```
### 액션 실행
```python
action = {"action": "buy", "size": 0.1}  # 잔고의 10% 매수
result = await system.execute_action(action)
print(result)
```

