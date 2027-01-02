# Bazaltix Monitor · Roadmap

0.4.0 · Центр уведомлений Hub. Monitor сообщает о сбоях, восстановлении и сроке действия TLS. Из события можно открыть карточку сервиса. Адреса и результаты проверок остаются в Monitor.

0.3.0 · Прямая доставка событий в Notify и проверка канала.

0.2.0 · Окна обслуживания, проверка уведомлений, повтор доставки и связь с Desk.

[README](README.md) · [English](#english) · [Bazaltix](https://github.com/pvtarget-glitch/Bazaltix-Foundation/blob/main/CATALOG.md)

## 0.1.0

- [x] Автономная установка и ручное добавление сервисов.
- [x] HTTP(S), TCP, DNS, время ответа и срок действия сертификата.
- [x] История проверок и настраиваемый порог инцидента.
- [x] Пауза, журнал, очередь Telegram и SMTP с повторами.
- [x] Локальные тесты отказа, восстановления и изоляции публичных данных.

## 0.2.0

- [x] Тестовая отправка уведомлений и ручной повтор доставки.
- [x] Обслуживание по расписанию с учётом часового пояса.
- [x] Опциональное создание обращения в Desk при длительном сбое.

## Дальше

- [ ] Группы сервисов на странице статуса.

## English

Monitor 0.2.0 adds local-time maintenance windows, channel tests, retries and opt-in Desk tickets. Pair with Desk 0.6.0 via Hub 0.12.1 or set matching DESK_KEY and MONITOR_KEY plus DESK_URL in Monitor. Test the connection and enable routing per check.

The 0.1.0 preview covers standalone setup, HTTP(S), TCP, DNS, TLS expiry, incident thresholds, maintenance pauses and alert queues. Status groups are planned.
