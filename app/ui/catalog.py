"""Вкладки «Стратегии» и «Активы»: таблица + форма + CRUD."""
import tkinter as tk
from tkinter import messagebox, ttk

import psycopg2

from app.db.catalog import (ASSET_TYPES, STRATEGY_TYPES, create_asset, create_strategy,
                            default_parameters, delete_asset, delete_strategy,
                            get_strategy_parameters, is_strategy_name_taken, list_assets,
                            list_strategies, update_asset, update_strategy)


def _selected_id(tree):
    selected = tree.selection()
    if not selected:
        return None
    return int(tree.item(selected[0], "values")[0])


def _show_db_error(parent, error, action: str):
    """Понятный текст вместо стека."""
    if isinstance(error, psycopg2.errors.ForeignKeyViolation):
        messagebox.showerror(
            "Ошибка",
            f"Нельзя {action}: запись используется в других таблицах (ограничение RESTRICT).",
            parent=parent,
        )
    elif isinstance(error, psycopg2.errors.UniqueViolation):
        messagebox.showerror("Ошибка", "Такая запись уже есть: имя или тикер должны быть уникальными.", parent=parent)
    elif isinstance(error, psycopg2.errors.CheckViolation):
        messagebox.showerror("Ошибка", "Данные не проходят проверку ограничений (CHECK).", parent=parent)
    else:
        messagebox.showerror("Ошибка", str(error), parent=parent)


