"""Данные: загрузка котировок из Yahoo и из CSV-файла."""
import os
import tempfile

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.db.connection import (download_from_yahoo, get_assets_with_quote_counts,
                               load_from_csv)
from app.web.access import DATA_ROLES, roles_required

bp = Blueprint("data", __name__)

PERIODS = ["5d", "1mo", "3mo", "6mo", "1y", "2y", "5y"]


@bp.route("/data", methods=["GET", "POST"])
@roles_required(*DATA_ROLES)
def index():
    """загрузка котировок: тикер и период, либо файл CSV"""
    if request.method == "POST":
        action = request.form.get("action")

        if action == "yahoo":
            ticker = request.form.get("ticker", "").strip().upper()
            period = request.form.get("period", "1y")
            if not ticker:
                flash("Введи тикер, например AAPL", "err")
            elif period not in PERIODS:
                flash("Неизвестный период, доступны: " + ", ".join(PERIODS), "err")
            else:
                try:
                    asset_id = download_from_yahoo(ticker, period)
                except Exception as error:
                    flash(f"Загрузка {ticker} не удалась: {error}", "err")
                else:
                    if asset_id:
                        flash(f"Котировки {ticker} за {period} загружены", "ok")
                    else:
                        flash(f"Не удалось загрузить {ticker}", "err")

        elif action == "csv":
            uploaded = request.files.get("csv")
            if not uploaded or not uploaded.filename:
                flash("Выбери CSV-файл", "err")
            else:
                handle, path = tempfile.mkstemp(suffix=".csv")
                os.close(handle)
                try:
                    uploaded.save(path)
                    load_from_csv(path)
                except Exception as error:
                    flash(f"CSV не загрузился: {error}", "err")
                else:
                    flash(f"Файл {uploaded.filename} загружен", "ok")
                finally:
                    if os.path.exists(path):
                        os.unlink(path)

        return redirect(url_for("data.index"))

    return render_template(
        "data.html",
        periods=PERIODS,
        default_period="1y",
        assets=get_assets_with_quote_counts(),
        tickers=get_tickers_safe(),
    )


def get_tickers_safe():
    """список тикеров отдельно, чтобы одна ошибка не ломала всю страницу"""
    from app.db.connection import get_tickers

    try:
        return get_tickers()
    except Exception:
        return []
