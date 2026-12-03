# Roadmap

### Кандидат выпуска · 03.12.2026, вечер

Общее сердце лайков Mini 2, предзагрузка и общий кэш проходят выпуск совместно с #408 и #406. Дополнительно исправлены высота ASUS и наложение блоков питания в «Системе». На Samsung восстановлена работа службы Bluetooth после исчерпания памяти. Замеры до изменения, результат адресного восстановления и пути отката приведены в конце [актуальной передачи](HANDOFF_TO_CHATGPT.md). Статус #405 остаётся отложенным.


## Согласованный следующий выпуск · 03.12.2026

Владелец разрешил реализовать обзорное сердце и общий кэш лайков, выполнить полный CI и опубликовать/установить их вместе с принятым #408. Разрешение на merge и адресную установку этого комплекта уже дано. #405 отложена до завершения выпуска. **[Единое задание локальному исполнителю](prompts/LOCAL_MUSIC_LIKE_CACHE_AND_RELEASE_2026_12_03.md).**

- [x] Владелец нашёл ручной лайк на странице «Музыка», проверил и подтвердил его работу.
- [ ] Составное сердце в обзорном виджете: Яндекс слева, YouTube справа, независимые заливка/контур и компактное окно над виджетом.
- [ ] Общая подготовка при смене песни, ограниченный RAM/SQLite-кэш и browser store, переиспользование сопоставления при записи, сохранение обязательного readback.
- [ ] Измерить запросы и задержки до/после; проверить состояния/гонки/права, обе ориентации, тихие ручные действия и прежние музыкальные маршруты.
- [ ] Общий кандидат с #408/#407 и актуальными документами #406: полный check, production build, адресные браузерные проверки и весь обязательный CI точного SHA.
- [ ] Уже согласованный выпуск и адресная установка, CI main, фактически обслуживаемая версия Samsung, HA/Executor и независимая проверка по протоколу. Обновить отчёт и откат.

## Текущий выпуск · установлен 03.12.2026

Samsung штатно установил `56d3ee0684ad7c9f7b7e7a4f4b1d124c7e8b5209` поверх #400. Все шесть проверок итогового SHA прошли. Состояние очной приёмки и адресный откат приведены в конце передачи. [Выпуск #404](https://github.com/decorum-guy/artem-control-center/pull/404) · [Протокол измерений](HANDOFF_TO_CHATGPT.md#закрытие-выпуска-на-samsung-и-ha--03122026) · [Задание](prompts/LOCAL_RELEASE_CLOSEOUT_2026_12_03.md).

### Установлено и проверено

