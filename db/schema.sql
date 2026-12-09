-- =============================================================================
-- 1. РОЛИ ПОЛЬЗОВАТЕЛЕЙ
-- =============================================================================
CREATE TABLE roles (
    id          SERIAL       PRIMARY KEY,
    name        VARCHAR(50)  NOT NULL UNIQUE,
    description TEXT,
    CONSTRAINT chk_roles_name CHECK (length(trim(name)) > 0)
);

-- =============================================================================
-- 2. ПОЛЬЗОВАТЕЛИ
-- =============================================================================
CREATE TABLE users (
    id            SERIAL        PRIMARY KEY,
    role_id       INTEGER       NOT NULL,
    password_hash VARCHAR(255)  NOT NULL,
    login         VARCHAR(50)   NOT NULL,
    email         VARCHAR(254)  UNIQUE,
    created_at    TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_users_role
        FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE RESTRICT,
    CONSTRAINT uq_users_login UNIQUE (login),
    CONSTRAINT chk_users_login CHECK (length(trim(login)) > 0),
    CONSTRAINT chk_users_email CHECK (
        email IS NULL OR email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'
    )
);
CREATE INDEX idx_users_role_id ON users (role_id);

-- =============================================================================
-- 3. АКТИВЫ
-- =============================================================================
CREATE TABLE assets (
    id       SERIAL       PRIMARY KEY,
    ticker   VARCHAR(24)  NOT NULL UNIQUE,
    name     VARCHAR(100) NOT NULL,
    type     VARCHAR(20)  NOT NULL,
    currency VARCHAR(3)   NOT NULL DEFAULT 'USD',
    CONSTRAINT chk_assets_ticker CHECK (length(trim(ticker)) > 0),
    CONSTRAINT chk_assets_name   CHECK (length(trim(name)) > 0),
    CONSTRAINT chk_assets_type CHECK (
        type IN ('STOCK', 'ETF', 'BOND', 'FUND', 'CRYPTO', 'INDEX', 'FUTURES', 'OPTION', 'CASH')
    ),
    CONSTRAINT chk_assets_currency CHECK (currency ~ '^[A-Z]{3}$')
);
COMMENT ON COLUMN assets.ticker   IS 'до 24 символов: тикеры акций до 5, валютные пары (BTC-USD), код опциона OCC — 21 символ';

-- =============================================================================
-- 4. КОТИРОВКИ
-- =============================================================================
CREATE TABLE quotes (
    asset_id   INTEGER       NOT NULL,
    quote_time TIMESTAMP     NOT NULL,
    close      NUMERIC(16,8) NOT NULL,
    high       NUMERIC(16,8),
    low        NUMERIC(16,8),
    open       NUMERIC(16,8),
    volume     NUMERIC(24,0),  -- объёмы торгов не влезают в 16,8: 10^8 — максимум
    CONSTRAINT fk_quotes_asset
        FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE CASCADE,
    CONSTRAINT pk_quotes
        PRIMARY KEY (asset_id, quote_time),
    CONSTRAINT chk_quotes_close_positive CHECK (
        close > 0 AND (open IS NULL OR open > 0)
        AND (high IS NULL OR high > 0) AND (low IS NULL OR low > 0)
    ),
    CONSTRAINT chk_quotes_bar_bounds CHECK (
        (high IS NULL OR low  IS NULL OR high >= low)
        AND (high IS NULL OR open IS NULL OR high >= open)
        AND (high IS NULL OR high >= close)
        AND (low  IS NULL OR open IS NULL OR low  <= open)
        AND (low  IS NULL OR low  <= close)
    ),
    CONSTRAINT chk_quotes_volume CHECK (volume IS NULL OR volume >= 0)
);
-- для выборки «последние котировки по всем активам» / срезов по времени.
CREATE INDEX idx_quotes_quote_time ON quotes (quote_time);

