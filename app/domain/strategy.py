"""
модуль strategy.py — набор торговых стратегий.
имена и значения параметров совпадают с таблицей strategy_parameters в базе.
каждая стратегия имеет метод next_bar(price, timestamp) -> сигнал: BUY, SELL или None.
"""
import math


class Strategy:
    """SMA Crossover: пересечение быстрой и медленной средней.
    параметры из БД: fast_window, slow_window."""

    def __init__(self, fast_window=12, slow_window=30):
        self.fast_window = fast_window
        self.slow_window = slow_window
        self.prices = []

    def next_bar(self, price, timestamp):
        self.prices.append(price)
        if len(self.prices) < max(self.fast_window, self.slow_window) + 1:
            return None
        fast_now = sum(self.prices[-self.fast_window:]) / self.fast_window
        slow_now = sum(self.prices[-self.slow_window:]) / self.slow_window
        fast_prev = sum(self.prices[-self.fast_window - 1:-1]) / self.fast_window
        slow_prev = sum(self.prices[-self.slow_window - 1:-1]) / self.slow_window
        if fast_prev <= slow_prev and fast_now > slow_now:
            return "BUY"
        if fast_prev >= slow_prev and fast_now < slow_now:
            return "SELL"
        return None


class RSIStrategy:
    """RSI Reversal. параметры из БД: period, oversold.
    уровень перепроданности — из БД, уровень перекупленности — константа 70."""

    OVERBOUGHT = 70

    def __init__(self, period=14, oversold=30):
        self.period = period
        self.oversold = oversold
        self.prices = []
        self.gains = []
        self.losses = []

    def next_bar(self, price, timestamp):
        self.prices.append(price)
        if len(self.prices) < 2:
            return None
        change = self.prices[-1] - self.prices[-2]
        self.gains.append(max(0, change))
        self.losses.append(max(0, -change))
        if len(self.gains) < self.period:
            return None
        avg_gain = sum(self.gains[-self.period:]) / self.period
        avg_loss = sum(self.losses[-self.period:]) / self.period
        rsi = 100 if avg_loss == 0 else 100 - (100 / (1 + avg_gain / avg_loss))
        if rsi > self.OVERBOUGHT:
            return "SELL"
        if rsi < self.oversold:
            return "BUY"
        return None


class MACDStrategy:
    """MACD Momentum. параметры из БД: fast, slow.
    сигнальная линия — константа 9."""

    SIGNAL = 9

    def __init__(self, fast=12, slow=26):
        self.fast = fast
        self.slow = slow
        self.prices = []
        self.macd_values = []

    def next_bar(self, price, timestamp):
        self.prices.append(price)
        if len(self.prices) < self.slow:
            return None
        fast_ma = sum(self.prices[-self.fast:]) / self.fast
        slow_ma = sum(self.prices[-self.slow:]) / self.slow
        macd_line = fast_ma - slow_ma
        self.macd_values.append(macd_line)
        if len(self.macd_values) < self.SIGNAL + 1:
            return None
        signal_line = sum(self.macd_values[-self.SIGNAL:]) / self.SIGNAL
        prev_macd = self.macd_values[-2]
        prev_signal = sum(self.macd_values[-(self.SIGNAL + 1):-1]) / self.SIGNAL
        if prev_macd < prev_signal and macd_line > signal_line:
            return "BUY"
        if prev_macd > prev_signal and macd_line < signal_line:
            return "SELL"
        return None


class BollingerStrategy:
    """Bollinger Breakout. параметр из БД: window.
    множитель отклонения — константа 2."""

    STD_MULTIPLIER = 2

    def __init__(self, window=20):
        self.window = window
        self.prices = []

    def next_bar(self, price, timestamp):
        self.prices.append(price)
        if len(self.prices) < self.window:
            return None
        window = self.prices[-self.window:]
        sma = sum(window) / self.window
        variance = sum((x - sma) ** 2 for x in window) / self.window
        std_dev = math.sqrt(variance)
        upper = sma + self.STD_MULTIPLIER * std_dev
        lower = sma - self.STD_MULTIPLIER * std_dev
        if price <= lower:
            return "BUY"
        if price >= upper:
            return "SELL"
        return None


class EMAStrategy:
    """EMA Crossover: пересечение быстрой и медленной экспоненциальных средних.
    параметры из БД: fast_window, slow_window."""

    def __init__(self, fast_window=12, slow_window=26):
        self.fast_window = fast_window
        self.slow_window = slow_window
        self.ema_fast = None
        self.ema_slow = None
        self.prev_fast = None
        self.prev_slow = None
        self.bars = 0

    @staticmethod
    def _alpha(window):
        return 2 / (window + 1)

    def next_bar(self, price, timestamp):
        self.bars += 1
        if self.ema_fast is None:
            self.ema_fast = price
            self.ema_slow = price
            return None

        self.prev_fast = self.ema_fast
        self.prev_slow = self.ema_slow
        self.ema_fast = self._alpha(self.fast_window) * price + (1 - self._alpha(self.fast_window)) * self.ema_fast
        self.ema_slow = self._alpha(self.slow_window) * price + (1 - self._alpha(self.slow_window)) * self.ema_slow

        if self.bars <= self.slow_window:
            return None
        if self.prev_fast <= self.prev_slow and self.ema_fast > self.ema_slow:
            return "BUY"
        if self.prev_fast >= self.prev_slow and self.ema_fast < self.ema_slow:
            return "SELL"
        return None


STRATEGY_CLASS_BY_TYPE = {
    "SMA": Strategy,
    "RSI": RSIStrategy,
    "MACD": MACDStrategy,
    "BOLLINGER": BollingerStrategy,
    "EMA": EMAStrategy,
}
