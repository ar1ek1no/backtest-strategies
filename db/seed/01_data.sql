-- Есть намеренные «дыры» — они нужны для сложных запросов в лабораторной 5
-- (LEFT JOIN, HAVING, NOT EXISTS): актив без котировок, стратегия без прогонов,
-- пользователь без прогонов, строки котировок с NULL, событие журнала без объекта.
-- =============================================================================

-- 1. РОЛИ ---------------------------------------------------------------------
INSERT INTO roles (name, description) VALUES
    ('analyst', 'Создаёт стратегии и запускает прогоны'),
    ('trader',  'Работает со своими прогонами'),
    ('viewer',  'Только просмотр результатов');

-- 2. ПОЛЬЗОВАТЕЛИ -------------------------------------------------------------
-- дыра: у guest нет email, а sergey позже останется без прогонов
INSERT INTO users (login, password_hash, role_id, email) VALUES
    ('nadin',  'hash_nadin',  (SELECT id FROM roles WHERE name = 'analyst'), 'nadin@mail.by'),
    ('matvey', 'hash_matvey', (SELECT id FROM roles WHERE name = 'trader'),  'matvey@mail.by'),
    ('olga',   'hash_olga',   (SELECT id FROM roles WHERE name = 'analyst'), 'olga@mail.by'),
    ('sergey', 'hash_sergey', (SELECT id FROM roles WHERE name = 'trader'),  'sergey@mail.by'),
    ('guest',  'hash_guest',  (SELECT id FROM roles WHERE name = 'viewer'),  NULL);

-- 3. АКТИВЫ -------------------------------------------------------------------
-- дыра: GAZP останется без котировок и без прогонов
INSERT INTO assets (ticker, name, type, currency) VALUES
    ('AAPL',    'Apple Inc.',       'STOCK', 'USD'),
    ('BTC-USD', 'Bitcoin',          'CRYPTO','USD'),
    ('SPY',     'SPDR S&P 500 ETF', 'ETF',   'USD'),
    ('GAZP',    'Газпром',          'STOCK', 'RUB');

-- 4. КОТИРОВКИ ----------------------------------------------------------------
-- 40 торговых дней по трём активам, каждый десятый бар — без объёма (NULL)
INSERT INTO quotes (asset_id, quote_time, close, open, high, low, volume)
SELECT a.id,
       TIMESTAMP '2026-05-01 10:00' + (g || ' days')::interval,
       (base * (1 + (g % 7) * 0.004))::numeric(16,8),
       (base * (1 + (g % 7) * 0.004 - 0.002))::numeric(16,8),
       (base * (1 + (g % 7) * 0.004 + 0.003))::numeric(16,8),
       (base * (1 + (g % 7) * 0.004 - 0.003))::numeric(16,8),
       CASE WHEN g % 10 = 0 THEN NULL ELSE (100000 + g * 137)::numeric(16,8) END
FROM (VALUES ('AAPL', 190.0::numeric), ('BTC-USD', 64000.0::numeric), ('SPY', 520.0::numeric)) AS v(ticker, base)
JOIN assets a ON a.ticker = v.ticker
CROSS JOIN generate_series(0, 39) AS g;

-- дыра: бары, где заполнена только обязательная цена закрытия
INSERT INTO quotes (asset_id, quote_time, close) VALUES
    ((SELECT id FROM assets WHERE ticker = 'AAPL'),    TIMESTAMP '2026-07-01 10:00', 205.75),
    ((SELECT id FROM assets WHERE ticker = 'BTC-USD'), TIMESTAMP '2026-07-01 10:00', 67120.50)
ON CONFLICT DO NOTHING;

-- 5. СТРАТЕГИИ ----------------------------------------------------------------
-- дыра: Bollinger Breakout — системная (создана без автора) и без прогонов
INSERT INTO strategies (name, description, type, created_by) VALUES
    ('SMA Crossover',      'Пересечение короткой и длинной скользящей средней', 'SMA',
     (SELECT id FROM users WHERE login = 'nadin')),
    ('RSI Reversal',       'Разворот при выходе RSI из зоны перепроданности',   'RSI',
     (SELECT id FROM users WHERE login = 'nadin')),
    ('Bollinger Breakout', 'Пробой полос Боллинджера',                          'BOLLINGER',
     NULL);

