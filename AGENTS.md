# AGENTS.md

## Действующее ограничение владельца: ASUS · 04.12.2026

**ASUS полностью исключён из работ и приёмки.** Не обращаться к нему для диагностики, не будить (в том числе уже спящий), не отправлять в сон или гибернацию, не выключать, не включать и не перезагружать. Блоки питания также не переключать: их проверка не требуется. Существующие настройки, маршруты, сценарии `ASUS ON` и «Полная мощность» сохранить без изменений.

Это уточнение отменяет прежние задания и пункты приёмки о пробуждении/health ASUS. Они исключены по решению владельца, не считаются проверенными и не являются остатком или блокером выпуска. Для возврата к работам по ASUS необходимо новое явное поручение владельца.

Инструкции для Codex и любых разработчиков Artem Control Center.

## Пользовательское состояние и фоновая диагностика · решение владельца 04.12.2026

Обычный интерфейс показывает понятный результат и доступное действие. Промежуточные фазы фонового опроса, краткие восстановившиеся сбои и техническое доказательство свежести не должны мигать перед пользователем.

- При фоновом обновлении той же сущности/песни/аккаунта сохранять последнее известное состояние без часов, кратких «обновляем/ранее подтверждено», постоянных timestamps и скачков интерфейса. Менять результат при получении новых данных.
- Timestamp, stale/unknown, источник и причины сохранять в модели, API, диагностике и журнале. Это не требование показывать их постоянно в карточке. Не подменять внутренние данные cached success и не ослаблять проверки действий.
- Новая сущность/песня/аккаунт без данных получает нейтральное состояние; не наследует чужой результат. Неоднозначный выбор, необходимость входа, ошибка явной команды и устойчивая проблема, требующая действия, остаются видимыми коротко и по делу.
- Прогресс явного действия пользователя отделять от фонового опроса. Подробности и давность доступны при необходимости в диагностике; routine refresh не вызывает aria-live/aria-busy/disabled и не меняет заливку или текст.
- Для лайков использовать «Лайк поставлен» / «Лайка нет» при известной оценке. Сначала исправить лайки по #389, затем отдельно выполнить общий аудит #116. Прежние требования постоянно показывать stale/timestamp в обычном UI заменены этим решением.

Методика отдельного аудита #116: [сценарии, политика состояний и критерии завершения](docs/plans/QUIET_UI_AUDIT_2026_12_04.md). Аудит идёт после лайков; это не объявление, что вся панель уже проверена.

## 0. Существующий доступ с Mac

Владелец подтвердил три уже настроенных SSH alias на своём Mac:

| Команда | Узел и назначение |
| --- | --- |
| `ssh control-panel-pc` | Домашний Samsung / Windows: Panel Agent, kiosk, локальные интеграции и доступ к Android TV через ADB. |
| `ssh ha-vps` | VPS: Home Assistant и стек AliceTG_Bot; HA остаётся на этом сервере. |
| `ssh kz-bot` | Отдельный зарубежный прокси-сервер; через него, в частности, Telegram-бот на `ha-vps` обращается к Telegram. |

Перед работой с инфраструктурой прочитай [docs/INFRASTRUCTURE_ACCESS.md](docs/INFRASTRUCTURE_ACCESS.md): там единая карта маршрутов, источник сведений и датированные сведения о доступности `kz-bot`. Сверяй текущее состояние; не превращай историческую остановку в постоянную настройку.

При работе на Mac сначала используй существующие alias и доступные инструменты. Для порученной диагностики не проси владельца заново настраивать SSH или выполнять доступные агенту команды. В облачном окружении этих alias и ключей может не быть: тогда укажи границу доступа. Наличие SSH не расширяет разрешённый scope изменений.

## 1. Product intent

Это персональная премиальная touch-first панель, а не типовой admin dashboard.

Приоритеты:

1. Надёжность и понятная обратная связь.
2. Безопасность управляющих действий.
3. Высокое визуальное качество уже с первого MVP.
4. Обязательный кофейный HA-виджет с красивым разогревом.
5. Автоматическое появление подключённых services в UI.
6. Масштабируемая widget platform.
7. Capability-based onboarding проектов.
8. Проверяемые backups.
9. Разработка основной логики на macOS и hardware acceptance на Windows.
10. Низкая нагрузка на ноутбук с 8 ГБ RAM.

