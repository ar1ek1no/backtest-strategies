-- 1. Прогоны с расшифровкой: кто, какая стратегия, на каком активе
CREATE OR REPLACE VIEW v_runs AS
SELECT backtest_runs.id           AS run_id,
       users.login                AS login,
       roles.name                 AS role,
       strategies.name            AS strategy,
       strategies.type            AS strategy_type,
       assets.ticker              AS ticker,
       backtest_runs.start_date,
       backtest_runs.end_date,
       backtest_runs.initial_cash,
       backtest_runs.created_at
FROM backtest_runs
JOIN users      ON users.id      = backtest_runs.user_id
JOIN roles      ON roles.id      = users.role_id
JOIN strategies ON strategies.id = backtest_runs.strategy_id
JOIN assets     ON assets.id     = backtest_runs.asset_id;

-- 2. Пользователи и их группы: роль и активность
CREATE OR REPLACE VIEW v_users_roles AS
SELECT users.id            AS user_id,
       users.login,
       roles.name          AS role,
       count(backtest_runs.id) AS runs_count,
       max(backtest_runs.created_at) AS last_run
FROM users
JOIN roles ON roles.id = users.role_id
LEFT JOIN backtest_runs ON backtest_runs.user_id = users.id
GROUP BY users.id, users.login, roles.name;

-- 3. Результаты прогонов: сделки, оборот, капитал
CREATE OR REPLACE VIEW v_run_results AS
SELECT r.id AS run_id,
       count(t.id) AS trades_count,
       coalesce(round(sum(t.quantity * t.price), 2), 0) AS turnover,
       r.initial_cash,
       (SELECT equity_curves.equity
          FROM equity_curves
         WHERE equity_curves.backtest_run_id = r.id
         ORDER BY equity_curves.point_time DESC
         LIMIT 1) AS final_equity,
       (SELECT equity_curves.equity
          FROM equity_curves
         WHERE equity_curves.backtest_run_id = r.id
         ORDER BY equity_curves.point_time DESC
         LIMIT 1) - r.initial_cash AS equity_change
FROM backtest_runs r
LEFT JOIN trades t ON t.backtest_run_id = r.id
GROUP BY r.id, r.initial_cash;

-- 4. Материализованное: сводка по стратегиям
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_strategy_stats AS
SELECT strategies.id            AS strategy_id,
       strategies.name          AS strategy,
       strategies.type          AS strategy_type,
       count(DISTINCT backtest_runs.id) AS runs_count,
       count(trades.id)          AS trades_count,
       round(coalesce(avg(backtest_runs.initial_cash), 0), 2) AS avg_initial_cash,
       round(coalesce(sum(trades.quantity * trades.price), 0), 2) AS turnover
FROM strategies
LEFT JOIN backtest_runs ON backtest_runs.strategy_id = strategies.id
LEFT JOIN trades        ON trades.backtest_run_id = backtest_runs.id
GROUP BY strategies.id, strategies.name, strategies.type;

-- индекс по материализованному представлению (обычное представление так не умеет)
CREATE INDEX IF NOT EXISTS ix_mv_strategy_stats_runs ON mv_strategy_stats (runs_count DESC);