-- 6. ПАРАМЕТРЫ СТРАТЕГИЙ ------------------------------------------------------
INSERT INTO strategy_parameters (strategy_id, param_name, default_value) VALUES
    ((SELECT id FROM strategies WHERE name = 'SMA Crossover'),      'fast_window', '10'),
    ((SELECT id FROM strategies WHERE name = 'SMA Crossover'),      'slow_window', '30'),
    ((SELECT id FROM strategies WHERE name = 'RSI Reversal'),       'period',      '14'),
    ((SELECT id FROM strategies WHERE name = 'RSI Reversal'),       'oversold',    '30'),
    ((SELECT id FROM strategies WHERE name = 'Bollinger Breakout'), 'window',      '20');

-- 7. ПРОГОНЫ БЭКТЕСТА ---------------------------------------------------------
-- дыра: последний прогон (SPY) останется без сделок и без кривой капитала
INSERT INTO backtest_runs (user_id, strategy_id, asset_id, start_date, end_date, initial_cash) VALUES
    ((SELECT id FROM users      WHERE login  = 'nadin'),
     (SELECT id FROM strategies WHERE name   = 'SMA Crossover'),
     (SELECT id FROM assets     WHERE ticker = 'AAPL'),
     DATE '2026-05-01', DATE '2026-06-09', 10000.00),

    ((SELECT id FROM users      WHERE login  = 'nadin'),
     (SELECT id FROM strategies WHERE name   = 'SMA Crossover'),
     (SELECT id FROM assets     WHERE ticker = 'BTC-USD'),
     DATE '2026-05-01', DATE '2026-06-09',  5000.00),

    ((SELECT id FROM users      WHERE login  = 'matvey'),
     (SELECT id FROM strategies WHERE name   = 'RSI Reversal'),
     (SELECT id FROM assets     WHERE ticker = 'AAPL'),
     DATE '2026-05-15', DATE '2026-06-15', 20000.00),

    ((SELECT id FROM users      WHERE login  = 'olga'),
     (SELECT id FROM strategies WHERE name   = 'RSI Reversal'),
     (SELECT id FROM assets     WHERE ticker = 'BTC-USD'),
     DATE '2026-06-01', DATE '2026-06-30',  7500.00),

    -- однодневный прогон: start_date = end_date — законный случай
    ((SELECT id FROM users      WHERE login  = 'nadin'),
     (SELECT id FROM strategies WHERE name   = 'SMA Crossover'),
     (SELECT id FROM assets     WHERE ticker = 'SPY'),
     DATE '2026-06-10', DATE '2026-06-10',  3000.00),

    -- прогон без сделок и без кривой (дыра для LEFT JOIN / NOT EXISTS)
    ((SELECT id FROM users      WHERE login  = 'matvey'),
     (SELECT id FROM strategies WHERE name   = 'SMA Crossover'),
     (SELECT id FROM assets     WHERE ticker = 'SPY'),
     DATE '2026-06-20', DATE '2026-07-20',  4000.00);