class StrategiesTab(ttk.Frame):
    def __init__(self, parent, actor_id: int):
        super().__init__(parent, padding=10)
        self.actor_id = actor_id
        self._build()
        self.refresh()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 6))
        ttk.Label(top, text="Стратегии", font=("Arial", 12, "bold")).pack(side="left")
        ttk.Button(top, text="Обновить", command=self.refresh).pack(side="right")

        columns = ("id", "name", "type", "author", "params")
        headers = {"id": "№", "name": "Название", "type": "Тип", "author": "Автор", "params": "Параметров"}
        widths = {"id": 45, "name": 230, "type": 100, "author": 110, "params": 90}

        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=columns, show="headings", selectmode="browse")
        for col in columns:
            self.tree.heading(col, text=headers[col])
            self.tree.column(col, width=widths[col], anchor="center" if col != "name" else "w")
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        form = ttk.LabelFrame(self, text="Данные стратегии", padding=8)
        form.pack(fill="x", pady=(8, 0))

        ttk.Label(form, text="Название:").grid(row=0, column=0, sticky="w", padx=4, pady=3)
        self.name_entry = ttk.Entry(form, width=38)
        self.name_entry.grid(row=0, column=1, sticky="w", padx=4, pady=3)

        ttk.Label(form, text="Тип:").grid(row=0, column=2, sticky="w", padx=4, pady=3)
        self.type_combo = ttk.Combobox(form, values=STRATEGY_TYPES, state="readonly", width=12)
        self.type_combo.grid(row=0, column=3, sticky="w", padx=4, pady=3)
        self.type_combo.set("SMA")
        self.type_combo.bind("<<ComboboxSelected>>", self.on_type_change)

        ttk.Label(form, text="Описание:").grid(row=1, column=0, sticky="nw", padx=4, pady=3)
        self.description_entry = ttk.Entry(form, width=70)
        self.description_entry.grid(row=1, column=1, columnspan=3, sticky="we", padx=4, pady=3)

        ttk.Label(form, text="Параметры:").grid(row=2, column=0, sticky="nw", padx=4, pady=3)
        self.param_frame = ttk.Frame(form)
        self.param_frame.grid(row=2, column=1, columnspan=3, sticky="w", padx=4, pady=3)
        self.param_entries = {}
        self._build_param_fields()

        buttons = ttk.Frame(form)
        buttons.grid(row=3, column=0, columnspan=4, pady=(8, 0))
        ttk.Button(buttons, text="Добавить", command=self.add).pack(side="left", padx=4)
        ttk.Button(buttons, text="Сохранить", command=self.save).pack(side="left", padx=4)
        ttk.Button(buttons, text="Удалить", command=self.delete).pack(side="left", padx=4)
        ttk.Button(buttons, text="Очистить", command=self.clear).pack(side="left", padx=4)

    def _build_param_fields(self, values=None):
        """поля параметров зависят от типа стратегии"""
        for widget in self.param_frame.winfo_children():
            widget.destroy()
        self.param_entries = {}
        params = values if values is not None else default_parameters(self.type_combo.get())
        for name, default in params.items():
            ttk.Label(self.param_frame, text=f"{name}:").pack(side="left", padx=(0, 2))
            entry = ttk.Entry(self.param_frame, width=8)
            entry.insert(0, str(default))
            entry.pack(side="left", padx=(0, 10))
            self.param_entries[name] = entry

    def on_type_change(self, event=None):
        self._build_param_fields()

    def _collect_parameters(self):
        return {name: entry.get().strip() for name, entry in self.param_entries.items()}

    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        try:
            for strategy_id, name, strategy_type, _description, author, params_count in list_strategies():
                self.tree.insert("", "end", values=(strategy_id, name, strategy_type, author, params_count))
        except Exception as error:
            _show_db_error(self, error, "прочитать стратегии")

    def on_select(self, event=None):
        selected = self.tree.selection()
        if not selected:
            return
        values = self.tree.item(selected[0], "values")
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, values[1])
        self.type_combo.set(values[2])
        # описание берём отдельным запросом, чтобы не тащить его в таблицу
        try:
            from app.db.connection import _fetch

            rows = _fetch("SELECT coalesce(description, '') FROM strategies WHERE id = %s", (int(values[0]),))
            description = rows[0][0] if rows else ""
        except Exception:
            description = ""
        self.description_entry.delete(0, "end")
        self.description_entry.insert(0, description)
        self._build_param_fields(get_strategy_parameters(int(values[0])))

    def add(self):
        name = self.name_entry.get().strip()
        if is_strategy_name_taken(name):
            messagebox.showerror("Стратегии", f"Стратегия с названием «{name}» уже есть.", parent=self)
            return
        try:
            create_strategy(name, self.type_combo.get(), self.description_entry.get(),
                            self.actor_id, parameters=self._collect_parameters())
        except Exception as error:
            _show_db_error(self, error, "добавить стратегию")
            return
        self.clear()
        self.refresh()

    def save(self):
        strategy_id = _selected_id(self.tree)
        if strategy_id is None:
            messagebox.showinfo("Стратегии", "Выбери стратегию в таблице", parent=self)
            return
        name = self.name_entry.get().strip()
        if is_strategy_name_taken(name, exclude_id=strategy_id):
            messagebox.showerror("Стратегии", f"Стратегия с названием «{name}» уже есть.", parent=self)
            return
        try:
            update_strategy(strategy_id, name, self.type_combo.get(),
                            self.description_entry.get(), self.actor_id,
                            parameters=self._collect_parameters())
        except Exception as error:
            _show_db_error(self, error, "сохранить стратегию")
            return
        self.refresh()

    def delete(self):
        strategy_id = _selected_id(self.tree)
        if strategy_id is None:
            messagebox.showinfo("Стратегии", "Выбери стратегию в таблице", parent=self)
            return
        if not messagebox.askyesno("Удаление", "Удалить выбранную стратегию?", parent=self):
            return
        try:
            delete_strategy(strategy_id, self.actor_id)
        except Exception as error:
            _show_db_error(self, error, "удалить стратегию")
            return
        self.clear()
        self.refresh()

    def clear(self):
        self.name_entry.delete(0, "end")
        self.description_entry.delete(0, "end")
        self.type_combo.set("SMA")
        self._build_param_fields()
        self.tree.selection_remove(*self.tree.selection())


