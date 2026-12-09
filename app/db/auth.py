"""Аутентификация и управление пользователями.

Пароли хранятся в users.password_hash в виде "sha256$<hex>".
Это учебная реализация для лабораторной: без соли и без bcrypt,
чтобы было видно, что пароль не лежит открытым текстом.
"""
import hashlib
import hmac

from app.db.connection import _execute, _fetch, log_action


def hash_password(password: str) -> str:
    """вернуть строку для users.password_hash"""
    digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return f"sha256${digest}"


def verify_password(password: str, stored: str) -> bool:
    """сравнить введённый пароль с сохранённым хэшем"""
    if not stored or not stored.startswith("sha256$"):
        return False
    return hmac.compare_digest(hash_password(password), stored)


def authenticate(login: str, password: str):
    """вернуть {id, login, role} или None"""
    rows = _fetch(
        """SELECT users.id, users.login, users.password_hash, roles.name AS role
           FROM users
           JOIN roles ON roles.id = users.role_id
           WHERE users.login = %s""",
        (login.strip(),),
    )
    if not rows:
        return None

    user_id, user_login, password_hash, role = rows[0]
    if not verify_password(password, password_hash):
        return None

    return {"id": user_id, "login": user_login, "role": role}


def list_roles():
    """названия ролей для выпадающего списка"""
    return [row[0] for row in _fetch("SELECT name FROM roles ORDER BY name")]


def list_users():
    """пользователи и их роли из представления v_users_roles"""
    return _fetch(
        """SELECT user_id, login, role, runs_count, last_run
           FROM v_users_roles
           ORDER BY login"""
    )


def create_user(login: str, password: str, role_name: str, email: str | None = None, actor_id: int | None = None):
    """создать пользователя; вернуть id"""
    login = login.strip()
    if not login:
        raise ValueError("Логин не может быть пустым")
    if len(password) < 5:
        raise ValueError("Пароль должен быть не короче 5 символов")

    roles = _fetch("SELECT id FROM roles WHERE name = %s", (role_name,))
    if not roles:
        raise ValueError(f"Роль «{role_name}» не найдена")

    user_id = _execute(
        """INSERT INTO users (login, password_hash, role_id, email)
           VALUES (%s, %s, %s, %s)
           RETURNING id""",
        (login, hash_password(password), roles[0][0], email or None),
        fetch_id=True,
    )
    log_action(actor_id, "CREATE", "users", user_id, f"Создан пользователь {login} с ролью {role_name}")
    return user_id


def update_user_role(user_id: int, role_name: str, actor_id: int | None = None):
    """сменить роль пользователя"""
    roles = _fetch("SELECT id FROM roles WHERE name = %s", (role_name,))
    if not roles:
        raise ValueError(f"Роль «{role_name}» не найдена")

    _execute("UPDATE users SET role_id = %s WHERE id = %s", (roles[0][0], user_id))
    log_action(actor_id, "UPDATE", "users", user_id, f"Роль изменена на {role_name}")


def get_user_id_by_login(login: str):
    """id пользователя по логину (для журнала и проверок)"""
    rows = _fetch("SELECT id FROM users WHERE login = %s", (login,))
    return rows[0][0] if rows else None
