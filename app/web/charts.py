"""Графики прогона в PNG (base64) — тот же набор, что был в tkinter-версии.

Верхний график: цена актива и точки сделок. Нижний: кривая капитала
и пунктир стартового капитала. Картинки отдаются прямо в HTML через data:image,
поэтому на странице не нужен ни один графический скрипт.
"""
import base64
import bisect
import io

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

PRICE_COLOR = "#33404a"
BUY_COLOR = "#2e7d32"
SELL_COLOR = "#c62828"
EQUITY_COLOR = "#2b6b57"
BASE_COLOR = "#9aa5ad"
GRID_COLOR = "#e3e8ec"


def _to_base64(figure):
    """сохранить фигуру в png и вернуть строку base64"""
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=120, bbox_inches="tight")
    plt.close(figure)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def price_chart(quotes, trades, ticker, run_id):
    """цена и сделки прогона; quotes: [(время, close, sma), ...]

    В базе лежат текущие котировки актива, а прогон мог считаться на другом
    диапазоне (например, на синтетике из сидов). Поэтому:
      * ось X строится только по имеющимся котировкам;
      * маркеры сделок рисуются лишь внутри этого диапазона;
      * сколько сделок не попало — подписывается под графиком.
    """
    figure, axes = plt.subplots(figsize=(10, 4.2))
    times = [row[0] for row in quotes]
    prices = [float(row[1]) for row in quotes]

    if prices:
        axes.plot(times, prices, color=PRICE_COLOR, linewidth=0.9, label="Цена")

    first_time = times[0] if times else None
    last_time = times[-1] if times else None

    def _inside(trade):
        return first_time is not None and first_time <= trade[0] <= last_time

    inside = [trade for trade in trades if _inside(trade)]
    outside = len(trades) - len(inside)

    def _on_line(trade_time):
        """ближайшая точка линии цены: маркер должен лежать на графике, а не висеть рядом"""
        index = bisect.bisect_left(times, trade_time)
        candidates = [i for i in (index - 1, index) if 0 <= i < len(times)]
        best = min(candidates, key=lambda i: abs((times[i] - trade_time).total_seconds()))
        return times[best], prices[best]

    points = [(trade[1],) + _on_line(trade[0]) for trade in inside]
    buys = [(time, price) for side, time, price in points if side == "BUY"]
    sells = [(time, price) for side, time, price in points if side == "SELL"]
    # чем больше сделок, тем мельче маркер, иначе график превращается в кашу
    if len(inside) <= 40:
        size = 90
    elif len(inside) <= 120:
        size = 48
    else:
        size = 22

    for side, color, marker, label in (
        (buys, BUY_COLOR, "^", "Покупка"),
        (sells, SELL_COLOR, "v", "Продажа"),
    ):
        if not side:
            continue
        axes.scatter(
            [point[0] for point in side],
            [point[1] for point in side],
            marker=marker,
            color=color,
            s=size,
            edgecolors="white",
            linewidths=0.4,
            label=label,
            zorder=3,
        )

    axes.set_title(f"{ticker}: цена и сделки прогона №{run_id}", fontsize=11)
    axes.set_ylabel("Цена")
    axes.grid(alpha=0.25, color=GRID_COLOR)
    if buys or sells:
        axes.legend(loc="upper left", fontsize=9)

    if prices:
        low, high = min(prices), max(prices)
        pad = max((high - low) * 0.08, abs(sum(prices) / len(prices)) * 0.005, 0.01)
        axes.set_ylim(low - pad, high + pad)
        axes.set_xlim(first_time, last_time)
        axes.yaxis.set_major_locator(MaxNLocator(nbins=6))

    if not trades:
        axes.text(
            0.01,
            0.98,
            "Сделок нет: стратегия не дала сигналов",
            transform=axes.transAxes,
            va="top",
            fontsize=9,
            color="#777777",
        )
    elif outside:
        axes.text(
            0.99,
            0.98,
            f"вне загруженных котировок: {outside} из {len(trades)} сделок",
            transform=axes.transAxes,
            ha="right",
            va="top",
            fontsize=8,
            color="#8a969d",
        )

    for label in axes.get_xticklabels():
        label.set_rotation(25)
        label.set_ha("right")
    figure.tight_layout()
    return _to_base64(figure)


def equity_chart(equity_rows, initial_cash):
    """кривая капитала; equity_rows: [(время, капитал), ...]"""
    figure, axes = plt.subplots(figsize=(10, 3.2))
    times = [row[0] for row in equity_rows]
    values = [float(row[1]) for row in equity_rows]

    axes.plot(times, values, color=EQUITY_COLOR, linewidth=1.6, label="Капитал")
    axes.axhline(
        float(initial_cash),
        color=BASE_COLOR,
        linestyle="--",
        linewidth=1,
        label="Стартовый капитал",
    )
    axes.set_xlabel("Время")
    axes.set_ylabel("Капитал")
    axes.grid(alpha=0.25, color=GRID_COLOR)
    axes.legend(loc="upper left", fontsize=9)

    if values:
        low, high = min(values), max(values)
        pad = max((high - low) * 0.1, abs(sum(values) / len(values)) * 0.002, 1)
        axes.set_ylim(low - pad, high + pad)
        axes.yaxis.set_major_locator(MaxNLocator(nbins=5))

    for label in axes.get_xticklabels():
        label.set_rotation(25)
        label.set_ha("right")
    figure.tight_layout()
    return _to_base64(figure)
