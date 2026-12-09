-- Пятый тип стратегии: EMA Crossover.
-- Добавляем значение в CHECK и строку в справочник.
ALTER TABLE strategies DROP CONSTRAINT IF EXISTS chk_strategies_type;
ALTER TABLE strategies
    ADD CONSTRAINT chk_strategies_type
    CHECK (type IN ('SMA', 'RSI', 'MACD', 'BOLLINGER', 'EMA'));

INSERT INTO strategies (name, type, description, created_by)
SELECT 'EMA Crossover', 'EMA', 'Пересечение быстрой и медленной EMA', users.id
FROM users WHERE users.login = 'admin'
  AND NOT EXISTS (SELECT 1 FROM strategies WHERE name = 'EMA Crossover');

INSERT INTO strategy_parameters (strategy_id, param_name, default_value)
SELECT strategies.id, 'fast_window', '12'
FROM strategies WHERE strategies.name = 'EMA Crossover'
ON CONFLICT (strategy_id, param_name) DO UPDATE SET default_value = EXCLUDED.default_value;

INSERT INTO strategy_parameters (strategy_id, param_name, default_value)
SELECT strategies.id, 'slow_window', '26'
FROM strategies WHERE strategies.name = 'EMA Crossover'
ON CONFLICT (strategy_id, param_name) DO UPDATE SET default_value = EXCLUDED.default_value;
