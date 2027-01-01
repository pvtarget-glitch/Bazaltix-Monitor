#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
if [ ! -e .env ]; then
  password=$(openssl rand -hex 18)
  (set -C; sed "s/^ADMIN_PASSWORD=.*/ADMIN_PASSWORD=$password/" .env.example >.env)
  printf 'Пароль администратора сохранён в .env  %s\n' "$password"
fi
docker compose up -d --build
echo "Bazaltix Monitor · http://127.0.0.1:$(sed -n 's/^MONITOR_PORT=//p' .env | head -1)/"
