"""
engine.py — движок бэктестинга.

Каждый запуск создаёт прогон в backtest_runs; сделки и точки кривой капитала
пишутся с backtest_run_id, поэтому прогоны не мешают друг другу.
"""
from datetime import datetime

import psycopg2

from app.db.connection import (
    create_run, get_or_create_asset, get_quotes, get_quotes_with_sma,
    get_strategy_id, get_trades, get_user_id, log_action,
    save_equity_points, save_run_parameters, save_trades,
)
from app.domain.metrics import avg_trade_profit, sharpe_ratio, win_rate
from app.domain.portfolio import Portfolio
from app.domain.strategy import BollingerStrategy, MACDStrategy, RSIStrategy, Strategy

STRATEGY_TITLES = {
    "Strategy": "SMA",
    "RSIStrategy": "RSI",
    "MACDStrategy": "MACD",
    "BollingerStrategy": "Bollinger",
}


def run_backtest(ticker, strategy_class=Strategy, initial_cash=10000, quantity=1,
                 user_login="nadin", verbose=False, strategy_id=None,
                 strategy_name=None, **strategy_kwargs):
    """
    запуск бэктеста для тикера с выбранной стратегией.

    strategy_kwargs: параметры конструктора стратегии (например, window=5).
    Возвращает id прогона (backtest_runs.id) или None, если данных нет.
    """
    quotes = get_quotes(ticker)
    if not quotes:
        print(f"Нет данных для {ticker}")
        return None

    asset_id = get_or_create_asset(ticker)
    strategy_id = strategy_id or get_strategy_id(strategy_class.__name__)
    user_id = get_user_id(user_login)

    # стратегию создаём ДО записи в базу: если параметры не подходят к типу,
    # прогон не должен оставить «сироту» в backtest_runs
    strategy = strategy_class(**strategy_kwargs)

    start_date = quotes[0][0].date()
    end_date = quotes[-1][0].date()
    run_id = create_run(user_id, strategy_id, asset_id, start_date, end_date, initial_cash)
    save_run_parameters(run_id, strategy_kwargs)
    log_action(
        user_id, "CREATE", "backtest_runs", run_id,
        f"запущен прогон {ticker} стратегией "
        f"{strategy_name or STRATEGY_TITLES.get(strategy_class.__name__, strategy_class.__name__)}",
    )

    portfolio = Portfolio(initial_cash=initial_cash)

    equity_points = []
    trades = []
    for timestamp, close in quotes:
        price = float(close)
        signal = strategy.next_bar(price, timestamp)
        equity = portfolio.execute(signal, price, timestamp, quantity=quantity)
        equity_points.append((timestamp, equity))
        if signal is not None:
            trades.append((signal, quantity, price, timestamp))
        if verbose:
            print(f"[{timestamp}] Цена: {price:.2f} -> Сигнал: {signal} | Equity: {equity:.2f}")

    # одна транзакция на весь прогон — быстрее в сотни раз
    save_equity_points(run_id, equity_points)
    save_trades(run_id, trades)

    final_equity = portfolio.equity(float(quotes[-1][1]))
    if verbose:
        print(f"Прогон #{run_id} завершён: капитал {final_equity:.2f}")
    return run_id


def calculate_profit(run_id):
    """прибыль по закрытым сделкам прогона: продажи минус покупки"""
    from app.db.connection import _fetch
    rows = _fetch(
        """SELECT COALESCE(SUM(CASE WHEN side = 'SELL' THEN price * quantity ELSE 0 END), 0)
                - COALESCE(SUM(CASE WHEN side = 'BUY'  THEN price * quantity ELSE 0 END), 0)
           FROM trades WHERE backtest_run_id = %s""",
        (run_id,),
    )
    return float(rows[0][0]) if rows else 0.0


def calculate_equity_change(run_id):
    """изменение капитала: последняя точка кривой минус первая"""
    from app.db.connection import _fetch
    rows = _fetch(
        """SELECT
             (SELECT equity FROM equity_curves
               WHERE backtest_run_id = %s ORDER BY point_time DESC LIMIT 1) -
             (SELECT equity FROM equity_curves
               WHERE backtest_run_id = %s ORDER BY point_time ASC  LIMIT 1)""",
        (run_id, run_id),
    )
    return float(rows[0][0]) if rows and rows[0][0] is not None else 0.0


