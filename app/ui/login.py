"""Окно входа в приложение."""
import tkinter as tk
from tkinter import messagebox, ttk

from app.db.auth import authenticate


class LoginDialog(tk.Toplevel):
    """Небольшое окно: логин, пароль, вход. После успеха в self.user лежит словарь."""

    def __init__(self, parent):
        super().__init__(parent)
        self.user = None
        self.parent = parent

        self.title("Вход — Лаборатория трейдера")
        self.resizable(False, False)
        self.grab_set()

        frame = ttk.Frame(self, padding=18)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Лаборатория трейдера", font=("Arial", 14, "bold")).grid(
            row=0, column=0, columnspan=2, pady=(0, 14)
        )
        ttk.Label(frame, text="Логин:").grid(row=1, column=0, sticky="w", pady=4)
        self.login_entry = ttk.Entry(frame, width=26)
        self.login_entry.grid(row=1, column=1, pady=4)
        self.login_entry.insert(0, "nadin")

        ttk.Label(frame, text="Пароль:").grid(row=2, column=0, sticky="w", pady=4)
        self.password_entry = ttk.Entry(frame, width=26, show="*")
        self.password_entry.grid(row=2, column=1, pady=4)

        ttk.Label(
            frame,
            text="Роли: admin — всё, analyst — работа, viewer — просмотр",
            foreground="gray",
        ).grid(row=3, column=0, columnspan=2, pady=(8, 12))

        buttons = ttk.Frame(frame)
        buttons.grid(row=4, column=0, columnspan=2)
        ttk.Button(buttons, text="Войти", command=self.try_login).pack(side="left", padx=4)
        ttk.Button(buttons, text="Выход", command=self.cancel).pack(side="left", padx=4)

        self.bind("<Return>", lambda event: self.try_login())
        self.bind("<Escape>", lambda event: self.cancel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)

        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        x = (self.winfo_screenwidth() - width) // 2
        y = (self.winfo_screenheight() - height) // 2
        self.geometry(f"+{x}+{y}")

        # На Windows дочернее окно может остаться позади других приложений.
        # Поднимаем его наверх на пару секунд, чтобы окно входа точно было видно.
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(400, lambda: self.attributes("-topmost", False))
        self.password_entry.focus_set()

    def try_login(self):
        login = self.login_entry.get().strip()
        password = self.password_entry.get()

        if not login or not password:
            messagebox.showwarning("Вход", "Введите логин и пароль", parent=self)
            return

        user = authenticate(login, password)
        if not user:
            messagebox.showerror("Вход", "Неверный логин или пароль", parent=self)
            self.password_entry.delete(0, "end")
            self.password_entry.focus_set()
            return

        self.user = user
        self.destroy()

    def cancel(self):
        self.user = None
        self.destroy()
