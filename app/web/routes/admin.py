"""Администрирование: пользователи и журнал действий."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.db.admin import list_action_types, list_audit_logs, list_logins
from app.db.auth import (create_user, list_roles, list_users, update_user_role)
from app.web.access import current_user, flash_db_error, roles_required

bp = Blueprint("admin", __name__)

ADMIN_ROLES = ("admin",)


@bp.route("/users", methods=["GET"])
@roles_required(*ADMIN_ROLES)
def users():
    """список пользователей; панель справа — создание или смена роли"""
    rows = list_users()
    edit_id = request.args.get("edit", type=int)
    mode = "edit" if edit_id else ("new" if request.args.get("new") else None)
    edit_user = None
    if edit_id:
        edit_user = next((row for row in rows if row[0] == edit_id), None)
        if not edit_user:
            mode = None

    return render_template(
        "admin/users.html",
        rows=rows,
        roles=list_roles(),
        edit_user=edit_user,
        panel_mode=mode,
        panel_open=mode is not None,
    )


@bp.route("/users/add", methods=["POST"])
@roles_required(*ADMIN_ROLES)
def user_add():
    """создать пользователя с ролью"""
    try:
        user_id = create_user(
            request.form.get("login", ""),
            request.form.get("password", ""),
            request.form.get("role", ""),
            request.form.get("email") or None,
            actor_id=current_user()["id"],
        )
    except ValueError as error:
        flash(str(error), "err")
    except Exception as error:
        flash_db_error(error, "создать пользователя")
    else:
        flash(f"Пользователь №{user_id} создан", "ok")
        return redirect(url_for("admin.users"))
    return redirect(url_for("admin.users", new=1))


@bp.route("/users/<int:user_id>/role", methods=["POST"])
@roles_required(*ADMIN_ROLES)
def user_role(user_id):
    """сменить роль пользователя"""
    try:
        update_user_role(user_id, request.form.get("role", ""), actor_id=current_user()["id"])
    except ValueError as error:
        flash(str(error), "err")
    except Exception as error:
        flash_db_error(error, "сменить роль")
    else:
        flash("Роль изменена", "ok")
        return redirect(url_for("admin.users"))
    return redirect(url_for("admin.users", edit=user_id))


@bp.route("/journal", methods=["GET"])
@roles_required(*ADMIN_ROLES)
def journal():
    """журнал действий с фильтрами по логину и типу действия"""
    login_name = request.args.get("login", "") or None
    action_type = request.args.get("action", "") or None
    limit = request.args.get("limit", 200, type=int) or 200

    return render_template(
        "admin/journal.html",
        rows=list_audit_logs(login_name, action_type, limit),
        logins=list_logins(),
        actions=list_action_types(),
        current_login=login_name or "",
        current_action=action_type or "",
        limit=limit,
    )
