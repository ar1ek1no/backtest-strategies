class Portfolio:
    def __init__(self, initial_cash=10000):
        self.cash = initial_cash
        self.position = 0

    def execute(self, signal, price, timestamp, quantity=1):
        """
        выполнить сделку и вернуть текущий equity
        quantity: количество акций для покупки/продажи (по умолчанию 1)
        """
        if signal == 'BUY':
            # покупаем, если хватает денег
            cost = price * quantity
            if self.cash >= cost:
                self.cash -= cost
                self.position += quantity
        elif signal == 'SELL' and self.position > 0:
            # продаём всё или указанное количество, если меньше позиции
            sell_qty = min(quantity, self.position)
            self.cash += sell_qty * price
            self.position -= sell_qty
        return self.equity(price)

    def equity(self, current_price):
        return self.cash + self.position * current_price