-- =============================================================================
-- 5. ТОРГОВЫЕ СТРАТЕГИИ
-- =============================================================================
CREATE TABLE strategies (
    id          SERIAL       PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    description TEXT,
    type        VARCHAR(20)  NOT NULL,
    created_by  INTEGER,
    CONSTRAINT chk_strategies_name CHECK (length(trim(name)) > 0),
    CONSTRAINT chk_strategies_type CHECK (
        type IN ('SMA', 'RSI', 'MACD', 'BOLLINGER')
    ),
    CONSTRAINT fk_strategies_created_by
        FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX idx_strategies_created_by ON strategies (created_by);

-- =============================================================================
-- 6. ПАРАМЕТРЫ СТРАТЕГИЙ
-- =============================================================================
CREATE TABLE strategy_parameters (
    id            SERIAL       PRIMARY KEY,
    strategy_id   INTEGER      NOT NULL,
    param_name    VARCHAR(50)  NOT NULL,
    default_value VARCHAR(100) NOT NULL,
    CONSTRAINT fk_strategy_parameters_strategy
        FOREIGN KEY (strategy_id) REFERENCES strategies(id) ON DELETE CASCADE,
    CONSTRAINT uq_strategy_parameter UNIQUE (strategy_id, param_name),
    CONSTRAINT chk_strategy_parameters_name CHECK (length(trim(param_name)) > 0)
);

-- =============================================================================
-- 7. ЗАПУСКИ БЭКТЕСТОВ
-- =============================================================================
CREATE TABLE backtest_runs (
    id           SERIAL        PRIMARY KEY,
    user_id      INTEGER       NOT NULL,
    strategy_id  INTEGER       NOT NULL,
    asset_id     INTEGER       NOT NULL,
    start_date   DATE          NOT NULL,
    end_date     DATE          NOT NULL,
    initial_cash NUMERIC(16,2) NOT NULL,
    created_at   TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_backtest_runs_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_backtest_runs_strategy
        FOREIGN KEY (strategy_id) REFERENCES strategies(id) ON DELETE RESTRICT,
    CONSTRAINT fk_backtest_runs_asset
        FOREIGN KEY (asset_id) REFERENCES assets(id) ON DELETE RESTRICT,
    CONSTRAINT chk_backtest_runs_date CHECK (end_date >= start_date),
    CONSTRAINT chk_backtest_runs_cash CHECK (initial_cash > 0)
);
CREATE INDEX idx_backtest_runs_user_id     ON backtest_runs (user_id);
CREATE INDEX idx_backtest_runs_strategy_id ON backtest_runs (strategy_id);
CREATE INDEX idx_backtest_runs_asset_id    ON backtest_runs (asset_id);

-- =============================================================================
-- 8. ПАРАМЕТРЫ ЗАПУСКА БЭКТЕСТА
-- =============================================================================
CREATE TABLE backtest_run_parameters (
    backtest_run_id       INTEGER      NOT NULL,
    strategy_parameter_id INTEGER      NOT NULL,
    param_value           VARCHAR(100) NOT NULL,
    CONSTRAINT pk_backtest_run_parameters
        PRIMARY KEY (backtest_run_id, strategy_parameter_id),
    CONSTRAINT fk_backtest_run_parameters_run
        FOREIGN KEY (backtest_run_id) REFERENCES backtest_runs(id) ON DELETE CASCADE,
    CONSTRAINT fk_backtest_run_parameters_parameter
        FOREIGN KEY (strategy_parameter_id) REFERENCES strategy_parameters(id) ON DELETE RESTRICT
);
-- pk покрывает выборку по backtest_run_id; индекс нужен для обратной связи (fk).
CREATE INDEX idx_backtest_run_parameters_param ON backtest_run_parameters (strategy_parameter_id);

-- =============================================================================
-- 9. СДЕЛКИ
-- =============================================================================
CREATE TABLE trades (
    id              SERIAL       PRIMARY KEY,
    backtest_run_id INTEGER        NOT NULL,
    side            VARCHAR(4)     NOT NULL,
    quantity        NUMERIC(16, 8) NOT NULL,
    price           NUMERIC(16, 8) NOT NULL,
    trade_time      TIMESTAMP      NOT NULL,
    CONSTRAINT fk_trades_run
        FOREIGN KEY (backtest_run_id) REFERENCES backtest_runs(id) ON DELETE CASCADE,
    CONSTRAINT chk_trades_side  CHECK (side IN ('BUY', 'SELL')),
    CONSTRAINT chk_trades_qty   CHECK (quantity > 0),
    CONSTRAINT chk_trades_price CHECK (price > 0)
);
COMMENT ON COLUMN trades.quantity        IS 'количество единиц актива';
COMMENT ON COLUMN trades.price           IS 'за единицу актива';
CREATE INDEX idx_trades_run_time ON trades (backtest_run_id, trade_time);

-- =============================================================================
-- 10. КРИВАЯ КАПИТАЛА
-- =============================================================================
CREATE TABLE equity_curves (
    backtest_run_id INTEGER        NOT NULL,
    point_time      TIMESTAMP      NOT NULL,
    equity          NUMERIC(16, 2) NOT NULL,
    PRIMARY KEY (backtest_run_id, point_time),
    CONSTRAINT fk_equity_curves_run
        FOREIGN KEY (backtest_run_id) REFERENCES backtest_runs(id) ON DELETE CASCADE
);
COMMENT ON COLUMN equity_curves.equity          IS 'текущий капитал (денежные средства + стоимость открытой позиции)';

-- =============================================================================
-- 11. ЖУРНАЛ ДЕЙСТВИЙ ПОЛЬЗОВАТЕЛЕЙ
-- =============================================================================
CREATE TABLE audit_logs (
    id          SERIAL       PRIMARY KEY,
    user_id     INTEGER,
    action_type VARCHAR(50)  NOT NULL,
    entity_type VARCHAR(50),
    entity_id   INTEGER,
    description TEXT,
    logged_at   TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_logs_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    CONSTRAINT chk_audit_logs_entity CHECK (
        (entity_type IS NULL) = (entity_id IS NULL)
    ),
    CONSTRAINT chk_audit_logs_action CHECK (length(trim(action_type)) > 0)
);

COMMENT ON COLUMN audit_logs.entity_type IS 'имя таблицы, над объектом которой выполнено действие';
COMMENT ON COLUMN audit_logs.entity_id   IS 'id записи в таблице entity_type; заполняется вместе с entity_type';

CREATE INDEX idx_audit_logs_user_time   ON audit_logs (user_id, logged_at DESC);
CREATE INDEX idx_audit_logs_logged_at   ON audit_logs (logged_at DESC);
CREATE INDEX idx_audit_logs_entity      ON audit_logs (entity_type, entity_id);
