"""Справочники: стратегии и активы.

Здесь только SQL-операции. Окно и обработка ошибок — в app/ui/catalog.py.
"""
from app.db.connection import _execute, _fetch, log_action

STRATEGY_TYPES = ("SMA", "RSI", "MACD", "BOLLINGER", "EMA")
ASSET_TYPES = ("STOCK", "ETF", "BOND", "FUND", "CRYPTO", "INDEX", "FUTURES", "OPTION", "CASH")

# параметры, которые имеет смысл хранить для каждого типа стратегии
STRATEGY_PARAMETERS = {
    "SMA": (("fast_window", "12"), ("slow_window", "30")),
    "RSI": (("period", "14"), ("oversold", "30")),
    "MACD": (("fast", "12"), ("slow", "26")),
    "BOLLINGER": (("window", "20"),),
    "EMA": (("fast_window", "12"), ("slow_window", "26")),
}


def default_parameters(strategy_type: str) -> dict:
    """параметры по умолчанию для нового типа"""
    return {name: value for name, value in STRATEGY_PARAMETERS.get(strategy_type, ())}


def is_strategy_name_taken(name: str, exclude_id: int | None = None) -> bool:
    """проверка имени в приложении, до попытки INSERT/UPDATE"""
    name = name.strip()
    if not name:
        return False
    if exclude_id is None:
        rows = _fetch("SELECT 1 FROM strategies WHERE name = %s", (name,))
    else:
        rows = _fetch("SELECT 1 FROM strategies WHERE name = %s AND id <> %s", (name, exclude_id))
    return bool(rows)


def get_strategy_parameters(strategy_id: int) -> dict:
    """параметры стратегии как словарь name -> value"""
    rows = _fetch(
        """SELECT param_name, default_value
           FROM strategy_parameters
           WHERE strategy_id = %s
           ORDER BY id""",
        (strategy_id,),
    )
    return {name: value for name, value in rows}


def _save_parameters(strategy_id: int, parameters: dict):
    """вставить/обновить параметры и убрать лишние при смене типа"""
    parameters = {name: str(value) for name, value in parameters.items() if str(value).strip() != ""}
    for name, value in parameters.items():
        _execute(
            """INSERT INTO strategy_parameters (strategy_id, param_name, default_value)
               VALUES (%s, %s, %s)
               ON CONFLICT (strategy_id, param_name)
               DO UPDATE SET default_value = EXCLUDED.default_value""",
            (strategy_id, name, value),
        )
    if parameters:
        placeholders = ", ".join(["%s"] * len(parameters))
        _execute(
            f"""DELETE FROM strategy_parameters
                WHERE strategy_id = %s AND param_name NOT IN ({placeholders})""",
            (strategy_id, *parameters.keys()),
        )
    else:
        _execute("DELETE FROM strategy_parameters WHERE strategy_id = %s", (strategy_id,))


# ------------------------------------------------------------------ стратегии

def list_strategies():
    """стратегии с автором и числом параметров"""
    return _fetch(
        """SELECT strategies.id,
                  strategies.name,
                  strategies.type,
                  coalesce(strategies.description, ''),
                  coalesce(users.login, '—') AS author,
                  count(strategy_parameters.id) AS params_count
           FROM strategies
           LEFT JOIN users ON users.id = strategies.created_by
           LEFT JOIN strategy_parameters ON strategy_parameters.strategy_id = strategies.id
           GROUP BY strategies.id, strategies.name, strategies.type,
                    strategies.description, users.login
           ORDER BY strategies.id"""
    )


def create_strategy(name: str, strategy_type: str, description: str, actor_id: int,
                    parameters: dict | None = None):
    """добавить стратегию с параметрами; вернуть id"""
    name = name.strip()
    if not name:
        raise ValueError("Название стратегии не может быть пустым")
    if strategy_type not in STRATEGY_TYPES:
        raise ValueError(f"Неизвестный тип стратегии: {strategy_type}")
    if is_strategy_name_taken(name):
        raise ValueError(f"Стратегия с названием «{name}» уже существует")

    strategy_id = _execute(
        """INSERT INTO strategies (name, type, description, created_by)
           VALUES (%s, %s, %s, %s)
           RETURNING id""",
        (name, strategy_type, description.strip() or None, actor_id),
        fetch_id=True,
    )
    _save_parameters(strategy_id, parameters if parameters is not None else default_parameters(strategy_type))
    log_action(actor_id, "CREATE", "strategies", strategy_id, f"Создана стратегия {name}")
    return strategy_id


