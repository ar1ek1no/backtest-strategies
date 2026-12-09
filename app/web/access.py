"""Права доступа и понятные сообщения об ошибках базы.

Роли проекта: admin — всё; analyst — данные и справочники; trader — данные и прогоны;
viewer — только просмотр прогонов. Правила те же, что были в tkinter-версии.
"""
from functools import wraps

from flask import flash, redirect, request, session, url_for

DATA_ROLES = ("admin", "analyst", "trader")
CATALOG_ROLES = ("admin", "analyst")


def current_user():
    """пользователь из сессии или None"""
    return session.get("user")


def login_required(view):
    """пускать только вошедших"""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapper


def roles_required(*roles):
    """пускать только перечисленные роли"""

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                return redirect(url_for("auth.login", next=request.path))
            if user["role"] not in roles:
                flash("Недостаточно прав: раздел доступен ролям " + ", ".join(roles), "err")
                return redirect(url_for("runs.list"))
            return view(*args, **kwargs)

        return wrapper

    return decorator


def flash_db_error(error, action):
    """человеческий текст вместо стека — как в tkinter-версии"""
    import psycopg2

    if isinstance(error, psycopg2.errors.ForeignKeyViolation):
        flash(
            f"Нельзя {action}: запись используется в других таблицах "
            f"(ограничение RESTRICT).",
            "err",
        )
    elif isinstance(error, psycopg2.errors.UniqueViolation):
        flash("Такая запись уже есть: имя и тикер должны быть уникальными.", "err")
    elif isinstance(error, psycopg2.errors.CheckViolation):
        flash("Данные не проходят проверку ограничений (CHECK).", "err")
    else:
        flash(str(error), "err")
