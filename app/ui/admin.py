"""Администрирование: пользователи и журнал действий."""
import tkinter as tk
from tkinter import messagebox, ttk

import psycopg2

from app.db.admin import list_action_types, list_audit_logs, list_logins
from app.db.auth import create_user, list_roles, list_users, update_user_role


def _show_error(parent, error, action: str):
    if isinstance(error, psycopg2.errors.UniqueViolation):
        messagebox.showerror("Ошибка", "Пользователь с таким логином уже существует.", parent=parent)
    elif isinstance(error, psycopg2.errors.ForeignKeyViolation):
        messagebox.showerror("Ошибка", f"Нельзя {action}: есть связанные записи.", parent=parent)
    else:
        messagebox.showerror("Ошибка", str(error), parent=parent)


class UsersTab(ttk.Frame):
    def __init__(self, parent, actor_id: int):
        super().__init__(parent, padding=10)
        self.actor_id = actor_id
        self._build()
        self.refresh()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 6))
        ttk.Label(top, text="Пользователи", font=("Arial", 12, "bold")).pack(side="left")
        ttk.Button(top, text="Обновить", command=self.refresh).pack(side="right")

        columns = ("id", "login", "role", "runs", "last_run")
        headers = {"id": "№", "login": "Логин", "role": "Роль", "runs": "Прогонов", "last_run": "Последний прогон"}
        widths = {"id": 45, "login": 170, "role": 120, "runs": 90, "last_run": 160}

        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=columns, show="headings", selectmode="browse")
        for col in columns:
            self.tree.heading(col, text=headers[col])
            self.tree.column(col, width=widths[col], anchor="center" if col != "login" else "w")
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        form = ttk.LabelFrame(self, text="Новый пользователь / смена роли", padding=8)
        form.pack(fill="x", pady=(8, 0))

        ttk.Label(form, text="Логин:").grid(row=0, column=0, sticky="w", padx=4, pady=3)
        self.login_entry = ttk.Entry(form, width=22)
        self.login_entry.grid(row=0, column=1, sticky="w", padx=4, pady=3)

        ttk.Label(form, text="Пароль:").grid(row=0, column=2, sticky="w", padx=4, pady=3)
        self.password_entry = ttk.Entry(form, width=22, show="*")
        self.password_entry.grid(row=0, column=3, sticky="w", padx=4, pady=3)

        ttk.Label(form, text="Роль:").grid(row=1, column=0, sticky="w", padx=4, pady=3)
        self.role_combo = ttk.Combobox(form, values=list_roles(), state="readonly", width=20)
        self.role_combo.grid(row=1, column=1, sticky="w", padx=4, pady=3)
        if self.role_combo["values"]:
            self.role_combo.set(self.role_combo["values"][0])

        ttk.Label(form, text="Email:").grid(row=1, column=2, sticky="w", padx=4, pady=3)
        self.email_entry = ttk.Entry(form, width=22)
        self.email_entry.grid(row=1, column=3, sticky="w", padx=4, pady=3)

        buttons = ttk.Frame(form)
        buttons.grid(row=2, column=0, columnspan=4, pady=(8, 0))
        ttk.Button(buttons, text="Создать", command=self.add).pack(side="left", padx=4)
        ttk.Button(buttons, text="Сменить роль", command=self.change_role).pack(side="left", padx=4)
        ttk.Button(buttons, text="Очистить", command=self.clear).pack(side="left", padx=4)

    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        try:
            for user_id, login, role, runs_count, last_run in list_users():
                self.tree.insert("", "end", values=(
                    user_id, login, role, runs_count,
                    last_run.strftime("%d.%m.%Y %H:%M") if last_run else "—",
                ))
        except Exception as error:
            _show_error(self, error, "прочитать пользователей")

    def on_select(self, event=None):
        selected = self.tree.selection()
        if not selected:
            return
        values = self.tree.item(selected[0], "values")
        self.login_entry.delete(0, "end")
        self.login_entry.insert(0, values[1])
        self.role_combo.set(values[2])
        self.password_entry.delete(0, "end")
        self.email_entry.delete(0, "end")

    def add(self):
        try:
            create_user(self.login_entry.get(), self.password_entry.get(),
                        self.role_combo.get(), self.email_entry.get(), self.actor_id)
        except Exception as error:
            _show_error(self, error, "создать пользователя")
            return
        self.clear()
        self.refresh()

    def change_role(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("Пользователи", "Выбери пользователя в таблице", parent=self)
            return
        user_id = int(self.tree.item(selected[0], "values")[0])
        try:
            update_user_role(user_id, self.role_combo.get(), self.actor_id)
        except Exception as error:
            _show_error(self, error, "сменить роль")
            return
        self.refresh()

    def clear(self):
        self.login_entry.delete(0, "end")
        self.password_entry.delete(0, "end")
        self.email_entry.delete(0, "end")
        if self.role_combo["values"]:
            self.role_combo.set(self.role_combo["values"][0])
        self.tree.selection_remove(*self.tree.selection())


class JournalTab(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, padding=10)
        self._build()
        self.refresh()

    def _build(self):
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 6))
        ttk.Label(top, text="Журнал действий", font=("Arial", 12, "bold")).pack(side="left")
        ttk.Button(top, text="Обновить", command=self.refresh).pack(side="right")

        filters = ttk.Frame(self)
        filters.pack(fill="x", pady=(0, 6))
        ttk.Label(filters, text="Пользователь:").pack(side="left", padx=(0, 4))
        self.login_combo = ttk.Combobox(filters, values=["Все"] + list_logins(), state="readonly", width=18)
        self.login_combo.pack(side="left", padx=(0, 12))
        self.login_combo.set("Все")

        ttk.Label(filters, text="Действие:").pack(side="left", padx=(0, 4))
        self.action_combo = ttk.Combobox(filters, values=["Все"] + list_action_types(), state="readonly", width=18)
        self.action_combo.pack(side="left", padx=(0, 12))
        self.action_combo.set("Все")

        ttk.Button(filters, text="Применить", command=self.refresh).pack(side="left")

        columns = ("id", "time", "login", "action", "entity", "entity_id", "description")
        headers = {"id": "№", "time": "Время", "login": "Пользователь", "action": "Действие",
                   "entity": "Объект", "entity_id": "ID", "description": "Описание"}
        widths = {"id": 45, "time": 135, "login": 110, "action": 110, "entity": 110,
                  "entity_id": 55, "description": 330}

        wrap = ttk.Frame(self)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=columns, show="headings", selectmode="browse")
        for col in columns:
            self.tree.heading(col, text=headers[col])
            self.tree.column(col, width=widths[col], anchor="center" if col not in ("description",) else "w")
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def refresh(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        login = self.login_combo.get()
        action = self.action_combo.get()
        try:
            rows = list_audit_logs(
                login=None if login in ("", "Все") else login,
                action_type=None if action in ("", "Все") else action,
            )
        except Exception as error:
            _show_error(self, error, "прочитать журнал")
            return
        for log_id, logged_at, login_name, action_type, entity, entity_id, description in rows:
            self.tree.insert("", "end", values=(
                log_id,
                logged_at.strftime("%d.%m.%Y %H:%M"),
                login_name,
                action_type,
                entity,
                entity_id,
                description,
            ))