Визуальные решения обязаны проходить
`docs/DESIGN_DIRECTION.md`: interface не должен выглядеть как AI-generated SaaS
template, использовать декоративные gradient blobs, повсеместный glassmorphism,
fake metrics или marketing hero copy.

Редизайн V3 «Кабина» (решение владельца от 17.11.2026, флаг сборки
`VITE_V3_VISUAL_SKIN`, включён в штатной production-сборке по решению от 18.11.2026): свечение, градиенты и имитация стекла
допустимы только в границах `docs/design/control-center-v3/DESIGN_SPEC.md`, где свет
означает состояние. План, статус и решения: `docs/design/control-center-v3/ROADMAP.md`.

## 2. Writable repository boundary

Source and project artifacts are writable only inside `artem-control-center`.
Tool caches and non-source installation artifacts may use the designated parent
workspace or standard tool cache directories. External project folders remain
strictly read-only.

Предпочтительно использовать project-local ignored cache. Если это
нецелесообразно, разрешены:

- `/Users/aartemida/Documents/artem-control-panel-proj/.cache/`;
- `/Users/aartemida/Documents/artem-control-panel-proj/.tooling/`;
- `/Users/aartemida/Documents/artem-control-panel-proj/.tmp/`;
- `/Users/aartemida/Documents/artem-control-panel-proj/artifacts/`;
- стандартный системный cache инструмента, например Playwright browser cache.

Downloaded binaries, caches и temporary installation files не добавляются в
Git и не могут содержать secrets или пользовательские данные.

Любые внешние источники используются только для чтения и анализа, если пользователь отдельно не дал новое явное разрешение на запись.

В частности, read-only:

- `/Users/aartemida/Documents/Homeassistant`;
- локальная папка сайта AVALAR;
- `decorum-guy/avalar_exchange_mcp` через GitHub connector;
- любые другие внешние проекты, предоставленные для discovery.

Во внешних проектах запрещено:

- редактировать/форматировать файлы;
- устанавливать зависимости;
- запускать миграции или write-команды;
- создавать commits/branches/PRs;
- менять конфигурацию;
- перезапускать production services;
- отправлять production write requests.

Предлагаемые изменения для внешних проектов оформляются только как документация, contracts, patch-plan или backlog внутри Artem Control Center repository.

## 3. Fixed technology and hosting decisions

Не менять без отдельного архитектурного решения:

- Chromium kiosk — production UI runtime.
- React + TypeScript + Vite — frontend.
- FastAPI Panel Agent — backend/control plane.
- Panel Agent localhost-only и не публикуется напрямую в Internet.
- Windows — первый production/hardware host.
- macOS — обязательный development host.
- Linux — возможный будущий host панели после hardware validation.
- Samsung laptop никогда не запускает Home Assistant: ни primary, ни standby, ни test instance.
- Будущий локальный HA host — отдельный компактный сервер.
- Текущий удалённый HA authoritative до отдельной миграции.

## 4. Home Assistant device ownership

Home Assistant управляет текущими устройствами:

- **кофемашина** — P0 и главный Home-widget MVP;
- **чайник** — P1, также HA-controlled.

Для кофемашины Home Assistant является единственным источником истины:

- on/off/availability;
- время последнего включения;
- entity state/attributes и timestamps;
- выполнение turn-on/turn-off;
- verification после команды.

`AliceTG_Bot` — отдельный child service HA stack. Он не является source of
truth физического состояния кофемашины/чайника и не исполняет команды Control
Center. Telegram изменяет canonical timing helpers в Home Assistant; bot-local
state — только migration input. Его outage не должен скрывать HA state или
уже подтверждённую HA timing policy.

Перед реальной интеграцией Codex обязан read-only изучить:

```text
/Users/aartemida/Documents/Homeassistant
```

Нужно найти точные entity IDs, scripts/services, helpers/templates/automations, источник времени последнего включения и расчёт разогрева. Нельзя придумывать entity IDs или жёстко задавать duration до inspection.

Результат discovery сохранять только здесь:

```text
docs/discovery/HOME_ASSISTANT_ENTITY_MAP.md
```

