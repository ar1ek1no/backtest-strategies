#!/usr/bin/env bash
# Резервная копия базы приложения.
# Запуск: bash db/backup.sh
set -e
mkdir -p backups
STAMP=$(date +%Y-%m-%d_%H-%M)
docker exec backtest_strategies pg_dump -U user -d backtest_strategies -F c \
  > "backups/backtest_strategies_${STAMP}.dump"
echo "готово: backups/backtest_strategies_${STAMP}.dump"
