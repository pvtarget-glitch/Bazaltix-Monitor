# Bazaltix Monitor

**0.1.0 · Предварительная версия** · [English](#english) · [Roadmap](ROADMAP.md) · [MIT](LICENSE)

Локальная панель доступности сервисов. Один контейнер, SQLite и русскоязычный интерфейс. Работает самостоятельно, без облака, Docker Socket и других продуктов Bazaltix.

## Установка на Linux

Нужны Docker Compose v2 и OpenSSL.

```bash
git clone https://github.com/pvtarget-glitch/Bazaltix-Monitor.git
cd Bazaltix-Monitor
./setup.sh
```

При первом запуске скрипт создаёт .env и печатает пароль администратора. Храните его в безопасном месте. Откройте [панель](http://127.0.0.1:8150). Для обновления выполните `git pull --ff-only && ./setup.sh`. После правок .env повторите `./setup.sh`. Изменить порт можно через MONITOR_PORT. База /app/data/monitor.sqlite хранится в томе monitor_data. Не удаляйте том при обновлении.

Контейнер использует сеть хоста и слушает только 127.0.0.1. Администратор может проверять внутренние адреса хоста. Давайте доступ только доверенным пользователям. Для обнаружения отказа самого хоста установите Monitor на другую машину с доступом к сервисам.

## Первая проверка

Добавьте HTTP-проверку `http://127.0.0.1:8150/api/health` или нажмите «Найти Bazaltix» и выберите приложение. Сохраните и дождитесь первого результата. Поиск проверяет только известные адреса CRM, Forms, Docs, Desk, Portal, Analytics и Hub. Для нестандартных адресов задайте переменные вида FORMS_URL. Для CMS укажите CMS_URL с базовым адресом сайта.

| Тип | Пример | Условие успеха |
| --- | --- | --- |
| HTTP(S) | https://example.org/health | GET возвращает 200–399. Переходы по редиректам отключены. HTTPS проверяет доверие и имя хоста |
| TCP | 127.0.0.1:5432 | Удалось установить соединение |
| DNS | example.org | Системный резолвер вернул адрес |

До 100 проверок с интервалом 1, 5 или 15 минут. Тайм-аут 8 секунд. Используйте адреса без секретов, параметров запроса и авторизации. Для HTTPS за 14 дней до истечения сертификата создаётся одно предупреждение на дату истечения.

По умолчанию три ошибки подряд открывают инцидент. Порог можно менять от 1 до 10. Успех закрывает инцидент и показывает время с первой ошибки. Во время паузы новые измерения не создаются. Если инцидент уже открыт, пауза входит в период до подтверждения восстановления. Доступность за 24 часа считается как доля успешных измерений. История измерений хранится 30 дней, событий — 90 дней. Удаление сервиса удаляет его историю.

## Уведомления

Заполните нужную группу в .env и запустите ./setup.sh. Без настройки события доступны в журнале.

- Telegram — TELEGRAM_TOKEN и TELEGRAM_CHAT. Сначала начните диалог с ботом или добавьте его в группу.
- Почта — SMTP_HOST, SMTP_PORT, SMTP_FROM, SMTP_TO. Для авторизации укажите SMTP_USER и SMTP_PASSWORD. Порт 465 использует TLS с момента подключения, остальные порты требуют STARTTLS.

В канал передаются имя сервиса и текст события. При ошибке доставки выполняется до пяти попыток с увеличением задержки. После исчерпания попыток проверьте настройки канала и счётчик ошибок в панели.

## Страница статуса

[Страница статуса](http://127.0.0.1:8150/status) и /api/status доступны без входа. По умолчанию список пуст. Включайте публикацию у отдельных сервисов и используйте нейтральные названия. Видны имя, статус, доступность за сутки, время и результаты последних 60 проверок с задержкой. Адреса и диагностика скрыты.

Для внешнего доступа настройте отдельный HTTPS-хост с обратным прокси. Разрешите только GET по точным путям /status, /api/status, /logo.svg и ресурсы /static/. Закройте остальные маршруты.

## Необязательная интеграция с Hub

[Hub 0.8.1](https://github.com/pvtarget-glitch/Bazaltix-Hub) поддерживает Monitor в каталоге и локальном агенте. Для единого входа разместите оба репозитория рядом и следуйте [инструкции SSO](https://github.com/pvtarget-glitch/Bazaltix-Hub/blob/main/SSO.md). Команда подключения из каталога Hub — `python3 pair.py enable monitor --apply`. Она перезапускает приложения. Доступ через Hub даёт полные права администратора Monitor. Локальный вход по паролю сохраняется.

## Тесты

Python 3.12 и OpenSSL. Тесты используют временные базы и локальные серверы.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python3 -m unittest -q
```

## English

Bazaltix Monitor 0.1.0 is a standalone Linux uptime monitor with a Russian UI. Run ./setup.sh with Docker Compose v2 and OpenSSL. Sign in at http://127.0.0.1:8150 with the generated password. Keep .env private. The container uses host networking and only binds to loopback. Grant access only to trusted administrators.

Check HTTP(S), TCP or DNS, review latency and incidents, and optionally configure Telegram or TLS email in .env. Samples expire after 30 days and events after 90 days. The unauthenticated /status page shows only explicitly published services. Hub integration is optional.
