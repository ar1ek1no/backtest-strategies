"""
модуль metrics.py — метрики для оценки результатов бэктеста
все функции принимают списки значений и возвращают число
"""
from statistics import mean, stdev

def sharpe_ratio(equity_values, risk_free_rate=0.02):
    """
    коэффициент Шарпа: (средняя доходность - безрисковая ставка) / волатильность
    equity_values: список значений капитала на каждый момент времени
    risk_free_rate: годовая безрисковая ставка (по умолчанию 2%)
    """
    if len(equity_values) < 2:
        return 0.0

    # дневные доходности
    returns = [
        (equity_values[i] - equity_values[i-1]) / equity_values[i-1]
        for i in range(1, len(equity_values))
    ]

    avg_return = mean(returns)
    std_return = stdev(returns) if len(returns) > 1 else 0

    # приведение годовой безрисковой ставки к дневной (252 торговых дня)
    risk_free_daily = risk_free_rate / 252

    if std_return == 0:
        return 0.0
    return (avg_return - risk_free_daily) / std_return


def win_rate(paired_trades):
    """
    процент прибыльных сделок
    paired_trades: список кортежей (buy_price, sell_price)
    """
    if not paired_trades:
        return 0.0
    wins = sum(1 for buy, sell in paired_trades if sell > buy)
    return (wins / len(paired_trades)) * 100


def avg_trade_profit(paired_trades):
    """
    средняя прибыль на сделку.
    paired_trades: список кортежей (buy_price, sell_price).
    """
    if not paired_trades:
        return 0.0
    total_profit = sum(sell - buy for buy, sell in paired_trades)
    return total_profit / len(paired_trades)