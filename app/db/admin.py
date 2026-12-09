"""Журнал действий: чтение audit_logs с фильтрами."""
from app.db.connection import _fetch


def list_audit_logs(login: str | None = None, action_type: str | None = None, limit: int = 300):
    """последние записи журнала; фильтры необязательны"""
    query = """SELECT audit_logs.id,
                      audit_logs.logged_at,
                      coalesce(users.login, '—') AS login,
                      audit_logs.action_type,
                      coalesce(audit_logs.entity_type, ''),
                      coalesce(audit_logs.entity_id::text, ''),
                      coalesce(audit_logs.description, '')
               FROM audit_logs
               LEFT JOIN users ON users.id = audit_logs.user_id
               WHERE 1 = 1"""
    params = []

    if login:
        query += " AND users.login = %s"
        params.append(login)
    if action_type:
        query += " AND audit_logs.action_type = %s"
        params.append(action_type)

    query += " ORDER BY audit_logs.logged_at DESC, audit_logs.id DESC LIMIT %s"
    params.append(limit)
    return _fetch(query, tuple(params))


def list_action_types():
    """какие типы действий уже встречаются в журнале"""
    return [row[0] for row in _fetch("SELECT DISTINCT action_type FROM audit_logs ORDER BY action_type")]


def list_logins():
    """логины для фильтра по пользователю"""
    return [row[0] for row in _fetch("SELECT login FROM users ORDER BY login")]
