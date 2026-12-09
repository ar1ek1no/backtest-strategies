"""Flask-приложение «Лаборатория трейдера».

Тот же функционал, что был в tkinter-окне, но в браузере:
прогоны из представлений, запуск бэктеста, данные, справочники, администрирование.
"""
import os

import psycopg2
from flask import Flask, render_template, session

from .access import CATALOG_ROLES, DATA_ROLES


def create_app():
    """собрать приложение: настройки, фильтры шаблонов, маршруты"""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.update(
        SECRET_KEY=os.environ.get("BACKTEST_SECRET", "backtest-lab-dev-secret"),
        MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    )

    from .routes.admin import bp as admin_bp
    from .routes.auth import bp as auth_bp
    from .routes.catalog import bp as catalog_bp
    from .routes.data import bp as data_bp
    from .routes.runs import bp as runs_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(runs_bp)
    app.register_blueprint(data_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(admin_bp)

    @app.context_processor
    def inject_user():
        """кто вошёл и что ему разрешено — во всех шаблонах"""
        user = session.get("user")
        role = user["role"] if user else None
        return {
            "user": user,
            "can_data": role in DATA_ROLES,
            "can_catalog": role in CATALOG_ROLES,
            "is_admin": role == "admin",
        }

    @app.template_filter("money")
    def money(value, digits=2):
        """1234.5 → 1 234,50"""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return "—"
        text = f"{number:,.{digits}f}"
        return text.replace(",", "\u00a0").replace(".", ",")

    @app.template_filter("qty")
    def qty(value):
        """1.00000000 → 1; 0.5 → 0,5"""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return "—"
        if number == int(number):
            return str(int(number))
        return f"{number:g}".replace(".", ",")

    @app.template_filter("when")
    def when(value, fmt="%d.%m.%Y %H:%M"):
        """дата в человеческом виде"""
        if value is None:
            return "—"
        if hasattr(value, "strftime"):
            return value.strftime(fmt)
        return str(value)

    @app.template_filter("signed")
    def signed(value, digits=2):
        """число со знаком: +1 234,50 / −12,00"""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return "—"
        text = money(abs(number), digits)
        return ("+" if number >= 0 else "−") + text

    @app.after_request
    def no_store(response):
        """html не кэшируем: иначе браузер отдаёт 304 и правки «не видны»"""
        if response.mimetype == "text/html":
            response.headers["Cache-Control"] = "no-store, max-age=0"
        return response

    @app.errorhandler(psycopg2.Error)
    def database_error(error):
        """падение базы — понятная страница, а не трассировка"""
        return render_template("error.html", message=str(error).strip()), 500

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404

    return app