-- 8. ПАРАМЕТРЫ ПРОГОНОВ -------------------------------------------------------
-- снимок значений, с которыми запускался конкретный прогон (переопределяют default)
INSERT INTO backtest_run_parameters (backtest_run_id, strategy_parameter_id, param_value) VALUES
    ((SELECT id FROM backtest_runs WHERE asset_id = (SELECT id FROM assets WHERE ticker = 'AAPL')
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'SMA Crossover') LIMIT 1),
     (SELECT id FROM strategy_parameters WHERE param_name = 'fast_window'
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'SMA Crossover')), '12'),
    ((SELECT id FROM backtest_runs WHERE asset_id = (SELECT id FROM assets WHERE ticker = 'AAPL')
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'SMA Crossover') LIMIT 1),
     (SELECT id FROM strategy_parameters WHERE param_name = 'slow_window'
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'SMA Crossover')), '26'),
    ((SELECT id FROM backtest_runs WHERE asset_id = (SELECT id FROM assets WHERE ticker = 'BTC-USD')
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'SMA Crossover') LIMIT 1),
     (SELECT id FROM strategy_parameters WHERE param_name = 'fast_window'
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'SMA Crossover')), '8'),
    ((SELECT id FROM backtest_runs WHERE asset_id = (SELECT id FROM assets WHERE ticker = 'AAPL')
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'RSI Reversal') LIMIT 1),
     (SELECT id FROM strategy_parameters WHERE param_name = 'oversold'
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'RSI Reversal')), '25'),
    ((SELECT id FROM backtest_runs WHERE asset_id = (SELECT id FROM assets WHERE ticker = 'BTC-USD')
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'RSI Reversal') LIMIT 1),
     (SELECT id FROM strategy_parameters WHERE param_name = 'period'
        AND strategy_id = (SELECT id FROM strategies WHERE name = 'RSI Reversal')), '21');

-- 9. СДЕЛКИ -------------------------------------------------------------------
-- по четыре сделки на первые пять прогонов, стороны чередуются
INSERT INTO trades (backtest_run_id, side, quantity, price, trade_time)
SELECT r.id,
       CASE WHEN g % 2 = 0 THEN 'BUY' ELSE 'SELL' END,
       (0.5 + g * 0.25)::numeric(16,8),
       (100.0 + g * 3.5)::numeric(16,8),
       TIMESTAMP '2026-05-02 12:00' + (g || ' days')::interval
FROM (SELECT id FROM backtest_runs ORDER BY id LIMIT 5) AS r
CROSS JOIN generate_series(0, 3) AS g;

-- 10. КРИВЫЕ КАПИТАЛА ---------------------------------------------------------
-- по 12 точек на четыре прогона
INSERT INTO equity_curves (backtest_run_id, point_time, equity)
SELECT r.id,
       TIMESTAMP '2026-05-01 18:00' + (g || ' days')::interval,
       (10000.0 + g * 37.5)::numeric(16,2)
FROM (SELECT id FROM backtest_runs ORDER BY id LIMIT 4) AS r
CROSS JOIN generate_series(0, 11) AS g;

-- 11. ЖУРНАЛ ДЕЙСТВИЙ ---------------------------------------------------------
-- дыра: событие без объекта (вход в систему) и событие от неустановленного лица
INSERT INTO audit_logs (user_id, action_type, entity_type, entity_id, description) VALUES
    ((SELECT id FROM users WHERE login = 'nadin'),  'CREATE', 'strategies', 1, 'Создана стратегия SMA Crossover'),
    ((SELECT id FROM users WHERE login = 'nadin'),  'CREATE', 'backtest_runs', 1, 'Запущен прогон по AAPL'),
    ((SELECT id FROM users WHERE login = 'matvey'), 'CREATE', 'backtest_runs', 3, 'Запущен прогон по AAPL (RSI)'),
    ((SELECT id FROM users WHERE login = 'nadin'),  'LOGIN',  NULL, NULL, 'Вход в систему'),
    ((SELECT id FROM users WHERE login = 'olga'),   'LOGIN',  NULL, NULL, 'Вход в систему'),
    ((SELECT id FROM users WHERE login = 'matvey'), 'UPDATE', 'strategies', 2, 'Изменено описание стратегии RSI'),
    ((SELECT id FROM users WHERE login = 'nadin'),  'UPDATE', 'assets', 3, 'Обновлён тип актива SPY'),
    ((SELECT id FROM users WHERE login = 'olga'),   'CREATE', 'trades', 12, 'Добавлена сделка вручную'),
    (NULL,                                          'LOGIN',  NULL, NULL, 'Событие без учётной записи'),
    ((SELECT id FROM users WHERE login = 'nadin'),  'DELETE', 'quotes', 41, 'Удалены устаревшие котировки'),
    ((SELECT id FROM users WHERE login = 'matvey'), 'LOGIN',  NULL, NULL, 'Вход в систему'),
    ((SELECT id FROM users WHERE login = 'nadin'),  'LOGOUT', NULL, NULL, 'Выход из системы');
