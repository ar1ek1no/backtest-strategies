"""Вход и выход: те же действия, что в tkinter-диалоге, но через форму."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from app.db.auth import authenticate
from app.db.connection import log_action
from app.web.access import flash_db_error

bp = Blueprint("auth", __name__)


def _safe_next(target):
    """разрешаем только локальный путь: //evil.com и http://… отсекаем"""
    target = (target or "").strip()
    if not target.startswith("/") or target.startswith("//"):
        return ""
    return target


@bp.route("/login", methods=["GET", "POST"])
def login():
    """вход по логину и паролю"""
    if session.get("user"):
        return redirect(url_for("runs.list"))

    next_url = _safe_next(request.values.get("next", ""))

    if request.method == "POST":
        login_value = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        try:
            user = authenticate(login_value, password)
        except Exception as error:  # база недоступна — показать причину, не стек
            flash_db_error(error, "войти")
            return render_template("login.html", next_url=next_url, login_value=login_value)

        if user:
            session["user"] = user
            log_action(user["id"], "LOGIN", None, None, f"Вход в систему: {user['login']}")
            return redirect(next_url or url_for("runs.list"))

        flash("Неверный логин или пароль", "err")
        return render_template("login.html", next_url=next_url, login_value=login_value)

    return render_template("login.html", next_url=next_url, login_value="")


@bp.route("/logout", methods=["POST"])
def logout():
    """выход: пишем в журнал и очищаем сессию"""
    user = session.get("user")
    if user:
        try:
            log_action(user["id"], "LOGOUT", None, None, f"Выход из системы: {user['login']}")
        except Exception:
            pass
    session.clear()
    flash("Вы вышли из системы", "ok")
    return redirect(url_for("auth.login"))