def calculate_max_drawdown(run_id):
    """максимальная просадка в процентах от пика"""
    from app.db.connection import _fetch
    rows = _fetch(
        """SELECT MAX(drawdown_pct) FROM (
               SELECT point_time, equity,
                      MAX(equity) OVER (ORDER BY point_time) AS peak,
                      CASE WHEN MAX(equity) OVER (ORDER BY point_time) > 0
                           THEN (MAX(equity) OVER (ORDER BY point_time) - equity)
                                / MAX(equity) OVER (ORDER BY point_time) * 100
                           ELSE 0 END AS drawdown_pct
               FROM equity_curves WHERE backtest_run_id = %s
           ) sub""",
        (run_id,),
    )
    return float(rows[0][0]) if rows and rows[0][0] is not None else 0.0


def calculate_turnover(run_id):
    """оборот прогона: сумма стоимости всех сделок"""
    from app.db.connection import _fetch
    rows = _fetch(
        "SELECT COALESCE(SUM(quantity * price), 0) FROM trades WHERE backtest_run_id = %s",
        (run_id,),
    )
    return float(rows[0][0]) if rows else 0.0


def strategy_metrics(run_id):
    """
    метрики прогона.
    profit = изменение капитала (итог прогона), а не «продажи минус покупки»:
    у стратегии может остаться открытая позиция, и тогда разница сделок
    не отражает результат.
    """
    equity_change = calculate_equity_change(run_id)
    return {
        "profit": equity_change,
        "equity_change": equity_change,
        "max_drawdown": calculate_max_drawdown(run_id),
        "trades": len(get_trades(run_id)),
        "turnover": calculate_turnover(run_id),
    }


def plot_results(run_id, ticker=None):
    """график: цена, скользящее среднее, сделки и кривая капитала прогона"""
    import matplotlib.pyplot as plt

    if ticker is None:
        from app.db.connection import _fetch
        rows = _fetch(
            """SELECT assets.ticker FROM backtest_runs
               JOIN assets ON assets.id = backtest_runs.asset_id
               WHERE backtest_runs.id = %s""",
            (run_id,),
        )
        ticker = rows[0][0] if rows else None

    from app.db.connection import get_equity_curve
    equity_rows = get_equity_curve(run_id)
    eq_times = [row[0] for row in equity_rows]
    eq_values = [float(row[1]) for row in equity_rows]

    quotes_sma = get_quotes_with_sma(ticker)
    q_times = [row[0] for row in quotes_sma]
    prices = [float(row[1]) for row in quotes_sma]
    smas = [float(row[2]) if row[2] is not None else None for row in quotes_sma]

    trades_data = get_trades(run_id)
    buy_times, buy_prices, sell_times, sell_prices = [], [], [], []
    for trade_time, side, _quantity, price in trades_data:
        if side == "BUY":
            buy_times.append(trade_time); buy_prices.append(float(price))
        else:
            sell_times.append(trade_time); sell_prices.append(float(price))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), sharex=True)
    ax1.plot(q_times, prices, label="Цена", color="black", linewidth=1)
    ax1.plot(q_times, smas, label="SMA", color="orange", linewidth=1)
    if buy_times:
        ax1.scatter(buy_times, buy_prices, marker="^", color="green", s=60, label="Покупка")
    if sell_times:
        ax1.scatter(sell_times, sell_prices, marker="v", color="red", s=60, label="Продажа")
    ax1.set_title(f"{ticker} — цена, средняя и сделки прогона #{run_id}")
    ax1.set_ylabel("Цена")
    ax1.legend()
    ax1.grid(alpha=0.3)

    ax2.plot(eq_times, eq_values, label="Капитал", color="blue", linewidth=1.5)
    ax2.set_title("Кривая капитала")
    ax2.set_xlabel("Время")
    ax2.set_ylabel("Капитал")
    ax2.legend()
    ax2.grid(alpha=0.3)

    plt.tight_layout()
    plt.show()
    return fig
