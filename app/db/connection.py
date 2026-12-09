"""
db.py — доступ к базе данных проекта «Бэктестинг стратегий».

Схема: 11 таблиц (роли, пользователи, активы, котировки, стратегии, параметры,
прогоны, параметры прогонов, сделки, кривые капитала, журнал действий).
Каждый прогон бэктеста — строка в backtest_runs; сделки и точки кривой
привязаны к прогону через backtest_run_id.
"""
import os
import csv

import psycopg2

DB_NAME = os.environ.get("BACKTEST_DB", "backtest_strategies")
DB_USER = os.environ.get("BACKTEST_USER", "user")
DB_PASSWORD = os.environ.get("BACKTEST_PASSWORD", "password")
DB_HOST = os.environ.get("BACKTEST_HOST", "localhost")
DB_PORT = int(os.environ.get("BACKTEST_PORT", "5432"))

# класс стратегии → название в таблице strategies
STRATEGY_NAMES = {
    "Strategy": "SMA Crossover",
    "RSIStrategy": "RSI Reversal",
    "MACDStrategy": "MACD Momentum",
    "BollingerStrategy": "Bollinger Breakout",
    "EMAStrategy": "EMA Crossover",
}


def connect():
    """единая точка подключения к базе приложения"""
    return psycopg2.connect(
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT,
    )


def _fetch(query, params=None):
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(query, params)
        return cur.fetchall()
    finally:
        conn.close()


def _execute(query, params=None, fetch_id=False):
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(query, params)
        result = cur.fetchone()[0] if fetch_id else None
        conn.commit()
        return result
    finally:
        conn.close()


# ---------------------------------------------------------------- справочники

def get_tickers():
    """список тикеров из справочника активов"""
    return [row[0] for row in _fetch("SELECT ticker FROM assets ORDER BY ticker")]


def get_or_create_asset(ticker, name=None, asset_type="STOCK", currency="USD"):
    """id актива по тикеру; если такого нет — создаёт"""
    rows = _fetch("SELECT id FROM assets WHERE ticker = %s", (ticker,))
    if rows:
        return rows[0][0]
    return _execute(
        """INSERT INTO assets (ticker, name, type, currency)
           VALUES (%s, %s, %s, %s) RETURNING id""",
        (ticker, name or ticker, asset_type, currency),
        fetch_id=True,
    )


def get_strategy_id(class_name):
    """id стратегии по имени класса; если нет — None"""
    name = STRATEGY_NAMES.get(class_name)
    if not name:
        return None
    rows = _fetch("SELECT id FROM strategies WHERE name = %s", (name,))
    return rows[0][0] if rows else None


def get_user_id(login="nadin"):
    """id пользователя, от имени которого запускаются прогоны"""
    rows = _fetch("SELECT id FROM users WHERE login = %s", (login,))
    if not rows:
        raise RuntimeError(f"пользователь {login} не найден в базе {DB_NAME}")
    return rows[0][0]


# ---------------------------------------------------------------- котировки

def get_quotes(ticker_of_asset):
    """котировки актива по времени (по возрастанию): (quote_time, close)"""
    return _fetch(
        """SELECT quotes.quote_time, quotes.close
           FROM assets
           JOIN quotes ON quotes.asset_id = assets.id
           WHERE assets.ticker = %s
           ORDER BY quotes.quote_time""",
        (ticker_of_asset,),
    )


def get_quotes_with_sma(ticker_of_asset, window=5):
    """котировки вместе со скользящим средним по close"""
    return _fetch(
        """SELECT quotes.quote_time,
                  quotes.close,
                  AVG(quotes.close) OVER (
                      ORDER BY quotes.quote_time
                      ROWS BETWEEN %s PRECEDING AND CURRENT ROW
                  ) AS sma
           FROM assets
           JOIN quotes ON quotes.asset_id = assets.id
           WHERE assets.ticker = %s
           ORDER BY quotes.quote_time""",
        (window - 1, ticker_of_asset),
    )


# ---------------------------------------------------------------- прогоны

def create_run(user_id, strategy_id, asset_id, start_date, end_date, initial_cash):
    """создаёт прогон и возвращает его id"""
    return _execute(
        """INSERT INTO backtest_runs
               (user_id, strategy_id, asset_id, start_date, end_date, initial_cash)
           VALUES (%s, %s, %s, %s, %s, %s)
           RETURNING id""",
        (user_id, strategy_id, asset_id, start_date, end_date, initial_cash),
        fetch_id=True,
    )


