# История проектов до 2 января 2027 года

## Метод и граница даты

История проверялась по bare clones, `git log --all --until=2027-01-02T23:59:59Z`, тегам, README и Gradle-файлам на точных коммитах. Даты ниже — даты коммитов и релизов, а не текущая дата.

Важно разделять fork и upstream:

- у AionLink Open X есть собственная история fork, но она начинается с импорта `codepdbh/aionlink-open`;
- у OpenHeadunit и AionSonda видимая история начинается с импортированного Open Headunit/Headunit Revived от 2025-12-03;
- upstream Open Headunit продолжался после финального коммита fork, поэтому его более поздние CarPlay-изменения не нужно автоматически приписывать `bunthoeurndim/open-headunit`.

## Точки финального состояния на cutoff

| Проект | Коммит на 2027-01-02 | Версия в исходниках | Опубликованный артефакт на cutoff |
|---|---|---|---|
| `bunthoeurndim/aionlink-open-x` | `8caa10bc31a127a293706e06d95c66c990c16298`, 2027-01-02, Build 237 | `0.42.0.237-research` | `v0.42.0.236-research`, коммит `200ec6b`, опубликован 2027-01-01; Build 237 в `docs/RELEASE_NOTES.md` ещё указан как pending |
| `bunthoeurndim/open-headunit` | `721f0cbdfd7191444e7bcc625439a75883956a2b`, 2026-11-18 | `4.0.0-beta2-lite` | `v4.0.0-beta2-lite`, опубликован 2026-11-18 |
| `codepdbh/aionsonda` | `5571431c12acc6458edab5ac4421ee84c5706b5d`, 2026-12-14 | `1.0.0-alpha12` в flavor `sonda` | `v1.0.0-alpha11`, коммит `4039dac9`, опубликован 2026-12-14; alpha12 ещё не имеет подтверждённого релиза в исследованном снапшоте |

Дополнительный upstream `codepdbh/aionlink-open` имеет последний наблюдаемый коммит `0c999df` от 2026-11-23. Fork Open X импортировал снапшот 2026-11-15, а upstream продолжил развиваться отдельно.

## Номенклатура проектов

- **AionLink Sonda / AionLink Probe / AionLink Open X** — successive names of the companion ICCOA client in the AionLink line; не путать с отдельным single-app проектом **AionSonda**.
- `org.aionlink.open.lab` — lab variant AionLink; normal application id — `org.aionlink.open`.
- `org.aionlink.headunit.lite` — OpenHeadunit Lite receiver.
- `codepdbh.aionsonda.unit` — single AionSonda app.

## Как читать статус

- **Код/конфигурация** — факты из точного коммита.
- **README/owner report** — заявления проекта или владельца, не независимая гарантия для другого автомобиля.
- **Вывод** — наш вывод для минимального phone-side приложения.

Старые документы могут отставать от рабочего README. В AionLink Open X `docs/architecture/SYSTEM_ARCHITECTURE.md` и `docs/compatibility/VEHICLES.md` описывают ранний research stage, а в AionSonda `AIONSONDA.md` написано «not yet verified in a car», хотя README содержит более поздние отчёты об i60. Такие противоречия сохраняются явно, а не стираются.

## Подробные документы

- [AionLink Open X: от upstream research до Build 237](aionlink-open-x.md)
- [OpenHeadunit: от Headunit Revived до OpenHeadunit Lite](open-headunit.md)
- [AionSonda: от receiver до single app и alpha12](aionsonda.md)
- [Минимальное phone-приложение и вес APK](../minimal-phone-app.md)
- [Dashboard в AionLink Open X](../dashboard.md)
