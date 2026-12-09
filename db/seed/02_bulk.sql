-- 1. КОТИРОВКИ: 2000 дней по каждому активу (≈8 000 строк) --------------------
INSERT INTO quotes (asset_id, quote_time, close, open, high, low, volume)
SELECT a.id,
       TIMESTAMP '2015-01-01 10:00' + (g || ' days')::interval,
       (base * (1 + (g % 11) * 0.0035))::numeric(16,8),
       (base * (1 + (g % 11) * 0.0035 - 0.0018))::numeric(16,8),
       (base * (1 + (g % 11) * 0.0035 + 0.0027))::numeric(16,8),
       (base * (1 + (g % 11) * 0.0035 - 0.0029))::numeric(16,8),
       (100000 + (g * 173) % 900000)::numeric(16,8)
  FROM assets a
  JOIN (VALUES ('AAPL', 95.0::numeric), ('BTC-USD', 320.0::numeric),
               ('SPY', 200.0::numeric), ('GAZP', 130.0::numeric)) AS v(ticker, base)
    ON v.ticker = a.ticker
 CROSS JOIN generate_series(0, 1999) AS g;

-- 2. СДЕЛКИ: 1 000 строк, распределены по существующим прогонам --------------
INSERT INTO trades (backtest_run_id, side, quantity, price, trade_time)
SELECT r.id,
       CASE WHEN g % 2 = 0 THEN 'BUY' ELSE 'SELL' END,
       (0.1 + ((g * 7) % 100) * 0.15)::numeric(16,8),
       (50.0 + ((g * 13) % 400) * 1.7)::numeric(16,8),
       TIMESTAMP '2026-01-01 09:30' + (g * 17 || ' minutes')::interval
  FROM (SELECT id FROM backtest_runs) AS r
 CROSS JOIN generate_series(0, 166) AS g;   -- 167 сделок × 6 прогонов ≈ 1 002

-- 3. КРИВЫЕ КАПИТАЛА: 1 000 точек (по 100 на прогон, время уникально) --------
INSERT INTO equity_curves (backtest_run_id, point_time, equity)
SELECT r.id,
       TIMESTAMP '2026-01-01 18:00' + (g || ' hours')::interval,
       (10000.0 + (g * 173) % 25000)::numeric(16,2)
  FROM (SELECT id FROM backtest_runs ORDER BY id LIMIT 10) AS r
 CROSS JOIN generate_series(0, 99) AS g;

-- 4. ЖУРНАЛ ДЕЙСТВИЙ: 1 000 строк --------------------------------------------
INSERT INTO audit_logs (user_id, action_type, entity_type, entity_id, description)
SELECT u.id,
       (ARRAY['LOGIN','CREATE','UPDATE','DELETE'])[1 + (g % 4)],
       CASE WHEN g % 5 = 0 THEN NULL ELSE (ARRAY['assets','quotes','strategies','backtest_runs','trades'])[1 + (g % 5)] END,
       CASE WHEN g % 5 = 0 THEN NULL ELSE 1 + (g % 20) END,
       'Массовая операция №' || g
  FROM (SELECT id FROM users) AS u
 CROSS JOIN generate_series(0, 199) AS g;   -- 200 × число пользователей

-- =============================================================================
-- ПРОВЕРКА ОБЪЁМА
-- =============================================================================
-- SELECT 'quotes' AS таблица, count(*) FROM quotes
-- UNION ALL SELECT 'trades', count(*) FROM trades
-- UNION ALL SELECT 'equity_curves', count(*) FROM equity_curves
-- UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs
-- UNION ALL SELECT 'ВСЕГО ПО БАЗЕ', (SELECT count(*) FROM quotes) + (SELECT count(*) FROM trades)
--         + (SELECT count(*) FROM equity_curves) + (SELECT count(*) FROM audit_logs);

-- =============================================================================
-- ЕСЛИ НУЖНЫ «НАСТОЯЩИЕ» ДАННЫЕ (пример, выполнять в psql или DBeaver)
-- =============================================================================
-- 1. Скачать CSV (например, S&P 500 за 25 лет: около 6 300 дневных строк —
--    этого мало для 10 000, поэтому берут несколько тикеров).
-- 2. Загрузить во временную таблицу:
--    CREATE TEMP TABLE tmp_quotes (ticker TEXT, quote_time TIMESTAMP, close NUMERIC(16,8));
--    \copy tmp_quotes FROM 'C:/data/sp500.csv' WITH (FORMAT csv, HEADER true, DELIMITER ',')
-- 3. Перенести в основную таблицу, связав по тикеру:
--    INSERT INTO quotes (asset_id, quote_time, close)
--    SELECT a.id, t.quote_time, t.close
--      FROM tmp_quotes t JOIN assets a ON a.ticker = t.ticker
--     WHERE NOT EXISTS (SELECT 1 FROM quotes q
--                        WHERE q.asset_id = a.id AND q.quote_time = t.quote_time);
-- Серверный COPY читает файл внутри контейнера, клиентский \copy — с машины,
-- поэтому в DBeaver и psql проще \copy.