def save_run_parameters(run_id, params):
    """
    сохраняет значения параметров прогона.
    Берутся только те параметры, которые заведены в strategy_parameters
    для выбранной стратегии: имена сопоставляются по названию.
    """
    if not params:
        return 0
    rows = _fetch(
        """SELECT strategy_parameters.id, strategy_parameters.param_name
           FROM strategy_parameters
           JOIN backtest_runs ON backtest_runs.strategy_id = strategy_parameters.strategy_id
           WHERE backtest_runs.id = %s""",
        (run_id,),
    )
    by_name = {name: param_id for param_id, name in rows}
    saved = 0
    for key, value in params.items():
        param_id = by_name.get(key)
        if param_id is None:
            continue
        _execute(
            """INSERT INTO backtest_run_parameters
                   (backtest_run_id, strategy_parameter_id, param_value)
               VALUES (%s, %s, %s)""",
            (run_id, param_id, str(value)),
        )
        saved += 1
    return saved


def save_trade(run_id, side, quantity, price, trade_time):
    """сделка прогона (одиночная запись)"""
    save_trades(run_id, [(side, quantity, price, trade_time)])


def save_trades(run_id, trades):
    """пакетная запись сделок прогона: [(side, quantity, price, trade_time), ...]"""
    if not trades:
        return
    conn = connect()
    try:
        cur = conn.cursor()
        cur.executemany(
            """INSERT INTO trades (backtest_run_id, side, quantity, price, trade_time)
               VALUES (%s, %s, %s, %s, %s)""",
            [(run_id, side, qty, price, ts) for side, qty, price, ts in trades],
        )
        conn.commit()
    finally:
        conn.close()


def save_equity(run_id, point_time, equity):
    """точка кривой капитала прогона (одиночная запись)"""
    save_equity_points(run_id, [(point_time, equity)])


def save_equity_points(run_id, points):
    """пакетная запись кривой капитала: [(point_time, equity), ...]"""
    if not points:
        return
    conn = connect()
    try:
        cur = conn.cursor()
        cur.executemany(
            """INSERT INTO equity_curves (backtest_run_id, point_time, equity)
               VALUES (%s, %s, %s)
               ON CONFLICT (backtest_run_id, point_time)
               DO UPDATE SET equity = EXCLUDED.equity""",
            [(run_id, ts, eq) for ts, eq in points],
        )
        conn.commit()
    finally:
        conn.close()


def get_runs(limit=100, search=None):
    """
    прогоны для таблицы в интерфейсе.
    данные берутся из представлений v_runs и v_run_results, а не из таблиц напрямую.
    search — подстрока по логину, стратегии или тикеру.
    """
    query = """SELECT v_runs.run_id,
                      v_runs.login,
                      v_runs.strategy,
                      v_runs.ticker,
                      v_runs.start_date,
                      v_runs.end_date,
                      v_runs.initial_cash,
                      v_run_results.trades_count,
                      v_run_results.equity_change
               FROM v_runs
               JOIN v_run_results ON v_run_results.run_id = v_runs.run_id
               WHERE 1 = 1"""
    params = []

    if search:
        like = f"%{search.strip()}%"
        query += """ AND (v_runs.login ILIKE %s
                          OR v_runs.strategy ILIKE %s
                          OR v_runs.ticker ILIKE %s)"""
        params.extend([like, like, like])

    query += " ORDER BY v_runs.run_id DESC LIMIT %s"
    params.append(limit)
    return _fetch(query, tuple(params))


def get_run_card(run_id):
    """одна строка из v_runs для подписи под графиком"""
    rows = _fetch(
        """SELECT run_id, login, strategy, ticker, start_date, end_date, initial_cash
           FROM v_runs WHERE run_id = %s""",
        (run_id,),
    )
    return rows[0] if rows else None


def get_equity_curve(run_id):
    """кривая капитала прогона по времени"""
    return _fetch(
        """SELECT point_time, equity FROM equity_curves
           WHERE backtest_run_id = %s ORDER BY point_time""",
        (run_id,),
    )


def get_trades(run_id):
    """сделки прогона"""
    return _fetch(
        """SELECT trade_time, side, quantity, price FROM trades
           WHERE backtest_run_id = %s ORDER BY trade_time""",
        (run_id,),
    )