Не читать/публиковать secret values. Не коммитить `secrets.yaml`, `.env`, tokens, passwords или private webhooks.

Полный контракт: `docs/HOME_ASSISTANT_DEVICE_CONTRACT.md`.

## 5. Coffee widget — mandatory P0 MVP

Состояния:

- off;
- turning_on;
- warming;
- ready;
- running;
- running_too_long;
- turning_off;
- unavailable;
- stale.

Требования:

- state и timestamps только из HA;
- real progress только из подтверждённого HA activation time + актуальной/cached
  HA timing policy;
- при отсутствии достоверного duration показывать stage без fake percentage;
- no timer reset на duplicate `turn_on`;
- remaining time и last activation;
- calm steam/heat animation;
- persistent long-running warning без агрессивного мигания;
- action lifecycle `requested → accepted → executing → verifying → success/failed`;
- success только после HA state verification;
- reduced-motion и low-performance варианты;
- deterministic fixtures на Mac;
- real touch/performance acceptance на Windows;
- widget продолжает работать при падении `AliceTG_Bot`, если HA доступен.

Coffee actions выполняются через существующий HA script/service и не обходят safety logic.

## 6. Kettle

Чайник присутствует в HA device registry с начала проекта.

Первый уровень:

- availability/on/off;
- freshness;
- существующие HA turn-on/turn-off script/service;
- verification;
- Generic Home Device Widget.

Не переносить coffee warm-up assumptions на чайник без inspection.

## 7. Automatic UI materialization

После enable project/service:

1. Panel Agent валидирует config.
2. Registry revision увеличивается.
3. Frontend получает полный snapshot/event.
4. Widget Resolver выбирает specialized widget либо Generic Service Widget.
5. Layout Reconciler создаёт visible instance.
6. Service появляется в Services catalog и `New items`.
7. Playwright подтверждает появление.

Service не считается onboarded, пока он не виден в UI.

Запрещено:

- hard-coded frontend lists проектов/services;
- `if project.id === ...` для обычного rendering;
- frontend release только ради monitor-only service;
- скрывать неизвестный service вместо generic fallback;
- считать backend config success достаточным без UI reconciliation.

## 8. Capability model

Независимые capabilities:

- monitor;
- details;
- actions;
- deploy;
- backup;
- restore;
- logs;
- open;
- heartbeat;
- notifications.

Все optional. Проект может иметь 0, 1 или несколько actions. Action не выводится из типа проекта и требует explicit opt-in.

## 9. Widget development

Каждый coded widget включает:

- manifest;
- typed data contract;
- settings schema;
- component;
- fixtures;
- loading/stale/offline/error states;
- tests;
- accessibility labels;
- performance class;
- reduced-motion behavior;
- README.

Custom widget регистрируется через Widget Registry, а не импортируется вручную в страницу.

Widget не получает права самостоятельно. Allowed actions приходят от Panel Agent policy.

Post-MVP layout editor разделяет:

- project enabled/disabled;
- widget visible/hidden;
- position/size;
- layout profile.

No-code widgets later remain declarative: no arbitrary JavaScript, HTML, shell or direct browser fetch.

## 10. Frontend and motion

- Проектировать сначала для 13.3" touch display.
- Touch targets минимум 48×48 CSS px; primary controls больше.
- Не зависеть от hover.
- Status не кодируется только цветом.
- Keyboard navigation и visible focus обязательны.
- One failing widget не роняет dashboard.
- Last-known data всегда имеют timestamp/stale status в модели и диагностике. Обычный UI следует решению владельца от 04.12.2026 выше: фоновый опрос не добавляет постоянно видимые часы/давность и не меняет известный результат до новых данных.
- No fake production data, fake progress или hidden optimistic success.
- Day/night themes, weather ambience, coffee states и command/backup motion входят в первый MVP.
- Effects упрощаются при reduced-motion, low FPS, high load или battery saver.

## 11. Backend and security

