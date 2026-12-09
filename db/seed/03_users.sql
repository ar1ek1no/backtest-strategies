-- Тестовые пользователи и пароли для лабораторной 7.
-- Пароли хранятся как sha256$<hex>; это учебная реализация, не для продакшена.

INSERT INTO roles (name, description) VALUES
    ('admin', 'Администратор: пользователи, журнал, справочники')
ON CONFLICT (name) DO NOTHING;

UPDATE users SET password_hash = 'sha256$09f4245e05cc5655f43aa5b52b9b599f5e02cf938cda849d83dcb1a16e35ba0d' WHERE login = 'nadin';
UPDATE users SET password_hash = 'sha256$d11429dfdf9e88dd4763fbda2729808c25b4e481ef851dc12ac0057d8e0c8e90' WHERE login = 'matvey';
UPDATE users SET password_hash = 'sha256$93fa20ef07c6c1cd1cbd6d630ef41f6c0d6d4f9d81a888e684d21577ad6e27fe' WHERE login = 'olga';
UPDATE users SET password_hash = 'sha256$f3a08382ce7659823189350f0c715a7b5cb2d915b2c5d2360dc06f6d087c7431' WHERE login = 'sergey';
UPDATE users SET password_hash = 'sha256$6b93ccba414ac1d0ae1e77f3fac560c748a6701ed6946735a49d463351518e16' WHERE login = 'guest';

INSERT INTO users (login, password_hash, role_id, email)
SELECT 'admin', 'sha256$240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9', roles.id, 'admin@backtest.local'
FROM roles WHERE roles.name = 'admin'
ON CONFLICT (login) DO NOTHING;

-- Пароли для демонстрации:
--   admin / admin123
--   nadin / nadin123
--   matvey / matvey123
--   olga / olga123
--   sergey / sergey123
--   guest / guest123
