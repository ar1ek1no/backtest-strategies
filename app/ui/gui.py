import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import matplotlib.pyplot as plt
import psycopg2
from matplotlib.ticker import MaxNLocator
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from app.db.connection import (download_from_yahoo, get_equity_curve, get_quotes_with_sma,
                               get_run_card, get_runs, get_tickers, get_trades, load_from_csv,
                               log_action)
from app.domain.engine import run_backtest, strategy_metrics
from app.domain.strategy import (STRATEGY_CLASS_BY_TYPE, BollingerStrategy, EMAStrategy,
                                 MACDStrategy, RSIStrategy, Strategy)
from app.db.catalog import get_strategy_parameters, list_strategies
from app.ui.admin import JournalTab, UsersTab
from app.ui.catalog import AssetsTab, StrategiesTab
from app.ui.login import LoginDialog


class BacktestingApp:
    def __init__(self, root, user):
        self.root = root
        self.user = user
        self.role = user["role"]
        self.root.title(f"Лаборатория трейдера — {user['login']} ({self.role})")
        self.root.geometry("1180x820")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        # верхняя строка: кто вошёл и кнопка выхода
        header = ttk.Frame(root)
        header.pack(fill="x", padx=12, pady=(8, 0))
        ttk.Label(header, text="Лаборатория трейдера", font=("Arial", 13, "bold")).pack(side="left")
        ttk.Label(header, text=f"  {user['login']} · {self.role}", foreground="#555").pack(side="left")
        ttk.Button(header, text="Выйти", command=self.logout).pack(side="right")

        # создаем вкладки
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill='both', expand=True, padx=10, pady=10)

        # роли: admin — всё, analyst — работа, trader — прогоны, viewer — просмотр
        can_view_data = self.role != "viewer"
        can_edit_catalog = self.role in ("admin", "analyst")
        is_admin = self.role == "admin"

        if can_view_data:
            # вкладка 1: данные
            self.frame_data = ttk.Frame(self.notebook)
            self.notebook.add(self.frame_data, text="Данные")
            self.setup_data_tab()

            # вкладка 2: бэктест
            self.frame_backtest = ttk.Frame(self.notebook)
            self.notebook.add(self.frame_backtest, text="Бэктест")
            self.setup_backtest_tab()

        # вкладка 3: результаты
        self.frame_results = ttk.Frame(self.notebook)
        self.notebook.add(self.frame_results, text="Результаты")
        self.setup_results_tab()

        # вкладка 4: прогоны (данные из представления v_runs)
        self.frame_runs = ttk.Frame(self.notebook)
        self.notebook.add(self.frame_runs, text="Прогоны")
        self.setup_runs_tab()

        if can_edit_catalog:
            self.frame_catalog = ttk.Frame(self.notebook)
            self.notebook.add(self.frame_catalog, text="Справочники")
            catalog_notebook = ttk.Notebook(self.frame_catalog)
            catalog_notebook.pack(fill="both", expand=True, padx=6, pady=6)
            catalog_notebook.add(StrategiesTab(catalog_notebook, self.user["id"]), text="Стратегии")
            catalog_notebook.add(AssetsTab(catalog_notebook, self.user["id"]), text="Активы")

        if is_admin:
            self.frame_admin = ttk.Frame(self.notebook)
            self.notebook.add(self.frame_admin, text="Администрирование")
            admin_notebook = ttk.Notebook(self.frame_admin)
            admin_notebook.pack(fill="both", expand=True, padx=6, pady=6)
            admin_notebook.add(UsersTab(admin_notebook, self.user["id"]), text="Пользователи")
            admin_notebook.add(JournalTab(admin_notebook), text="Журнал")

        log_action(self.user["id"], "LOGIN", None, None, f"Вход в систему: {self.user['login']}")

    # --- "данные" ---
    def setup_data_tab(self):
        # Yahoo Finance
        ttk.Label(self.frame_data, text="Тикер (Yahoo Finance):").grid(row=0, column=0, padx=5, pady=5, sticky='w')
        self.ticker_entry = ttk.Entry(self.frame_data, width=10)
        self.ticker_entry.grid(row=0, column=1, padx=5, pady=5)
        self.ticker_entry.insert(0, "AAPL")

        ttk.Label(self.frame_data, text="Период:").grid(row=0, column=2, padx=5, pady=5, sticky='w')
        self.period_combo = ttk.Combobox(self.frame_data, values=["1mo", "3mo", "6mo", "1y", "2y", "5y"], width=5)
        self.period_combo.grid(row=0, column=3, padx=5, pady=5)
        self.period_combo.set("1y")

        self.btn_yahoo = ttk.Button(self.frame_data, text="Загрузить из Yahoo", command=self.load_from_yahoo)
        self.btn_yahoo.grid(row=0, column=4, padx=10, pady=5)

        # CSV
        self.btn_csv = ttk.Button(self.frame_data, text="Загрузить CSV", command=self.load_from_csv)
        self.btn_csv.grid(row=1, column=0, padx=5, pady=10)

        self.status_label = ttk.Label(self.frame_data, text="Готов к работе", foreground="gray")
        self.status_label.grid(row=2, column=0, columnspan=5, padx=5, pady=5, sticky='w')

    def load_from_yahoo(self):
        ticker = self.ticker_entry.get().upper()
        period = self.period_combo.get()
        self.status_label.config(text=f"Загружаем {ticker} за {period}...")
        self.root.update()
        asset_id = download_from_yahoo(ticker, period)
        if asset_id:
            self.status_label.config(text=f"Тикер {ticker} загружен!", foreground="green")
            self.update_ticker_list()
        else:
            self.status_label.config(text="Ошибка загрузки", foreground="red")

    def load_from_csv(self):
        filepath = filedialog.askopenfilename(filetypes=[("CSV files", "*.csv")])
        if filepath:
            self.status_label.config(text=f"Загружаем CSV...")
            self.root.update()
            load_from_csv(filepath)
            self.status_label.config(text="CSV загружен!", foreground="green")
            self.update_ticker_list()

    def update_ticker_list(self):
        """обновляет выпадающий список тикеров во вкладке бэктест"""
        tickers = get_tickers()
        self.ticker_combo['values'] = tickers
        if tickers:
            self.ticker_combo.set(tickers[0])

    # --- "бэктест" ---
    def setup_backtest_tab(self):
        # выбор тикера
        ttk.Label(self.frame_backtest, text="Тикер:").grid(row=0, column=0, padx=5, pady=5, sticky='w')
        self.ticker_combo = ttk.Combobox(self.frame_backtest, width=10)
        self.ticker_combo.grid(row=0, column=1, padx=5, pady=5)
        self.update_ticker_list()

        # выбор стратегии
        ttk.Label(self.frame_backtest, text="Стратегия:").grid(row=1, column=0, padx=5, pady=5, sticky='w')
        self.strategy_combo = ttk.Combobox(self.frame_backtest, values=[], width=28, state="readonly")
        self.strategy_combo.grid(row=1, column=1, padx=5, pady=5)
        self.strategy_combo.bind('<<ComboboxSelected>>', self.show_strategy_params)
        ttk.Button(self.frame_backtest, text="Обновить", command=self.refresh_strategy_options).grid(
            row=1, column=2, padx=5, pady=5)

        # параметры стратегии (будут динамически меняться)
        self.strategy_params_frame = ttk.Frame(self.frame_backtest)
        self.strategy_params_frame.grid(row=2, column=0, columnspan=3, padx=5, pady=5)

        # стартовый капитал
        ttk.Label(self.frame_backtest, text="Стартовый капитал:").grid(row=3, column=0, padx=5, pady=5, sticky='w')
        self.cash_entry = ttk.Entry(self.frame_backtest, width=10)
        self.cash_entry.grid(row=3, column=1, padx=5, pady=5)
        self.cash_entry.insert(0, "10000")

        # размер позиции
        ttk.Label(self.frame_backtest, text="Размер позиции:").grid(row=4, column=0, padx=5, pady=5, sticky='w')
        self.quantity_entry = ttk.Entry(self.frame_backtest, width=10)
        self.quantity_entry.grid(row=4, column=1, padx=5, pady=5)
        self.quantity_entry.insert(0, "1")

        # кнопка запуска
        self.btn_run = ttk.Button(self.frame_backtest, text="Запустить бэктест", command=self.run_backtest_gui)
        self.btn_run.grid(row=5, column=0, columnspan=2, pady=10)

        self.refresh_strategy_options()  # список стратегий из БД

    def refresh_strategy_options(self):
        """заполнить список стратегий из таблицы strategies"""
        try:
            rows = list_strategies()
        except Exception as error:
            messagebox.showerror("Ошибка", f"Не удалось прочитать стратегии:\n{error}")
            return
        self.strategy_options = {name: (strategy_id, strategy_type)
                                 for strategy_id, name, strategy_type, _desc, _author, _count in rows}
        names = list(self.strategy_options.keys())
        self.strategy_combo["values"] = names
        current = self.strategy_combo.get()
        if names:
            self.strategy_combo.set(current if current in names else names[0])
        self.show_strategy_params()

    def show_strategy_params(self, event=None):
        """показывает поля ввода параметров выбранной стратегии из БД"""
        for widget in self.strategy_params_frame.winfo_children():
            widget.destroy()
        self.param_entries = {}

        name = self.strategy_combo.get()
        option = getattr(self, "strategy_options", {}).get(name)
        if not option:
            return
        strategy_id, _strategy_type = option
        try:
            params = get_strategy_parameters(strategy_id)
        except Exception as error:
            messagebox.showerror("Ошибка", f"Не удалось прочитать параметры:\n{error}")
            return

        for param_name, param_value in params.items():
            ttk.Label(self.strategy_params_frame, text=f"{param_name}:").pack(side="left", padx=(0, 2))
            entry = ttk.Entry(self.strategy_params_frame, width=7)
            entry.insert(0, str(param_value))
            entry.pack(side="left", padx=(0, 10))
            self.param_entries[param_name] = entry

    def run_backtest_gui(self):
        """запускает бэктест и показывает результаты в третьей вкладке"""
        ticker = self.ticker_combo.get()
        strategy_name = self.strategy_combo.get()
        option = getattr(self, "strategy_options", {}).get(strategy_name)
        if not option:
            messagebox.showerror("Ошибка", "Выбери стратегию из списка")
            return
        strategy_id, strategy_type = option

        cash = float(self.cash_entry.get())
        quantity = int(self.quantity_entry.get())
        strategy_class = STRATEGY_CLASS_BY_TYPE.get(strategy_type)
        if strategy_class is None:
            messagebox.showerror("Ошибка", f"Нет класса для типа стратегии {strategy_type}")
            return

        try:
            strategy_kwargs = {name: int(entry.get()) for name, entry in self.param_entries.items()}
        except ValueError:
            messagebox.showerror("Ошибка", "Параметры стратегии должны быть целыми числами")
            return

        # запускаем бэктест
        self.status_label.config(text="Бэктест запущен...")
        self.root.update()

        run_id = run_backtest(ticker, strategy_class, initial_cash=cash, quantity=quantity,
                              user_login=self.user["login"], strategy_id=strategy_id,
                              strategy_name=strategy_name, **strategy_kwargs)
        if run_id is None:
            messagebox.showerror("Ошибка", f"Нет данных для {ticker}")
            return

        # получаем метрики
        metrics = strategy_metrics(run_id)

        # обновляем результаты и историю прогонов
        self.show_results(ticker, run_id, metrics["equity_change"], metrics["max_drawdown"],
                          metrics["trades"], metrics["turnover"])
        self.refresh_runs()

    def setup_runs_tab(self):
        """таблица прогонов: данные берутся из представлений v_runs и v_run_results"""
        top = ttk.Frame(self.frame_runs)
        top.pack(fill="x", padx=10, pady=(10, 4))
        ttk.Label(top, text="История прогонов (представления v_runs и v_run_results)",
                  font=("Arial", 11, "bold")).pack(side="left")
        ttk.Button(top, text="Обновить", command=self.refresh_runs).pack(side="right")
        ttk.Button(top, text="Показать на графике", command=self.open_selected_run).pack(side="right", padx=6)

        search_row = ttk.Frame(self.frame_runs)
        search_row.pack(fill="x", padx=10, pady=(0, 6))
        ttk.Label(search_row, text="Поиск (логин, стратегия, тикер):").pack(side="left")
        self.runs_search_entry = ttk.Entry(search_row, width=30)
        self.runs_search_entry.pack(side="left", padx=6)
        self.runs_search_entry.bind("<Return>", lambda event: self.refresh_runs())
        ttk.Button(search_row, text="Найти", command=self.refresh_runs).pack(side="left")
        ttk.Button(search_row, text="Сброс", command=self.clear_runs_search).pack(side="left", padx=6)

        columns = ("run_id", "login", "strategy", "ticker", "period", "initial_cash", "trades", "equity_change")
        headers = {"run_id": "№", "login": "Пользователь", "strategy": "Стратегия", "ticker": "Актив",
                   "period": "Период", "initial_cash": "Капитал", "trades": "Сделок",
                   "equity_change": "Итог"}
        widths = {"run_id": 50, "login": 100, "strategy": 150, "ticker": 80, "period": 190,
                  "initial_cash": 90, "trades": 70, "equity_change": 100}

        wrap = ttk.Frame(self.frame_runs)
        wrap.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.runs_tree = ttk.Treeview(wrap, columns=columns, show="headings", selectmode="browse")
        for col in columns:
            self.runs_tree.heading(col, text=headers[col])
            self.runs_tree.column(col, width=widths[col], anchor="center" if col != "strategy" else "w")

        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.runs_tree.yview)
        self.runs_tree.configure(yscrollcommand=scroll.set)
        self.runs_tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.runs_tree.bind("<Double-1>", lambda event: self.open_selected_run())
        self.refresh_runs()

    def refresh_runs(self):
        """перечитать прогоны из представлений (с поиском)"""
        for row in self.runs_tree.get_children():
            self.runs_tree.delete(row)
        search = self.runs_search_entry.get().strip() if hasattr(self, "runs_search_entry") else ""
        try:
            rows = get_runs(200, search=search or None)
        except Exception as error:
            messagebox.showerror("Ошибка", f"Не удалось прочитать прогоны:\n{error}")
            return
        for run_id, login, strategy, ticker, start, end, cash, trades, change in rows:
            self.runs_tree.insert("", "end", values=(
                run_id, login, strategy, ticker,
                f"{start:%d.%m.%Y} – {end:%d.%m.%Y}",
                f"{float(cash):,.0f}",
                trades, f"{float(change or 0):,.2f}",
            ))
        if hasattr(self, "status_label"):
            self.status_label.config(text=f"Прогонов в таблице: {len(rows)}", foreground="gray")

    def clear_runs_search(self):
        """сбросить поиск и показать все прогоны"""
        if hasattr(self, "runs_search_entry"):
            self.runs_search_entry.delete(0, "end")
        self.refresh_runs()

    def open_selected_run(self):
        """показать выбранный прогон на графике во вкладке «Результаты»"""
        selected = self.runs_tree.selection()
        if not selected:
            messagebox.showinfo("Прогоны", "Выбери прогон в таблице")
            return
        run_id = int(self.runs_tree.item(selected[0], "values")[0])
        card = get_run_card(run_id)
        if not card:
            return
        metrics = strategy_metrics(run_id)
        self.show_results(card[3], run_id, metrics["equity_change"], metrics["max_drawdown"],
                          metrics["trades"], metrics["turnover"])
        self.notebook.select(self.frame_results)

    def setup_results_tab(self):
        ttk.Label(self.frame_results, text="Результаты появятся здесь после запуска бэктеста",
                  font=('Arial', 12)).pack(pady=20)

    def show_results(self, ticker, run_id, equity_change, dd, trades_count=0, turnover=0.0):
        """отображает график и метрики во вкладке результаты"""
        # очищаем старые виджеты
        for widget in self.frame_results.winfo_children():
            widget.destroy()

        # данные прогона
        equity_rows = get_equity_curve(run_id)
        trades = get_trades(run_id)
        quotes_sma = get_quotes_with_sma(ticker)

        fig, (ax_price, ax_equity) = plt.subplots(
            2, 1, figsize=(10, 7), sharex=True,
            gridspec_kw={"height_ratios": [2, 1]},
        )

        # верхний график: цена и сделки
        q_times = [row[0] for row in quotes_sma]
        prices = [float(row[1]) for row in quotes_sma]
        ax_price.plot(q_times, prices, color="#333333", linewidth=0.8, label="Цена")

        buy_times = [t[0] for t in trades if t[1] == "BUY"]
        buy_prices = [float(t[3]) for t in trades if t[1] == "BUY"]
        sell_times = [t[0] for t in trades if t[1] == "SELL"]
        sell_prices = [float(t[3]) for t in trades if t[1] == "SELL"]
        # при сотнях сделок крупные маркеры превращают график в кашу
        marker_size = 45 if len(trades) <= 120 else 14
        ax_price.scatter(buy_times, buy_prices, marker="^", color="#2e7d32", s=marker_size, label="Покупка")
        ax_price.scatter(sell_times, sell_prices, marker="v", color="#c62828", s=marker_size, label="Продажа")
        ax_price.set_title(f"{ticker}: цена и сделки прогона №{run_id}")
        ax_price.set_ylabel("Цена")
        ax_price.grid(alpha=0.25)
        ax_price.legend(loc="upper left")

        # если диапазон цены узкий, добавляем поля, чтобы линия не липла к краям
        if prices:
            low, high = min(prices), max(prices)
            pad = max((high - low) * 0.08, abs(sum(prices) / len(prices)) * 0.005, 0.01)
            ax_price.set_ylim(low - pad, high + pad)
            ax_price.yaxis.set_major_locator(MaxNLocator(nbins=6))
        if not trades:
            ax_price.text(0.01, 0.98, "Сделок нет: стратегия не дала сигналов",
                          transform=ax_price.transAxes, va="top", fontsize=9, color="#777")

        # нижний график: капитал
        eq_times = [row[0] for row in equity_rows]
        eq_values = [float(row[1]) for row in equity_rows]
        ax_equity.plot(eq_times, eq_values, color="#1565c0", linewidth=1.6, label="Капитал")
        ax_equity.axhline(eq_values[0] if eq_values else 0, color="#9e9e9e",
                          linestyle="--", linewidth=1, label="Стартовый капитал")
        ax_equity.set_title("Кривая капитала")
        ax_equity.set_xlabel("Время")
        ax_equity.set_ylabel("Капитал")
        ax_equity.grid(alpha=0.25)
        ax_equity.legend(loc="upper left")
        if eq_values:
            low, high = min(eq_values), max(eq_values)
            pad = max((high - low) * 0.1, abs(sum(eq_values) / len(eq_values)) * 0.002, 1)
            ax_equity.set_ylim(low - pad, high + pad)
            ax_equity.yaxis.set_major_locator(MaxNLocator(nbins=5))

        for ax in (ax_price, ax_equity):
            for label in ax.get_xticklabels():
                label.set_rotation(25)
                label.set_ha("right")

        fig.tight_layout()

        # метрики — до графика и с side="bottom", иначе вторая строка
        # уезжает за нижний край окна и её не видно
        metrics_text = (
            f"Прогон №{run_id}   |   сделок: {trades_count}   |   оборот: {turnover:,.2f}\n"
            f"Прибыль (изменение капитала): {equity_change:,.2f}   |   "
            f"максимальная просадка: {dd:.2f}%"
        )
        ttk.Label(self.frame_results, text=metrics_text, font=('Arial', 12),
                  anchor="w", justify="left").pack(side="bottom", fill="x", padx=10, pady=(2, 10))

        canvas = FigureCanvasTkAgg(fig, self.frame_results)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=(6, 2))

    def logout(self):
        """выйти из аккаунта, не закрывая приложение: снова показать вход"""
        try:
            log_action(self.user["id"], "LOGOUT", None, None,
                       f"Выход из системы: {self.user['login']}")
        except Exception:
            pass

        for child in self.root.winfo_children():
            child.destroy()
        self.root.withdraw()

        login = LoginDialog(self.root)
        self.root.wait_window(login)

        if login.user:
            self.root.deiconify()
            BacktestingApp(self.root, login.user)
        else:
            self.root.destroy()

    def on_close(self):
        """записать выход в журнал и закрыть окно"""
        try:
            log_action(self.user["id"], "LOGOUT", None, None,
                       f"Выход из системы: {self.user['login']}")
        except Exception:
            pass
        self.root.destroy()