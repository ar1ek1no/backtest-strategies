"""Справочники: стратегии с параметрами и активы. CRUD руками, как в tkinter."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.db.catalog import (ASSET_TYPES, STRATEGY_TYPES, create_asset,
                            create_strategy, default_parameters, delete_asset,
                            delete_strategy, get_strategy_parameters,
                            list_assets, list_strategies, update_asset,
                            update_strategy)
from app.web.access import (CATALOG_ROLES, current_user, flash_db_error,
                            roles_required)

bp = Blueprint("catalog", __name__)


def _parse_parameters(text):
    """строки вида «fast_window=12» → {'fast_window': '12'}"""
    result = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if "=" not in line:
            raise ValueError(f"Строка «{line}» не в формате имя=значение")
        name, value = line.split("=", 1)
        result[name.strip()] = value.strip()
    return result


def _parameters_to_text(parameters):
    """{'fast_window': '12'} → текст для textarea"""
    return "\n".join(f"{name}={value}" for name, value in parameters.items())


# ------------------------------------------------------------------ стратегии

@bp.route("/strategies", methods=["GET"])
@roles_required(*CATALOG_ROLES)
def strategies():
    """список стратегий; панель справа открывается для новой записи или правки"""
    edit_id = request.args.get("edit", type=int)
    mode = "edit" if edit_id else ("new" if request.args.get("new") else None)
    edit = None
    parameters = {}
    if edit_id:
        for strategy_id, name, strategy_type, description, _author, _count in list_strategies():
            if strategy_id == edit_id:
                edit = {
                    "id": strategy_id,
                    "name": name,
                    "type": strategy_type,
                    "description": description or "",
                }
                break
        if edit:
            try:
                parameters = get_strategy_parameters(edit_id)
            except Exception as error:
                flash_db_error(error, "прочитать параметры")

    if mode == "edit" and not edit:
        mode = None

    return render_template(
        "catalog/strategies.html",
        rows=list_strategies(),
        types=STRATEGY_TYPES,
        edit=edit,
        panel_mode=mode,
        panel_open=mode is not None,
        parameters_text=_parameters_to_text(parameters),
    )


@bp.route("/strategies/add", methods=["POST"])
@roles_required(*CATALOG_ROLES)
def strategy_add():
    """добавить стратегию вместе с параметрами"""
    try:
        parameters = _parse_parameters(request.form.get("parameters"))
        if not parameters:
            parameters = default_parameters(request.form.get("type"))
        strategy_id = create_strategy(
            request.form.get("name", ""),
            request.form.get("type", ""),
            request.form.get("description", ""),
            current_user()["id"],
            parameters=parameters,
        )
    except ValueError as error:
        flash(str(error), "err")
    except Exception as error:
        flash_db_error(error, "добавить стратегию")
    else:
        flash(f"Стратегия №{strategy_id} добавлена", "ok")
        return redirect(url_for("catalog.strategies"))
    return redirect(url_for("catalog.strategies", new=1))


@bp.route("/strategies/<int:strategy_id>/update", methods=["POST"])
@roles_required(*CATALOG_ROLES)
def strategy_update(strategy_id):
    """изменить стратегию и её параметры"""
    try:
        parameters = _parse_parameters(request.form.get("parameters"))
        update_strategy(
            strategy_id,
            request.form.get("name", ""),
            request.form.get("type", ""),
            request.form.get("description", ""),
            current_user()["id"],
            parameters=parameters or None,
        )
    except ValueError as error:
        flash(str(error), "err")
    except Exception as error:
        flash_db_error(error, "изменить стратегию")
    else:
        flash("Стратегия сохранена", "ok")
        return redirect(url_for("catalog.strategies"))
    return redirect(url_for("catalog.strategies", edit=strategy_id))


@bp.route("/strategies/<int:strategy_id>/delete", methods=["POST"])
@roles_required(*CATALOG_ROLES)
def strategy_delete(strategy_id):
    """удалить стратегию; с прогонами база не даст (RESTRICT)"""
    try:
        delete_strategy(strategy_id, current_user()["id"])
    except Exception as error:
        flash_db_error(error, "удалить стратегию")
    else:
        flash("Стратегия удалена", "ok")
    return redirect(url_for("catalog.strategies"))


# --------------------------------------------------------------------- активы

@bp.route("/assets", methods=["GET"])
@roles_required(*CATALOG_ROLES)
def assets():
    """список активов; панель справа открывается для новой записи или правки"""
    edit_id = request.args.get("edit", type=int)
    mode = "edit" if edit_id else ("new" if request.args.get("new") else None)
    edit = None
    if edit_id:
        for asset_id, ticker, name, asset_type, currency in list_assets():
            if asset_id == edit_id:
                edit = {
                    "id": asset_id,
                    "ticker": ticker,
                    "name": name,
                    "type": asset_type,
                    "currency": currency,
                }
                break

    if mode == "edit" and not edit:
        mode = None

    return render_template(
        "catalog/assets.html",
        rows=list_assets(),
        types=ASSET_TYPES,
        edit=edit,
        panel_mode=mode,
        panel_open=mode is not None,
    )


@bp.route("/assets/add", methods=["POST"])
@roles_required(*CATALOG_ROLES)
def asset_add():
    """добавить актив"""
    try:
        asset_id = create_asset(
            request.form.get("ticker", ""),
            request.form.get("name", ""),
            request.form.get("type", ""),
            request.form.get("currency", "USD"),
            current_user()["id"],
        )
    except ValueError as error:
        flash(str(error), "err")
    except Exception as error:
        flash_db_error(error, "добавить актив")
    else:
        flash(f"Актив №{asset_id} добавлен", "ok")
        return redirect(url_for("catalog.assets"))
    return redirect(url_for("catalog.assets", new=1))


@bp.route("/assets/<int:asset_id>/update", methods=["POST"])
@roles_required(*CATALOG_ROLES)
def asset_update(asset_id):
    """изменить актив"""
    try:
        update_asset(
            asset_id,
            request.form.get("ticker", ""),
            request.form.get("name", ""),
            request.form.get("type", ""),
            request.form.get("currency", ""),
            current_user()["id"],
        )
    except ValueError as error:
        flash(str(error), "err")
    except Exception as error:
        flash_db_error(error, "изменить актив")
    else:
        flash("Актив сохранён", "ok")
        return redirect(url_for("catalog.assets"))
    return redirect(url_for("catalog.assets", edit=asset_id))


@bp.route("/assets/<int:asset_id>/delete", methods=["POST"])
@roles_required(*CATALOG_ROLES)
def asset_delete(asset_id):
    """удалить актив; с котировками или прогонами — RESTRICT"""
    try:
        delete_asset(asset_id, current_user()["id"])
    except Exception as error:
        flash_db_error(error, "удалить актив")
    else:
        flash("Актив удалён", "ok")
    return redirect(url_for("catalog.assets"))