def update_strategy(strategy_id: int, name: str, strategy_type: str, description: str, actor_id: int,
                    parameters: dict | None = None):
    """изменить стратегию и её параметры"""
    name = name.strip()
    if not name:
        raise ValueError("Название стратегии не может быть пустым")
    if strategy_type not in STRATEGY_TYPES:
        raise ValueError(f"Неизвестный тип стратегии: {strategy_type}")
    if is_strategy_name_taken(name, exclude_id=strategy_id):
        raise ValueError(f"Стратегия с названием «{name}» уже существует")

    _execute(
        """UPDATE strategies
           SET name = %s, type = %s, description = %s
           WHERE id = %s""",
        (name, strategy_type, description.strip() or None, strategy_id),
    )
    if parameters is not None:
        _save_parameters(strategy_id, parameters)
    log_action(actor_id, "UPDATE", "strategies", strategy_id, f"Изменена стратегия {name}")


def delete_strategy(strategy_id: int, actor_id: int):
    """удалить стратегию; если есть прогоны — база не даст (RESTRICT)"""
    rows = _fetch("SELECT name FROM strategies WHERE id = %s", (strategy_id,))
    name = rows[0][0] if rows else str(strategy_id)
    _execute("DELETE FROM strategies WHERE id = %s", (strategy_id,))
    log_action(actor_id, "DELETE", "strategies", strategy_id, f"Удалена стратегия {name}")


# --------------------------------------------------------------------- активы

def list_assets():
    """активы для таблицы"""
    return _fetch(
        """SELECT id, ticker, name, type, currency
           FROM assets
           ORDER BY ticker"""
    )


def create_asset(ticker: str, name: str, asset_type: str, currency: str, actor_id: int):
    """добавить актив; вернуть id"""
    ticker = ticker.strip().upper()
    name = name.strip()
    currency = currency.strip().upper()
    if not ticker:
        raise ValueError("Тикер не может быть пустым")
    if not name:
        raise ValueError("Название актива не может быть пустым")
    if asset_type not in ASSET_TYPES:
        raise ValueError(f"Неизвестный тип актива: {asset_type}")
    if len(currency) != 3:
        raise ValueError("Валюта — три буквы, например USD")

    asset_id = _execute(
        """INSERT INTO assets (ticker, name, type, currency)
           VALUES (%s, %s, %s, %s)
           RETURNING id""",
        (ticker, name, asset_type, currency),
        fetch_id=True,
    )
    log_action(actor_id, "CREATE", "assets", asset_id, f"Создан актив {ticker}")
    return asset_id


def update_asset(asset_id: int, ticker: str, name: str, asset_type: str, currency: str, actor_id: int):
    """изменить актив"""
    ticker = ticker.strip().upper()
    name = name.strip()
    currency = currency.strip().upper()
    if not ticker or not name:
        raise ValueError("Тикер и название не могут быть пустыми")
    if asset_type not in ASSET_TYPES:
        raise ValueError(f"Неизвестный тип актива: {asset_type}")
    if len(currency) != 3:
        raise ValueError("Валюта — три буквы, например USD")

    _execute(
        """UPDATE assets
           SET ticker = %s, name = %s, type = %s, currency = %s
           WHERE id = %s""",
        (ticker, name, asset_type, currency, asset_id),
    )
    log_action(actor_id, "UPDATE", "assets", asset_id, f"Изменён актив {ticker}")


def delete_asset(asset_id: int, actor_id: int):
    """удалить актив; если есть котировки или прогоны — RESTRICT"""
    rows = _fetch("SELECT ticker FROM assets WHERE id = %s", (asset_id,))
    ticker = rows[0][0] if rows else str(asset_id)
    _execute("DELETE FROM assets WHERE id = %s", (asset_id,))
    log_action(actor_id, "DELETE", "assets", asset_id, f"Удалён актив {ticker}")