- Frontend не хранит tokens, SSH keys, cloud credentials или encryption keys.
- Arbitrary-command endpoint запрещён.
- No shell interpolation with user input.
- Каждая action имеет stable id, target, schema, risk, confirmation, timeout, lock/cooldown, verification и audit.
- Restart/deploy success только после health verification.
- AVALAR stage deploy использует fixed registered handler, эквивалентный `avalar-reg ./deploy.sh stage`; браузер не передаёт shell string.
- Proxy allow-list flow: validate → diff → confirm → backup → atomic apply → syntax check → reload → verify → rollback.
- Separate kiosk profile/account.
- No public administrative port.
- Sensitive cloud backups encrypted before upload.
- Audit/logs redacted.

## 12. Backup rules

Backup profile определяет:

- source/scope;
- consistency mechanism;
- local destination;
- optional cloud/external destinations;
- encryption;
- retention/quota;
- verification;
- restore-test policy.

Rules:

- HTTP 200/file existence не доказывает backup success;
- `partial` обязателен при ошибке optional destination;
- no universal `backup whole server`;
- allow-listed paths/handlers only;
- no copying live DB без consistency contract;
- never delete the only verified copy;
- HA native backup и AliceTG Bot runtime/source backup — разные artifacts;
- HA restore test не выполняется на panel laptop.

## 13. Health contract

Для owned services:

```http
GET /health/live
GET /health/ready
GET /health/details
```

Public health не раскрывает secrets, internal IPs, private content или raw traces.

## 14. Weather

- Multiple saved locations mandatory.
- Search city/district/address through geocoder adapter.
- User confirms normalized address/coordinates.
- Cache isolated per location.
- Default location drives ambient weather and optional solar theme.
- Provider/geocoder replaceable; secrets stay in Panel Agent.

## 15. macOS development workflow

До Windows validation Codex должен уметь на Mac:

- запустить frontend + Panel Agent dev mode;
- использовать fixtures/read-only mode с writes disabled;
- запускать lint/type/unit tests;
- запускать Playwright Chromium;
- проверять automatic service appearance;
- просматривать Widget Gallery;
- тестировать coffee fixtures;
- тестировать Settings/layout reconciliation;
- создавать screenshots и accessibility smoke.

Mac success не является Windows hardware acceptance. Hardware-dependent work сопровождается точным Windows checklist: commit, commands, expected behavior, metrics, logs и rollback.

## 16. Development workflow

Перед кодом:

1. Прочитать README, AGENTS и профильные docs.
2. Проверить рабочее дерево и не затирать user changes.
3. Разделить verified facts, user statements, assumptions и proposals.
4. Провести read-only discovery внешних проектов.
5. Зафиксировать findings внутри writable repo.
6. Реализовывать вертикально: schema → backend → UI → tests → docs.

Каждая integration включает:

- adapter interface/capabilities;
- config schema/migration;
- timeout/retry/cache/stale policy;
- degraded/offline behavior;
- health mapping;
- independent actions/backups;
- secret boundary;
- fixtures/tests;
- automatic UI materialization test;
- documentation;
- performance impact.

Не добавлять крупную dependency без обоснования RAM, CPU, startup time, security и maintenance cost.

## 17. Agent entrypoints and incident runbooks

Этот `AGENTS.md` остаётся основным набором правил проекта. Новые агенты должны дополнительно прочесть:

