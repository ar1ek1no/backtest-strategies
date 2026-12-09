#!/usr/bin/env bash
# Восстановление из дампа: bash db/restore.sh backups/файл.dump
set -e
docker exec -i backtest_strategies pg_restore -U user -d backtest_strategies --clean --if-exists < "$1"
echo "восстановлено из $1"