def log_action(user_id, action_type, entity_type, entity_id, description):
    """запись в журнал действий"""
    _execute(
        """INSERT INTO audit_logs (user_id, action_type, entity_type, entity_id, description)
           VALUES (%s, %s, %s, %s, %s)""",
        (user_id, action_type, entity_type, entity_id, description),
    )


def get_assets_with_quote_counts():
    """активы с числом котировок и границами периода — для страницы «Данные»"""
    return _fetch(
        """SELECT assets.ticker,
                  assets.name,
                  count(quotes.quote_time) AS quotes_count,
                  min(quotes.quote_time) AS first_quote,
                  max(quotes.quote_time) AS last_quote
           FROM assets
           LEFT JOIN quotes ON quotes.asset_id = assets.id
           GROUP BY assets.id, assets.ticker, assets.name
           ORDER BY assets.ticker"""
    )


# ---------------------------------------------------------------- загрузка данных

def _number(value):
    """значение из строки DataFrame → float; NaN, None и пустое → None"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number


def download_from_yahoo(ticker, period="1y"):
    """загрузка котировок с Yahoo Finance (yfinance подключается по требованию).

    Начиная с yfinance 0.2.31 колонки приходят «двухуровневыми»
    (поле, тикер), поэтому перед разбором строк их надо выровнять:
    иначе row["Close"] — это Series, а не число.
    """
    import yfinance as yf

    ticker = (ticker or "").strip().upper()
    if not ticker:
        raise ValueError("Пустой тикер")

    data = yf.download(ticker, period=period, progress=False, auto_adjust=False, group_by="column")
    if data is None or data.empty:
        raise ValueError(f"Yahoo не вернул котировки для {ticker} за период {period}")

    if getattr(data.columns, "nlevels", 1) > 1:
        data.columns = [column[0] for column in data.columns]

    if "Close" not in data.columns:
        raise ValueError(f"В ответе Yahoo нет колонки Close для {ticker}")

    asset_id = get_or_create_asset(ticker)

    conn = connect()
    inserted = 0
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM quotes WHERE asset_id = %s", (asset_id,))
        for timestamp, row in data.iterrows():
            close = _number(row.get("Close"))
            if close is None or close <= 0:  # пропуск битых строк, CHECK close > 0
                continue
            cur.execute(
                """INSERT INTO quotes (asset_id, quote_time, close, open, high, low, volume)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (asset_id, quote_time) DO UPDATE
                       SET close = EXCLUDED.close""",
                (
                    asset_id,
                    timestamp.to_pydatetime(),
                    close,
                    _number(row.get("Open")),
                    _number(row.get("High")),
                    _number(row.get("Low")),
                    _number(row.get("Volume")),
                ),
            )
            inserted += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if not inserted:
        raise ValueError(f"Все строки {ticker} оказались пустыми — загрузка отменена")
    return asset_id


def load_from_csv(filepath):
    """загрузка котировок из CSV: колонки ticker, timestamp, price (или close)"""
    with open(filepath, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    if not rows:
        raise ValueError("CSV пустой: нет ни одной строки данных")

    header = set(rows[0].keys())
    if not ({"ticker", "symbol"} & header):
        raise ValueError("В CSV нет колонки ticker (или symbol)")
    if not ({"timestamp", "quote_time"} & header):
        raise ValueError("В CSV нет колонки timestamp (или quote_time)")
    if not ({"close", "price"} & header):
        raise ValueError("В CSV нет колонки close (или price)")

    conn = connect()
    try:
        cur = conn.cursor()
        for row in rows:
            ticker = row.get("ticker") or row.get("symbol")
            price = row.get("close") or row.get("price")
            moment = row.get("timestamp") or row.get("quote_time")
            if not ticker or not price or not moment:
                continue
            asset_id = get_or_create_asset(ticker)
            cur.execute(
                """INSERT INTO quotes (asset_id, quote_time, close)
                   VALUES (%s, %s, %s)
                   ON CONFLICT (asset_id, quote_time) DO UPDATE
                       SET close = EXCLUDED.close""",
                (asset_id, moment, float(price)),
            )
        conn.commit()
        print(f"загружено {len(rows)} строк из {filepath}")
    finally:
        conn.close()
