# Bazaltix Monitor · Roadmap

[README](README.md) · [English](#english) · [Bazaltix](https://github.com/pvtarget-glitch/Bazaltix-Foundation/blob/main/CATALOG.md)

Порядок работ предварительный. Дата выпуска не назначена.

Идея требует отдельной оценки и пока не включена в общий график.

- [ ] **1.** Уточнить сценарии пользователей и определить минимальный набор проверок для пилота.
- [ ] **2.** Проверять доступность заданного HTTP-адреса, время ответа и срок действия сертификата.
- [ ] **3.** Сохранять историю и отличать разовый тайм-аут от устойчивого сбоя.
- [ ] **4.** Добавить уведомления о сбое и восстановлении, интервалы обслуживания и подавление повторов.
- [ ] **5.** Проверить переходы между состояниями на локальном тестовом сервисе.

### Сценарий приёмки

Администратор задаёт адрес своего сайта и порог оповещения. При устойчивом сбое получает одно уведомление, а после восстановления видит длительность простоя.

Сначала проверить этот сценарий без дополнительных интеграций. После отключения связанного сервиса локальные данные должны оставаться доступными.

## English

The order is provisional. No release date has been set.

This concept is awaiting evaluation and is outside the current schedule.

- [ ] **1.** Validate user needs and select a minimal set of checks for a pilot.
- [ ] **2.** Check a configured HTTP endpoint, response time and certificate expiry.
- [ ] **3.** Record history and distinguish a single timeout from a sustained outage.
- [ ] **4.** Add outage and recovery alerts, maintenance windows and duplicate suppression.
- [ ] **5.** Verify state transitions against a local test service.

### Acceptance scenario

An administrator configures a site URL and an alert threshold. A sustained outage sends one alert, followed by a recovery notice with the downtime.

Verify the standalone scenario before enabling any optional integration. After disconnecting a partner, local data must remain accessible.