- [x] #399 и #400 входят в установленное дерево. На Samsung readiness 200, один Edge kiosk. Календарь на обслуживаемой версии прошёл проверку в двух размерах окна.
- [x] Минутная задача использует проверенный `pythonw.exe`, её PowerShell работает без консоли. Контроль захвата фокуса охватил настоящее обновление. За 30 минут после переключения консоль ни разу не вышла поверх панели. Рабочий бюджет и история #388 сохранены.
- [x] Единый TV Executor включает #402 и #403 и завершает медленный YouTube с той же квитанцией. Яндекс принял холодный запуск. Через 3,81 с Android подтвердил включённую подсветку и нужное приложение.
- [x] Локальная очередь исполнила 12 из 12 доставленных шагов громкости. Через настоящую карточку Яндекса до сервиса HA дошли 5 из 12, остальные семь получили `UNKNOWN_ERROR`. Остаток проблемы отслеживается отдельно. [#405](https://github.com/decorum-guy/artem-control-center/issues/405)
- [x] В HA 2026.11.2 установлен `artem_native_devices` 0.1.2 и адресное изменение `cloud.py` YSH 1.1.3. Сохранён патч доступности. На Android и в HA проверены реальное отключение и подключение VPN, YouTube, mute/unmute и повтор VPN при активном соединении.
- [x] В «Зале» доступны Телевизор, Ютуб на телевизоре, ВПН телевизора, Асус. Пять прежних ТВ-сценариев выключены с архивными условиями. Виджет iPhone через свою авторизованную команду «Домой» открыл домашний экран ТВ.
- [x] #388, #401, #402, #403 и #404 смержены в репозитории панели. Совпадение работающих файлов провайдера iCloud с #46 подтверждено до интеграции Git. Проверки main бота прошли, сохранены ранее установленный образ и выключенный автодеплой. Предыдущая приёмка iCloud на тестовом событии остаётся действующей. [AliceTG_Bot #46](https://github.com/decorum-guy/AliceTG_Bot/pull/46)

### Открытая разработка после выпуска

- [x] Сопоставлены внешние request ID, первый входящий кадр WebSocket, решение YSH, сервис HA, вызов Samsung, readback и отправка ответа. В живом протоколе обычный темп дал 4/4, быстрый — 6/12. Шесть `UNKNOWN_ERROR` не имеют входящего кадра в YSH. Разделить Яндекс и Yaha Cloud можно по их журналам. [Результаты](https://github.com/decorum-guy/artem-control-center/issues/405#issuecomment-7378623846).
- [x] **#407 принят адресным ревью** на `ddb8158ab12e`: query больше не блокирует приём следующего relative; сохранены порядок мутаций, ёмкость, квитанции и отсутствие replay. 13 адресных сценариев на точном коде прошли. Исправление ещё не установлено.
- [ ] **#405 остаётся открытой и отложена владельцем до завершения общего выпуска.** Сейчас повторную трассировку быстрых нажатий не выполнять. Последующая проверка касаний/входящих кадров и возможное обращение облачной стороне остаются отдельной задачей. Не выдавать query-fix за устранение внешних потерь.
- [x] В совместном [#408](https://github.com/decorum-guy/artem-control-center/pull/408) на `4e03d8ed22b4` исправлены маски playback. Для отдельной клавиши проверяется бит 2/4, маски 512/514/516/6 прошли. Принятый #407 входит в историю этой головы.
- [x] Код [#409](https://github.com/decorum-guy/artem-control-center/issues/409) прошёл стенд с поздним результатом mute/паузы/play и потерей HTTP-ответа. На физическом Android проверены четыре перехода и три повтора уже достигнутой цели. Хеши, совместимость и адресный откат указаны в [протоколе кандидата](https://github.com/decorum-guy/artem-control-center/blob/4e03d8ed22b4f4b72113227080d2b9a06c1eb2d2/docs/TV_NATIVE_PLAYBACK.md). [CI точной головы](https://github.com/decorum-guy/artem-control-center/pull/408/checks).
- [x] **#408 принят повторным ревью оркестратора** на `4e03d8ed22b4`: 6/6 CI, #407 входит в историю. На точном коде независимо прошли 28 HTTP/Executor тестов, 7 адресных pytest и шесть моделей позднего результата 4,24/5,2 с. Блокеров в проверенной дельте нет; это не новая аппаратная приёмка.
- [ ] **Включить принятый #408 в уже согласованный общий выпуск с музыкальной доработкой.** Установка Executor → Panel Agent → HA 0.2.1/экспорт pause по [протоколу](https://github.com/decorum-guy/artem-control-center/blob/4e03d8ed22b4f4b72113227080d2b9a06c1eb2d2/docs/TV_NATIVE_PLAYBACK.md), с адресными копиями и обратным порядком отката. На Samsung пока #404, в HA — 0.1.2. После установки проверить настоящую карточку, корреляцию, время ответа и Android. #409 закрыта по разработке кандидата; установленный путь ещё требует обновления.

Адресное ревью установленного #404: новых блокеров в квитанции медленного YouTube, позднем результате, отдельном VIEW телефона и скрытом запуске обновителя не найдено. Это проверка исходников и тестовых сценариев; аппаратные измерения взяты из отчёта исполнителя. 30 минут без консоли закрывают минутные вспышки в наблюдавшемся интервале. Отдельные 23 секунды видимого Happ при штатном перезапуске Edge не являются доказательством полностью бесшовного обновления.

### Адресное ревью перед выпуском 03.12.2026

- #402: блокеров в проверенной дельте не найдено. На точных gateway/cloud-hook локально прошли 6 адресных воспроизведений очереди, дедупликации, порядка, истечения и отсутствия replay.
- #388: блокеров не найдено; 39/39 тестов worker прошли. Его исходник согласуется с текущим main без других изменений этого файла.
- #403: функциональные изменения проходят ревью; 16 HTTP/Executor тестов с подставным ТВ прошли. Но при заданной на стенде задержке единственного запуска 4,2 с HA вернул `unconfirmed` примерно через 4,005 с, Executor подтвердил `app-open` через 4,203 с, поздний результат уже не принимался. Это искусственная задержка, не измерение Samsung. Этот результат послужил основанием для доработки медленного запуска в #404.
- Эти проверки не заменяют установку и очную приёмку. На хостах оркестратор изменений не делал.

### Ожидает владельца

- [ ] После установки #408 на играющем видео проверить паузу/продолжение через карточку и произнести «Алиса, поставь телевизор на паузу», «Алиса, сними телевизор с паузы». Повторить уже достигнутое состояние и убедиться, что нет лишнего переключения. Проверить mute/unmute без прежней ложной ошибки.
- [ ] Произнести «Включи Ютуб на телевизоре» с погашенной подсветкой, при открытом приложении и после физического «Домой» на iPhone. Записать, что ответила колонка и что произошло с экраном.
- [ ] Произнести «Убери звук на ТВ» и «Верни звук на ТВ». В предыдущем раунде владелец видел обе смены. Точные фразы тогда передавались текстом. Голосовые проверки старого конфликта выключения ТВ и повтора подключённого VPN ранее приняты.
- [ ] **Отложено до завершения общего выпуска:** на пульте Яндекса сопоставить касания «++++», «−−−−», «+−+−» с аудитом и конечным уровнем. [Известный остаток #405](https://github.com/decorum-guy/artem-control-center/issues/405)
- [ ] На уже спящем ASUS произнести «Алиса, включи Асус» и дождаться health. После приёмки старый сценарий `ASUS ON` удаляет владелец.
- [ ] Проверить настоящую речь через «Диктовать» и «Остановить запись» в форме напоминания Samsung.
- [ ] После нового выпуска проверить составное сердце, окно над виджетом и два тихих действия в «Обзоре»; на другом треке проверить голосовой «лайк везде» и отдельный результат каждого сервиса. Ручной лайк существующей страницы «Музыка» владелец уже нашёл и подтвердил; новую обзорную функцию этим не считать принятой.

### Сохраняемые условия и отдельный backlog

Сохранить текущий календарь, разблокированный старт с ручным замком, iCloud, музыку, яркость Samsung, сон/гибернацию ASUS, «полную мощность ASUS» и отдельный пульт iPhone. Не возвращать старые конфликтующие фразы ради имитации успеха. Для Windows-вспышек отдельная переустановка worker на VPS не нужна.

- [ ] **Отдельное исследование:** [#384](https://github.com/decorum-guy/artem-control-center/issues/384) / [#385](https://github.com/decorum-guy/artem-control-center/pull/385), полный текст речи Мини 2 → Todoist Inbox, обратимый доступ и OTA. Работающий полный голосовой путь не подтверждён. Firmware/root не входят в этот выпуск.
- [ ] **Отдельное обсуждение:** лента спальни и прочие устройства из [#387](https://github.com/decorum-guy/artem-control-center/issues/387). Текущий перенос ограничен четырьмя согласованными карточками.
- [ ] Старые открытые PR/issues сверять с реально включённым кодом перед закрытием; не считать весь исторический список новой незавершённой разработкой.

Исполнитель обновляет этот список по факту: источник, установленный SHA/версия, проверка и оставшееся действие. Ожидание владельца для отдельного физического шага не останавливает независимые доступные работы.

## Долгосрочная архитектурная карта

## Phase 0 — Discovery and target validation

- inventory laptop hardware, battery, storage and Windows state;
- verify touchscreen/tablet behavior;
- verify BlueStacks loyalty application and AnyDesk recovery;
- identify current HA installation method and backup destination;
- inventory critical home devices and local/cloud protocols;
- inventory proxy-server files, services and scripts directly on the host;
- identify n8n deployment;
- identify authoritative calendar account on iPhone;
- validate TickTick scopes/operations;
- choose initial cloud backup destination;
- define external-drive requirements;
- establish Windows security baseline and Linux Live USB checklist.

Exit criteria:

- no unknown critical dependency for first vertical slice;
- documented project/service/device inventory;
- Windows-first path confirmed;
- backup destination and free-space policy defined;
- security checklist approved.

## Phase 1 — Beautiful static visual MVP

Build the dashboard with realistic schema-driven development fixtures that are impossible to enable accidentally in production mode.

Deliver:

- Overview;
- Home;
- Services;
- Calendar;
- Tasks;
- Backups;
- Apps;
- System/Settings;
- multi-location weather switcher;
- day and night themes;
- ambient/handheld modes;
- touch navigation;
- monitor-only, one-action and multi-action project cards;
- Generic Service Widget;
- mandatory specialized coffee-machine widget;
- backup lifecycle visual states;
- widget preview/gallery route.

Required MVP motion:

- touch feedback;
- card-to-detail shared transitions;
- service state morph;
- coffee warm-up/ready/long-running transitions;
- weather ambience;
- day/night transition without flash;
- command and backup lifecycle;
- reduced-motion/performance fallback.

Exit criteria:

- approved visual direction;
- smooth operation on target laptop;
- UI and widgets run locally on macOS;
- coffee widget fixtures cover all required states;
- projects without actions look intentional;
- no production UI depends on fake data;
- no fake progress.

## Phase 2 — Panel Agent, registries and security foundation

Deliver:

- FastAPI service;
- project/capability/action/backup schemas;
- Widget Registry and widget manifest schema;
- config migrations;
- secure secret references;
- local storage/cache/audit;
- registry revision and snapshot/event stream;
- WebSocket/SSE state stream;
- `/health/live`, `/health/ready`, protected details;
- separate kiosk profile/account;
- localhost-only API;
- firewall/update baseline;
- safe read-only mode;
- Windows supervision and Chromium recovery;
- macOS development/fixture/read-only modes.

Exit criteria:

- automatic start after login/reboot on Windows;
- frontend and agent recover independently;
- Mac one-command dev workflow exists;
- no secret in frontend/Git;
- no arbitrary shell endpoint;
- monitor-only mode works with all actions disabled;
- security acceptance from `docs/SECURITY_MODEL.md` passes.

## Phase 3 — Automatic project onboarding and UI materialization

Deliver:

- runtime `config/projects.yaml`;
- adapter registry;
- Settings onboarding wizard;
- YAML and UI use one validator;
- add/edit/disable/remove project;
- environments/services;
- independent capabilities;
- connection test and card preview;
- registry revision updates;
- automatic Services catalog reconciliation;
- specialized Widget Resolver;
- mandatory Generic Service Widget fallback;
- `New items` placement area;
- import/export config without secrets;
- end-to-end test: enable service → visible UI instance.

Acceptance examples:

- monitor-only external API automatically appears with zero buttons;
- AVALAR stage appears with monitor + smoke + deploy + backup;
- AVALAR main appears without automatic deploy;
- proxy server appears without Git repository;
- disabled project produces no polling;
- capability can be removed without deleting history;
- new service cannot exist only in backend config.

## Phase 4 — Read-only information and monitoring

Deliver:

- multi-location weather/geocoding/cache;
- Home Assistant state adapter;
- AliceTG Bot as child service of HA stack;
- mandatory live coffee widget data integration;
- AVALAR main/stage checks;
- AVALAR Exchange dependency graph;
- proxy checks through server-managed adapter;
- Uptime Kuma aggregation;
- calendar agenda;
- TickTick read adapter;
- system telemetry;
- backup destination monitoring.

Exit criteria:

- all values have freshness timestamps;
- stale/offline behavior tested;
- Overview remains useful from cache;
- weather cache never mixes locations;
- HA and AliceTG Bot failures are separate;
- coffee duplicate `turn_on` does not reset timers;
- no secret reaches frontend.

## Phase 5 — Backup engine

Deliver:

- backup profile registry;
- source adapters;
- laptop local destination;
- optional cloud sync with per-run choice;
- future external HDD/SSD destination support;
- checksums/manifests/archive verification;
- encryption before sensitive cloud sync;
- retention/quotas/free-space checks;
- backup history;
- restore-test tracking;
- partial-success state.

Initial profiles:

- Artem Control Center config/database/layouts;
- Home Assistant native backup downloaded only, never restored/run on panel laptop;
- AliceTG Bot runtime state/config;
- AVALAR Website stage/main;
- AVALAR Exchange MCP;
- proxy configs/firewall/allow-list;
- n8n after runtime identification.

Exit criteria:

- one-button backup downloads verified local artifact;
- optional cloud sync is explicit;
- sensitive cloud copy encrypted;
- disk cannot be silently filled;
- restore test is recorded for at least one critical profile on a separate approved host;
- backup success is not inferred from file existence alone.

## Phase 6 — Safe home control

Deliver:

- coffee controls through registered Home Assistant services targeting the
  discovered coffee entity; `AliceTG_Bot` is not in the command path;
- kettle and selected HA controls;
- command verification;
- safety/cooldown/idempotency;
- device local/cloud inventory;
- first verified local Edge action;
- explicit authority modes.

Constraints:

- Samsung laptop never hosts HA;
- Edge Controller is not HA;
- no duplicate automation execution;
- safety timers preserved or missing protections disclosed.

Exit criteria:

- every command has verified result;
- HA and bot capability boundaries are explicit;
- offline behavior is honest;
- coffee widget shows real authority/freshness.

## Phase 7 — Service actions and deployments

Deliver restricted actions for:

- AVALAR stage deploy through a hardened registered equivalent of the current
  `ssh avalar-reg "~/avalar.sh stage"` path;
- AVALAR stage browser/health verification;
- AVALAR Exchange MCP app/validator/maintenance;
- AliceTG Bot restart;
- proxy service reload/restart;
- n8n registered workflows;
- approved service checks.

Main deploy, restore, firewall and HA migration remain higher-risk separate capabilities.

Exit criteria:

- no arbitrary command or workflow id;
- each action validates and verifies;
- stage deploy records target/commit/output/health;
- rollback is separate and explicit;
- complete audit trail.

## Phase 8 — Transactional proxy allow-list

Deliver:

1. host inventory and version/checksum strategy;
2. restricted host agent;
3. current revision and sanitized list;
4. typed CIDR/project/reason input;
5. conflict validation;
6. exact diff;
7. hold + final confirmation;
8. backup current config;
9. atomic apply;
10. syntax validation/reload;
11. connectivity verification;
12. automatic rollback;
13. audit.

No repository is required, but server-side scripts/configs must become checksummed or otherwise versioned.

## Phase 9 — Calendar and task writes

Deliver only capabilities proven by selected providers:

- quick task create/complete;
- optional event creation;
- source-aware permissions;
- conflict/error handling;
- official app launch for unsupported operations.

No scraping of private local databases.

## Phase 10 — Laptop Linux migration

Before installation:

- full Windows backup;
- Live USB hardware test;
- Chromium kiosk;
- remote recovery;
- Waydroid loyalty app;
- encryption/firewall/update plan;
- local backup migration test.

After installation:

- systemd services and sandboxing;
- dedicated users;
- kiosk session;
- power/lid policy;
- auto recovery;
- performance/thermal/security test.

Exit criteria:

- all panel MVP functions match/exceed Windows;
- loyalty card works;
- suspend/wake/touch reliable;
- backup destinations work;
- remote recovery exists;
- HA is not installed on the laptop.

## Phase 11 — Dedicated Home Assistant server project

Deliver:

- requirements and budget for compact always-on hardware;
- storage/power/network requirements;
- verified native HA backup;
- restore test on separate test/dedicated hardware;
- migration/fencing/rollback runbook;
- monitoring of hardware, HA, storage and backups;
- controlled migration from remote HA when ready.

Fixed decision:

- laptop remains UI/Edge/backup node;
- laptop never becomes HA primary or standby;
- dedicated compact server is the only planned local HA host.

## Phase 12 — Customizable layouts

Post-MVP deliver:

- drag widgets;
- resize within manifest limits;
- move between sections/pages;
- pin/unpin;
- hide/show without disabling project;
- multiple named layouts;
- separate ambient/control/handheld layouts;
- undo/reset;
- keyboard-accessible reordering;
- collision-safe new item placement;
- layout backup/migration.

Exit criteria:

- new widgets never overwrite existing placement;
- hidden widget and disabled project remain distinct;
- layout changes survive restart and backup/restore;
- touch drag is reliable on Windows target.

## Phase 13 — No-code user widgets

Late-phase deliver:

- preset gallery;
- status/link/metric/text/clock/countdown/check/service-group presets;
- registered URL/data source selection;
- bounded refresh interval;
- safe field mapping;
- thresholds/formatting/icons;
- preview;
- placement in layout;
- declarative schema migrations.

Security:

- no arbitrary JavaScript/HTML/shell;
- no direct browser fetch;
- backend SSRF protection;
- registered sources/actions only;
- failure isolation.

## Phase 14 — Polish and expansion

- deeper service analytics;
- deployment/backup history;
- notification policy;
- cameras with privacy controls;
- expanded local edge;
- external-drive health;
- phone PWA;
- settings/onboarding polish;
- additional active repositories;
- periodic security review.
