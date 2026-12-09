# Тестовые пользователи для лабы 7

Файл `03_users.sql` добавляет роль `admin`, пользователя `admin` и задаёт пароли
остальным пользователям. Пароли хранятся в `users.password_hash` как `sha256$<hex>` —
это учебная реализация, не для продакшена.

## Логины и пароли

| Логин | Пароль | Роль | Что видит |
|---|---|---|---|
| `admin` | `admin123` | `admin` | всё: данные, бэктест, результаты, прогоны, справочники, пользователи, журнал |
| `nadin` | `nadin123` | `analyst` | всё, кроме администрирования |
| `matvey` | `matvey123` | `trader` | данные, бэктест, результаты, прогоны |
| `olga` | `olga123` | `analyst` | всё, кроме администрирования |
| `sergey` | `sergey123` | `trader` | данные, бэктест, результаты, прогоны |
| `guest` | `guest123` | `viewer` | только результаты и прогоны |

## Запуск

База должна быть поднята:

```bash
docker compose up -d
```

Применить SQL:

```bash
docker exec -i backtest_strategies-db-1 psql -U user -d backtest_strategies < db/seed/03_users.sql
```

Проверить:

```sql
SELECT users.login, roles.name
FROM users JOIN roles ON roles.id = users.role_id
ORDER BY users.login;
```

## Пятый тип стратегии

`04_ema.sql` расширяет CHECK до `EMA` и добавляет стратегию `EMA Crossover`
с параметрами `fast_window=12`, `slow_window=26`.

```bash
docker exec -i backtest_strategies-db-1 psql -U user -d backtest_strategies < db/seed/04_ema.sql
```