class AssetsTab(ttk.Frame):
    def __init__(self, parent, actor_id: int):
        super().__init__(parent, padding=10)
        self.actor_id = actor_id
        self._build()
        self.refresh()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 6))
        ttk.Label(top, text="Активы", font=("Arial", 12, "bold")).pack(side="left")
        ttk.Button(top, text="Обновить", command=self.refresh).pack(side="right")

        columns = ("id", "ticker", "name", "type", "currency")
        headers = {"id": "№", "ticker": "Тикер", "name": "Название", "type": "Тип", "currency": "Валюта"}
        widths = {"id": 45, "ticker": 100, "name": 260, "type": 100, "currency": 80}

        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=columns, show="headings", selectmode="browse")
        for col in columns:
            self.tree.heading(col, text=headers[col])
            self.tree.column(col, width=widths[col], anchor="center" if col != "name" else "w")
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        form = ttk.LabelFrame(self, text="Данные актива", padding=8)
        form.pack(fill="x", pady=(8, 0))

        ttk.Label(form, text="Тикер:").grid(row=0, column=0, sticky="w", padx=4, pady=3)
        self.ticker_entry = ttk.Entry(form, width=14)
        self.ticker_entry.grid(row=0, column=1, sticky="w", padx=4, pady=3)

        ttk.Label(form, text="Название:").grid(row=0, column=2, sticky="w", padx=4, pady=3)
        self.name_entry = ttk.Entry(form, width=30)
        self.name_entry.grid(row=0, column=3, sticky="w", padx=4, pady=3)

        ttk.Label(form, text="Тип:").grid(row=1, column=0, sticky="w", padx=4, pady=3)
        self.type_combo = ttk.Combobox(form, values=ASSET_TYPES, state="readonly", width=12)
        self.type_combo.grid(row=1, column=1, sticky="w", padx=4, pady=3)
        self.type_combo.set("STOCK")

        ttk.Label(form, text="Валюта:").grid(row=1, column=2, sticky="w", padx=4, pady=3)
        self.currency_entry = ttk.Entry(form, width=8)
        self.currency_entry.grid(row=1, column=3, sticky="w", padx=4, pady=3)
        self.currency_entry.insert(0, "USD")

        buttons = ttk.Frame(form)
        buttons.grid(row=2, column=0, columnspan=4, pady=(8, 0))
        ttk.Button(buttons, text="Добавить", command=self.add).pack(side="left", padx=4)
        ttk.Button(buttons, text="Сохранить", command=self.save).pack(side="left", padx=4)
        ttk.Button(buttons, text="Удалить", command=self.delete).pack(side="left", padx=4)
        ttk.Button(buttons, text="Очистить", command=self.clear).pack(side="left", padx=4)

    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        try:
            for asset_id, ticker, name, asset_type, currency in list_assets():
                self.tree.insert("", "end", values=(asset_id, ticker, name, asset_type, currency))
        except Exception as error:
            _show_db_error(self, error, "прочитать активы")

    def on_select(self, event=None):
        selected = self.tree.selection()
        if not selected:
            return
        values = self.tree.item(selected[0], "values")
        self.ticker_entry.delete(0, "end")
        self.ticker_entry.insert(0, values[1])
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, values[2])
        self.type_combo.set(values[3])
        self.currency_entry.delete(0, "end")
        self.currency_entry.insert(0, values[4])

    def add(self):
        try:
            create_asset(self.ticker_entry.get(), self.name_entry.get(), self.type_combo.get(),
                         self.currency_entry.get(), self.actor_id)
        except Exception as error:
            _show_db_error(self, error, "добавить актив")
            return
        self.clear()
        self.refresh()

    def save(self):
        asset_id = _selected_id(self.tree)
        if asset_id is None:
            messagebox.showinfo("Активы", "Выбери актив в таблице", parent=self)
            return
        try:
            update_asset(asset_id, self.ticker_entry.get(), self.name_entry.get(),
                         self.type_combo.get(), self.currency_entry.get(), self.actor_id)
        except Exception as error:
            _show_db_error(self, error, "сохранить актив")
            return
        self.refresh()

    def delete(self):
        asset_id = _selected_id(self.tree)
        if asset_id is None:
            messagebox.showinfo("Активы", "Выбери актив в таблице", parent=self)
            return
        if not messagebox.askyesno("Удаление", "Удалить выбранный актив?", parent=self):
            return
        try:
            delete_asset(asset_id, self.actor_id)
        except Exception as error:
            _show_db_error(self, error, "удалить актив")
            return
        self.clear()
        self.refresh()

    def clear(self):
        self.ticker_entry.delete(0, "end")
        self.name_entry.delete(0, "end")
        self.type_combo.set("STOCK")
        self.currency_entry.delete(0, "end")
        self.currency_entry.insert(0, "USD")
        self.tree.selection_remove(*self.tree.selection())
