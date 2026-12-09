"""Прогоны: список из представлений, карточка прогона, запуск бэктеста."""
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)

from app.db.catalog import get_strategy_parameters, list_assets, list_strategies
from app.db.connection import (get_equity_curve, get_quotes_with_sma, get_run_card,
                              get_runs, get_tickers, get_trades)
from app.domain.engine import run_backtest, strategy_metrics
from app.domain.strategy import STRATEGY_CLASS_BY_TYPE
from app.web import charts
from app.web.access import (DATA_ROLES, current_user, flash_db_error,
                            login_required, roles_required)

bp = Blueprint("runs", __name__)

PAGE_SIZE = 15


@bp.route("/")
@bp.route("/runs")
@login_required
def list():
    """таблица прогонов с поиском и страницами: данные из v_runs и v_run_results"""
    search = request.args.get("search", "").strip()
    page = max(request.args.get("page", 1, type=int) or 1, 1)

    rows = get_runs(500, search=search or None)
    pages = max((len(rows) + PAGE_SIZE - 1) // PAGE_SIZE, 1)
    page = min(page, pages)
    chunk = rows[(page - 1) * PAGE_SIZE: page * PAGE_SIZE]

    runs = [
        {
            "run_id": row[0],
            "login": row[1],
            "strategy": row[2],
            "ticker": row[3],
            "start_date": row[4],
            "end_date": row[5],
            "initial_cash": row[6],
            "trades": row[7],
            "equity_change": row[8],
        }
        for row in chunk
    ]

    currencies = {ticker: currency for _id, ticker, _name, _type, currency in list_assets()}
    for run in runs:
        run["currency"] = currencies.get(run["ticker"], "")

    return render_template(
        "runs/list.html",
        runs=runs,
        search=search,
        page=page,
        pages=pages,
        total=len(rows),
        strategies_count=len(list_strategies()),
        assets_count=len(list_assets()),
    )


TRADES_PER_PAGE = 50


@bp.route("/runs/<int:run_id>")
@login_required
def detail(run_id):
    """карточка прогона: метрики, два графика и сделки с пагинацией"""
    card = get_run_card(run_id)
    if not card:
        abort(404)

    _run_id, login_name, strategy, ticker, start_date, end_date, initial_cash = card

    try:
        metrics = strategy_metrics(run_id)
    except Exception as error:
        flash_db_error(error, "посчитать метрики")
        metrics = {"equity_change": None, "max_drawdown": None, "trades": 0, "turnover": None}

    equity_rows = get_equity_curve(run_id)
    trades = get_trades(run_id)
    quotes = get_quotes_with_sma(ticker)

    final_equity = None
    if equity_rows:
        final_equity = equity_rows[-1][1]

    currency = ""
    for _id, asset_ticker, _name, _type, asset_currency in list_assets():
        if asset_ticker == ticker:
            currency = asset_currency
            break

    total_trades = len(trades)
    pages = max((total_trades + TRADES_PER_PAGE - 1) // TRADES_PER_PAGE, 1)
    page = min(max(request.args.get("page", 1, type=int) or 1, 1), pages)
    shown_trades = trades[(page - 1) * TRADES_PER_PAGE: page * TRADES_PER_PAGE]

    return render_template(
        "runs/detail.html",
        trades_page=shown_trades,
        total_trades=total_trades,
        page=page,
        pages=pages,
        first_row=(page - 1) * TRADES_PER_PAGE + 1 if total_trades else 0,
        last_row=min(page * TRADES_PER_PAGE, total_trades),
        currency=currency,
        run={
            "run_id": run_id,
            "login": login_name,
            "strategy": strategy,
            "ticker": ticker,
            "start_date": start_date,
            "end_date": end_date,
            "initial_cash": initial_cash,
            "final_equity": final_equity,
        },
        metrics=metrics,
        trades=trades,
        price_png=charts.price_chart(quotes, trades, ticker, run_id) if quotes else None,
        equity_png=charts.equity_chart(equity_rows, initial_cash) if equity_rows else None,
    )


@bp.route("/runs/new", methods=["GET", "POST"])
@roles_required(*DATA_ROLES)
def new():
    """форма запуска: актив, стратегия, её параметры, капитал, размер позиции"""
    strategies = list_strategies()
    options = [(row[0], row[1], row[2]) for row in strategies]  # id, имя, тип
    tickers = get_tickers()

    strategy_id = request.values.get("strategy_id", type=int)
    if strategy_id is None and options:
        strategy_id = options[0][0]

    selected = next((item for item in options if item[0] == strategy_id), None)
    params = {}
    if selected:
        try:
            params = get_strategy_parameters(selected[0])
        except Exception as error:
            flash_db_error(error, "прочитать параметры стратегии")

    if request.method == "POST":
        ticker = request.form.get("ticker", "").strip().upper()
        cash_raw = request.form.get("cash", "").strip().replace(",", ".")
        quantity_raw = request.form.get("quantity", "1").strip()
        posted = {
            key[len("param_"):]: value.strip()
            for key, value in request.form.items()
            if key.startswith("param_")
        }

        if not selected:
            flash("Выбери стратегию из справочника", "err")
        elif not ticker:
            flash("Выбери актив", "err")
        else:
            # что пришло из формы, а чего нет — берём значение по умолчанию из БД:
            # так страница работает и без параметров в запросе (например, после правки справочника)
            raw_params = dict(params)
            raw_params.update(posted)

            try:
                cash = float(cash_raw)
                quantity = int(quantity_raw)
                if cash <= 0:
                    raise ValueError("стартовый капитал должен быть больше нуля")
                if quantity <= 0:
                    raise ValueError("размер позиции должен быть больше нуля")
                strategy_params = {
                    name: int(value)
                    for name, value in raw_params.items()
                    if value not in (None, "")
                }
            except ValueError as error:
                flash(f"Проверь капитал, размер позиции и параметры: {error}", "err")
            else:
                strategy_class = STRATEGY_CLASS_BY_TYPE.get(selected[2])
                if strategy_class is None:
                    flash(f"Нет класса для типа стратегии {selected[2]}", "err")
                else:
                    try:
                        run_id = run_backtest(
                            ticker,
                            strategy_class,
                            initial_cash=cash,
                            quantity=quantity,
                            user_login=current_user()["login"],
                            strategy_id=selected[0],
                            strategy_name=selected[1],
                            **strategy_params,
                        )
                    except TypeError as error:
                        flash(
                            "Параметры не подходят к типу стратегии "
                            f"({selected[2]}): {error}. Проверь имена параметров "
                            "в справочнике.",
                            "err",
                        )
                    except Exception as error:
                        flash_db_error(error, "запустить бэктест")
                    else:
                        if run_id is None:
                            flash(f"Нет котировок для {ticker}: сначала загрузи данные", "err")
                        else:
                            flash(f"Прогон №{run_id} готов", "ok")
                            return redirect(url_for("runs.detail", run_id=run_id))

    return render_template(
        "runs/new.html",
        options=options,
        tickers=tickers,
        selected=selected,
        params=params,
    )
