<img src="assets/logo.svg" alt="Bazaltix Monitor" width="72" height="72">

# Bazaltix Monitor

**Planned** · [English](#english) · [Roadmap](ROADMAP.md) · [MIT](LICENSE) · `#F43F5E`

Мониторинг доступности собственных сервисов и сроков действия TLS-сертификатов.

**В планах.** В репозитории опубликованы концепция и план разработки. Версии для установки пока нет.

### Самостоятельное использование

Администратор задаёт адрес своего сайта и порог оповещения. При устойчивом сбое получает одно уведомление, а после восстановления видит длительность простоя.

### Планируемые возможности

- Уточнить сценарии пользователей и определить минимальный набор проверок для пилота.
- Проверять доступность заданного HTTP-адреса, время ответа и срок действия сертификата.
- Сохранять историю и отличать разовый тайм-аут от устойчивого сбоя.
- Добавить уведомления о сбое и восстановлении, интервалы обслуживания и подавление повторов.

### Возможные интеграции

| Продукт | Сценарий |
| --- | --- |
| [Desk](https://github.com/pvtarget-glitch/Bazaltix-Desk) | Обращение при длительном сбое |
| [Hub](https://github.com/pvtarget-glitch/Bazaltix-Hub) | Отображение состояния приложений |
| [Flow](https://github.com/pvtarget-glitch/Bazaltix-Flow) | События о сбое и восстановлении |

[План разработки](ROADMAP.md)

## English

Availability checks and TLS certificate expiry monitoring for services you operate.

**Planned.** This repository contains the design and roadmap. There is no installable release yet.

### Standalone use

An administrator configures a site URL and an alert threshold. A sustained outage sends one alert, followed by a recovery notice with the downtime.

### Planned features

- Validate user needs and select a minimal set of checks for a pilot.
- Check a configured HTTP endpoint, response time and certificate expiry.
- Record history and distinguish a single timeout from a sustained outage.
- Add outage and recovery alerts, maintenance windows and duplicate suppression.

### Optional integrations

| Product | Planned use |
| --- | --- |
| [Desk](https://github.com/pvtarget-glitch/Bazaltix-Desk) | Open a ticket for a sustained outage |
| [Hub](https://github.com/pvtarget-glitch/Bazaltix-Hub) | Display application health |
| [Flow](https://github.com/pvtarget-glitch/Bazaltix-Flow) | Emit outage and recovery events |

[Development plan](ROADMAP.md#english)

## Bazaltix

[Каталог приложений · Application catalog](https://github.com/pvtarget-glitch/Bazaltix-Foundation/blob/main/CATALOG.md)

[Foundation](https://github.com/pvtarget-glitch/Bazaltix-Foundation) · [CMS](https://github.com/pvtarget-glitch/Bazaltix-CMS) · [CRM](https://github.com/pvtarget-glitch/Bazaltix-CRM) · [Forms](https://github.com/pvtarget-glitch/Bazaltix-Forms) · [Docs](https://github.com/pvtarget-glitch/Bazaltix-Docs) · [Desk](https://github.com/pvtarget-glitch/Bazaltix-Desk) · [Portal](https://github.com/pvtarget-glitch/Bazaltix-Portal) · [Analytics](https://github.com/pvtarget-glitch/Bazaltix-Analytics) · [Hub](https://github.com/pvtarget-glitch/Bazaltix-Hub) · [Flow](https://github.com/pvtarget-glitch/Bazaltix-Flow)