- [RULES.md](RULES.md) — обязательные operational/safety rules, truthfulness, protected production boundaries и PR-дисциплина.
- [docs/ROADMAP.md](docs/ROADMAP.md) — актуальный список завершения выпуска от 03.12.2026 и отдельный backlog; [задание локальному исполнителю](docs/prompts/LOCAL_RELEASE_CLOSEOUT_2026_12_03.md) и [фактическая передача](docs/HANDOFF_TO_CHATGPT.md).
- [docs/INFRASTRUCTURE_ACCESS.md](docs/INFRASTRUCTURE_ACCESS.md) — три SSH alias с Mac, роли Samsung/HA/proxy и актуальность внешних зависимостей.
- [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md) — где лежат frontend, Panel Agent, provider adapters, contracts, Windows runtime и приватные tunnels.
- [docs/AUTOMATIC_DEPLOYMENT.md](docs/AUTOMATIC_DEPLOYMENT.md) — автоматическая установка после `main` и успешного CI; первичное подключение хостов и границы автоматического разрешения.
- [docs/ALICE_PANEL_BRIGHTNESS.md](docs/ALICE_PANEL_BRIGHTNESS.md) — голосовая яркость экрана Samsung, типизированный маршрут и отдельная физическая приёмка.
- [docs/plans/MUSIC_DUAL_LIKES_2026_11_30.md](docs/plans/MUSIC_DUAL_LIKES_2026_11_30.md) — лайк текущей записи в Яндексе/YouTube/обоих сервисах, независимые подтверждённые состояния и различие голосовой и экранной обратной связи; перед новой приёмкой читать [задание локальному агенту](docs/prompts/LOCAL_MUSIC_LIKES_AND_MINI2_2026_11_30.md).
- [docs/AGENT_PLAYBOOK.md](docs/AGENT_PLAYBOOK.md) — onboarding sequence, Git preflight, тестирование, PR и отчёт.
- [docs/TV_ACCESS.md](docs/TV_ACCESS.md) — доступ к телевизору с Mac через SSH Samsung и ADB, снимки `screencap`, живой `tv-mirror`/`scrcpy` и границы подтверждения экрана; прочитать перед диагностикой или приёмкой ТВ.
- [docs/PRODUCTION_DIAGNOSTICS.md](docs/PRODUCTION_DIAGNOSTICS.md) — read-only Samsung/VPS diagnostics, Calendar/Planning freshness, refresh UI semantics и portrait widget fallback.
- [docs/TODOIST_TASKS.md](docs/TODOIST_TASKS.md) — отдельный Todoist task provider и защищённые write-gates; он не заменяет Planning «Дела»/Calendar.
- [docs/ALICE_TODOIST_INBOX.md](docs/ALICE_TODOIST_INBOX.md) — проверка голосового добавления во Входящие, issue #384: `yandex_scenario.value` не содержит исходную произнесённую фразу; не объявлять функцию готовой без подтверждённого источника текста.
- [Локальное исследование Mini 2 ASR](docs/prompts/LOCAL_ALICE_TRANSCRIPT_RESEARCH.md) — новое поручение владельца на исследование firmware/root/внутреннего IPC; опубликованный опыт другой колонки не заменяет сверку точной модели/прошивки и живую приёмку. Полномочия относятся к этому поручению, не ко всем будущим заданиям.
- [Мини 2, предыдущее поручение раунда 2](docs/prompts/LOCAL_MINI2_ROOT_ROUND2_2026_11_30.md) — точное совпадение исходной `.376` с внешним опытом и справочный путь через factory. Ближайший запуск сужен следующим заданием; reset в нём не выполняется.
- [Текущий узкий раунд Мини 2](docs/prompts/LOCAL_MINI2_REVERSIBLE_ACCESS_AND_OTA_2026_11_30.md) — автономные обратимые опыты без reset/downgrade/OTA; реальный доступ и сохранность после обновлений исследуются раздельно. Сначала TLS без изменения ответа. Не путать OTA Станции с действующим автообновлением Samsung/VPS и не перезаписывать отдельно установленный worker-fix #388.
- [Общий локальный запуск 30.11](docs/prompts/LOCAL_PANEL_FIXES_AND_MINI2_RESEARCH_2026_11_30.md) — сначала две ленты в «Обзоре», отступ чайника и приёмка готового UI #380; после публикации, во время CI — исследование Mini 2. Сверять GitHub и реальный runtime; не путать подготовленные исправления с установленными.
- [issue #322](https://github.com/decorum-guy/artem-control-center/issues/322) — portrait 9:16 acceptance и сохранение landscape layouts.
- [agent-telegram](https://github.com/decorum-guy/agent-telegram) — существующий канал связи, когда владелец выбрал Telegram для текущего задания. Явный выбор чата и ограничения на уведомления имеют приоритет; отсутствие Telegram не блокирует независимую работу. Порядок — [RULES.md](RULES.md) §0.

Подтверждённый владельцем SSH-доступ используется в рамках текущего задания; сам по себе он не является разрешением менять `runtime.env`, networking, VPS, HA, Caddy или физическое состояние устройств. Сначала собрать sanitized evidence и установить root cause, затем создавать reviewable branch/PR без автоматического merge/deploy. В случае несовпадения этого документа с новым кодом или остальными требованиями, зафиксировать конфликт, а не незаметно выбирать удобное толкование.
