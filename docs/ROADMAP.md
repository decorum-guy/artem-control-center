# Roadmap

## Выпуск и приёмка · 06.12.2026

- [x] Выпустить #421/#422/#424, пройти полный CI итогового `main` и подтвердить установку по расписанию с точным SHA, квитанцией, readiness и kiosk.
- [x] Влить OAuth #48. Сверить файлы действующего шлюза, поправить документацию старого ключа и облачного входа.
- [x] Исправить завершённые попытки в #423/#49 и проверить связанный OAuth/MCP, потерю ответа и защиту от повторной установки.
- [ ] Повторное ревью #423/#49 перед выдачей права `samsung:install`.
- [ ] Ревью #426 и повторная живая проверка терминальных квитанций #411. Физические переходы и число клавиш на #424 проверены.
- [x] Проверить выбор реальной записи, повторное открытие и сброс. Смена с двумя доступными записями проходит в CI.
- [ ] Подтвердить смену между двумя доступными записями на реальном треке. На проверенной песне каталог предложил одну.
- [ ] Аудиопредпрослушивание каждого кандидата без видео.
- [x] Оформить завершённое наблюдение Bluetooth #412.
- [ ] Очная приёмка голоса, iPhone, микрофона, оценок и отклика после простоя. Для #405 требуются журналы Яндекса/Yaha.

[Точные SHA, CI и результаты](acceptance/CLOUD_MCP_UPDATER_2026_12_06.md).

## Облачный MCP и автономный Samsung · 05.12.2026

- [x] Чистая установка воспроизведена и исправлена. Windows CI проверил отдельный runtime с ASGI-запросом. [#421](https://github.com/decorum-guy/artem-control-center/pull/421)
- [x] Gate проверил точный main и обязательные jobs за 10 запросов. Добавлена запись увиденной попытки и обработка занятого lease. [#422](https://github.com/decorum-guy/artem-control-center/pull/422)
- [ ] Дождаться установки следующего согласованного main по таймеру и проверить SHA и readiness.
- [x] Развернуть read-only OAuth на VPS и проверить discovery из веб-ChatGPT. [AliceTG_Bot #48](https://github.com/decorum-guy/AliceTG_Bot/pull/48)
- [x] Владелец подтвердил вход. В веб-ChatGPT в режиме Chat с Extra High получен ответ о состоянии розетки.
- [ ] Ревью права `samsung:install` и квитанций перед включением. [#423](https://github.com/decorum-guy/artem-control-center/pull/423) · [AliceTG_Bot #49](https://github.com/decorum-guy/AliceTG_Bot/pull/49)
- [x] Завершено исходное суточное наблюдение Bluetooth, CSV сохранён.
- [ ] Повторить #411 на принятом Executor, закончить музыкальный выбор и очный проход #414. Для #405 нужны внешние журналы.

[Протокол и доказательства](acceptance/CLOUD_MCP_UPDATER_2026_12_05.md).

## Актуальное ревью и следующий этап · 04.12.2026

[Проект задания локальному агенту: облачный MCP и автономный Samsung](prompts/LOCAL_CLOUD_MCP_AND_UPDATER_2026_12_04.md).

- [ ] Исправить блокер чистой сборки #420: FastAPI 0.165.1 / opentelemetry-api 1.46.0, согласовать зависимости CI и установки. На проверенной голове передачи 5e5ac19bd364 — 2 успеха/4 отказа; main 1b70c22d85e7 ранее прошёл 6/6.
- [ ] Разобрать ci_not_green/бюджет API/lease последнего обновления и подтвердить следующий согласованный выпуск штатной задачей без ручного запуска.
- [ ] Завершить подключение облачного ChatGPT без Mac. Пакет 0.1.2 по отчёту локальный; настоящий ответ модели ещё не принят.
- [ ] Подготовить отдельное право и MCP-инструмент обновления только Samsung через тот же CI-gated updater; это новая возможность, не существующий флаг.
- [ ] Закрыть readback #411, исследовать новый audio-only запрос #389, проверить сохранённую связь конкретной песни и завершить исходный сбор #412; очные остатки и внешний #405 сохранить по полному заданию.

Кофемашина физически в сервисе по словам владельца: разрешено чтение розетки и истории, без включения. ASUS исключён полностью. Следующие разделы сохраняют историю предыдущих этапов; их незавершённые формулировки читать с учётом этого ревью.

## Установлено · Smart Home MCP и Samsung · 04.12.2026

- [#419](https://github.com/decorum-guy/artem-control-center/pull/419) и отдельный TV Executor #417 установлены. Живую и очную приёмку ведём по [протоколу выпуска](acceptance/LOCAL_SMART_HOME_AND_SAMSUNG_2026_12_04.md).
- Отдельный Smart Home MCP развёрнут по [AliceTG_Bot #47](https://github.com/decorum-guy/AliceTG_Bot/pull/47). HTTPS и read-only данные HA подтверждены. Подключение ZIP в аккаунте ChatGPT выполняет владелец.
- Открытые пункты описаны в протоколе. #405 ждёт внешних данных, #412 — завершения исходного наблюдения в 22:50 МСК.

## Поручение к выпуску: локальное развёртывание MCP и приёмка · 04.12.2026

Основное поручение: [LOCAL_PLUGIN_DEPLOY_PANEL_ACCEPTANCE_2026_12_04.md](prompts/LOCAL_PLUGIN_DEPLOY_PANEL_ACCEPTANCE_2026_12_04.md).

- Довести два замечания #418/#419, проверить общий кандидат, выпустить панель и адресный TV Executor #417.
- Развернуть принятый по коду AliceTG_Bot #47 (`9aabadca932a`) отдельным сервисом; проверить реальные разрешённые states/history, HTTPS и подготовить приватный ZIP для GPT.
- Завершить музыку/preview и quiet UI на Samsung, #411 и доступную очную приёмку; сохранить известные ограничения #405/#412/#414.
- ASUS исключён целиком; кофемашина только чтением; iPhone route и ACC сохранить. Слияние/установка в пределах задания разрешены владельцем; неподтверждённые физические результаты не объявлять завершёнными.

## Действующее ограничение владельца: ASUS · 04.12.2026

**ASUS полностью исключён из работ и приёмки.** Не обращаться к нему для диагностики, не будить (в том числе уже спящий), не отправлять в сон или гибернацию, не выключать, не включать и не перезагружать. Блоки питания также не переключать: их проверка не требуется. Существующие настройки, маршруты, сценарии `ASUS ON` и «Полная мощность» сохранить без изменений.

Это уточнение отменяет прежние задания и пункты приёмки о пробуждении/health ASUS. Они исключены по решению владельца, не считаются проверенными и не являются остатком или блокером выпуска. Для возврата к работам по ASUS необходимо новое явное поручение владельца.


## #116 · отдельный аудит после музыкального PR · 04.12.2026

Открыт на ревью музыкальный [#418](https://github.com/decorum-guy/artem-control-center/pull/418), голова `57c4af1c9b91`. Последующий аудит охватил «Обзор», «Музыку», календарь, задачи, напоминания, «Систему», настройки и общие уведомления. Изменения UI выполнены в отдельной ветке `codex/quiet-panel-audit`. Локальные сценарии воспроизводят фоновые чтения, реальные смены значений и задержанные ошибки. [Таблица причин, проверок и откат](acceptance/QUIET_UI_AUDIT_2026_12_04.md). Обе части ждут ревью и проверки на Samsung после возвращения доступа.

## Кандидат #389 · 04.12.2026

Поверх принятого сердца #415 подготовлены постоянные ручные связи, управление выбором и видимый YouTube-плеер для сравнения вариантов. Обычная проверка оценки сохраняет текст и заливку. Реализация и регрессии проверяются локально и в CI; проверка звука, referrer, перемотки и конкретной записи владельца в Edge на Samsung ждёт доступа. Новая версия пока не установлена. Отдельный аудит #116 идёт по своей методике после музыкальной дельты. [Протокол, хранение и откат](acceptance/MUSIC_LINKS_PREVIEW_2026_12_04.md)

## Текущий приоритет · лайки без промежуточного шума, 04.12.2026

Владелец уточнил поведение после #415: заливка больше не мигает, но часы, подписи «ранее подтверждено/обновляем» и переполнение окна по-прежнему мешают. Сначала выполнить [новое задание по лайкам](prompts/LOCAL_MUSIC_LIKES_QUIET_UX_2026_12_04.md), затем отдельный общий аудит [#116](https://github.com/decorum-guy/artem-control-center/issues/116). Действующий запрет любых работ с ASUS сохраняется.

| Пункт | Следующее действие |
| --- | --- |
| #389, обычный UI | «Лайк поставлен» / «Лайка нет», последнее известное состояние во время фонового чтения, без часов и промежуточных сообщений; устранить переполнение в обеих ориентациях. |
| #389, предпрослушивание | Play/Pause и seek у каждого кандидата; раскрытая область/позиция сохраняются на паузе, один звук, без выбора/лайка побочным нажатием. Решить истечение старого выбора через 90 секунд. |
| #389, ручной выбор YouTube | Постоянная пара Yandex track ID → YouTube video ID без TTL/вытеснения, независимые оценки аккаунтов; изменение/сброс в существующем окне без побочных лайков. |
| #116 | Следующий этап после лайков по [методике аудита](plans/QUIET_UI_AUDIT_2026_12_04.md): инвентаризация триггеров, матрица состояний, управляемые задержки/сбои, адресные исправления и приёмка. |
| #417 | Код головы `3b6f2ad94f5e` принят: CI 6/6, независимые 34 HTTP-теста и совпавшая сумма Executor. Установка и сквозная проверка нового кода ещё впереди. |

ACC: владелец принял существующие неравные зазоры; вопрос закрыт, эмблема не меняется. Для YouTube preview использовать видимый встроенный плеер с учётом минимального размера и возможного запрета встраивания; реальные звук/referrer/Edge проверить при возвращении доступа.

Код #417 пока не установлен по последнему отчёту; 16/16 команд настоящей карточки относятся к #415. #411 не закрыта окончательно. #405 остаётся внешним блокером, #412 — существующим наблюдением до 04.12 22:50 МСК с известным разрывом, #414 — ожиданием оценки владельца. Mac временно недоступен для подключения к панели; подготовка кода и CI продолжается без требования немедленной аппаратной проверки.


## Результат прохода после #415 · 04.12.2026

Samsung обслуживает `7ae580ed46d7`. Исправление допуска pause/play подготовлено в [PR #417](https://github.com/decorum-guy/artem-control-center/pull/417). [Измерения, очная приёмка, установка и откат](REMAINING_CLOSEOUT_2026_12_04.md)

| Пункт | Текущий результат | Условие завершения |
| --- | --- | --- |
| #411 | Исправлена обработка неполного чтения до резервирования. Кандидат проверен на стенде. На установленном #415 обе серии API карточки прошли, включая повторы после простоя. | Адресное ревью и приёмка установленного кандидата. При следующем отказе сверить причину по ID. Дневной голос и звук проверяет владелец. |
| #405 | **Внешний блокер.** Семь из 16 запросов получили ошибку до входа в YSH. Девять доставленных дали девять подтверждений и правильный конечный уровень. | Нужны журналы доставки Яндекса и Yaha, UTC и хеши ID приложены. |
| #414 | Завершён ограниченный технический замер штатного kiosk и V3 в двух ориентациях. | Один обычный переход владельца после простоя. |
| #412 | Открыто наблюдение одного PID. В ночном интервале был сон Samsung. | После 4 декабря, 22:50 МСК, сверить полный CSV по PID и указать пропуски. |
| #389 и очный остаток | Сердце и кэш приняты ранее. Пульт iPhone и локальная диктовка технически доступны. | Голосовой «лайк везде» на новой песне, физическая кнопка «Домой», запись через микрофон Samsung. |

## Предыдущее поручение · завершение остатка после #415

После установленного #415 владелец поручил закрывать все перечисленные остатки. **#405 снова активна**, прежняя отсрочка отменена для этого пакета. Полное [задание локальному исполнителю](prompts/LOCAL_REMAINING_CLOSEOUT_2026_12_04.md) определяет приёмку, пределы диагностики и честные условия закрытия.

| Пункт | Текущий статус | Результат следующего подхода |
| --- | --- | --- |
| #411 | На установленном #415 повтор pause ещё один раз отклонён до отправки, причина не установлена. | Разобрать актуальный отказ, исправить подтверждённую причину, проверить обычные команды и повторы через настоящую карточку. |
| #405 | Возвращена в работу поручением владельца. Историческая потеря части ID — до входа YSH. | Сверить текущую доставку, исправить свой участок; при внешней границе оставить доказанный блокер, не фиктивное закрытие. |
| #414 | Оптимизация выпущена, долгий простой штатного kiosk измерен. | Ограниченная сопоставимая проверка и оценка владельца; адресная правка только при воспроизводимой лишней работе. |
| #412 | Уже запущено наблюдение до 04.12, 22:50 МСК. | Итог полного CSV по PID; до срока промежуточный результат без задержки остальных пунктов. |
| #389 | Разработка сердца/кэша и исправление мигания приняты и установлены. | Завершить оставшуюся очную проверку голосового «лайк везде», не повторять реализацию. |
| Очные пункты | Снятие mute/голос, iPhone, реальный микрофон. | Один общий короткий проход владельца после доступных агенту проверок. |

Исходная база — main `7ae580ed46d7`, CI 6/6; установленная версия и фактические измерения ниже — из отчёта исполнителя. Это активный план; прежние формулировки «#405 отложена» и будущая доработка мигания ниже сохраняются только как история. Новые изменения кода проходят ревью оркестратора перед адресным выпуском.

## Выпуск #415 · 04.12.2026

Штатный updater установил на Samsung `7ae580ed46d7`, CI итогового main 6/6, readiness 200. Обновлён TV Executor `bbee000f3deb…`. [Выпуск](https://github.com/decorum-guy/artem-control-center/pull/415) · [CI](https://github.com/decorum-guy/artem-control-center/actions/runs/47224020675) · [Измерения и откат](HANDOFF_TO_CHATGPT.md#установка-415-на-samsung--04122026)

| Задача | Результат выпуска | Осталось |
| --- | --- | --- |
| #389, обновление оценки | В «Музыке» и «Обзоре» одна и та же заливка сохранилась через две границы TTL. Три подтверждённых времени чтения. | Снятие оценки подтверждено автоматическим тестом. |
| #411 | На облачной карточке play/pause и mute подтверждены Android. Для достигнутых целей проверены квитанции без новой клавиши. | Отдельный повтор pause получил отказ до допуска. Проверка снятия mute отложена до дневного времени. |
| #414 | Штатный kiosk проверен после 28 минут простоя. Раздельные замеры для V3 проведены в двух размерах окна на Samsung. | Повторить при проявлении длительной задержки владельца. |
| #412 | Штатный сбор Bluetooth продолжается в том же PID. | Подвести суточный итог после 22:50 МСК 04.12. |
| #405 | Отложена. | Вернуться по отдельному заданию. |

## После #410 · кандидат на ревью 04.12.2026

| Задача | Подготовлено | Следующая проверка |
| --- | --- | --- |
| #411 | Единое чтение платы и активной сессии, подтверждение достигнутой цели, восстановление после краткого сбоя чтения. Пять подтверждений отдельным процессом на данном ТВ. У реальной карточки #410 также обнаружен ответ accepted через 1757 мс. Для отправки отчётов кандидат повторно использует приватное соединение HA. | После установки сопоставить карточку, единственную отправку и конечный readback по ID. Для двух старых принятых запросов исход отправки ADB неизвестен. |
| #414 | Устранена повторная сборка исходной раскладки и пересчёт неизменной сетки. Первый и повторный переходы измеряются на Samsung после одинакового простоя. | Сверить воспроизводимость в штатном kiosk после установки. |
| #389 | Сердце, окно и /music сохраняют подтверждённую оценку при обновлении той же песни и аккаунта. Проверены сбросы и отметки давности. | Проверить на установленной панели через границу TTL активного трека. |
| #412 | Прочитано 19 строк одного PID, private 4384–5140 КиБ. Сбор продолжается. | После 22:50 МСК 04.12 проверить полный интервал внутри каждого PID. |

Порядок установки, адресный откат и измерения приведены в передаче. #405 остаётся отложенной. [Кандидат и CI](https://github.com/decorum-guy/artem-control-center/pull/415) · [Передача](HANDOFF_TO_CHATGPT.md#кандидат-после-410--04122026)

## Выпуск #410 · 03.12.2026

По отчёту локального исполнителя Samsung штатно установил коммит `main` `22280cfcf1260e06e11457941333f4e009da095d`, readiness 200. Оркестратор непосредственно сверил main, CI 6/6 и совпадение дерева с кандидатом `18e0f1b`. Включены #406, #407 и #408. Быстрые серии громкости через Яндекс остаются в открытой отложенной #405. [Выпуск](https://github.com/decorum-guy/artem-control-center/pull/410) · [Протокол приёмки](HANDOFF_TO_CHATGPT.md#выпуск-410--03122026)

- [x] Составное сердце Mini 2 и окно у виджета. Обзор и «Музыка» используют общий результат, выбор версии и независимые ручные действия.
- [x] Фоновая подготовка новой песни, ограниченный кэш между запусками, повторное использование сопоставления и отдельное чтение результата записи.
- [x] Независимая высота карточек ASUS и Home Assistant в «Системе». Первичная проверка Stage и Bluetooth имеет своё состояние. История сохраняет подтверждённые отказы и восстановления.
- [x] Адресное восстановление службы Bluetooth на Samsung. Сравнение памяти, CPU и первого перехода после простоя записано в передаче.
- [x] Установлены Executor `710bce4cf98a…`, HA-компонент 0.2.1 и экспорт паузы. В настоящей карточке подтверждены mute/unmute и заключительная серия воспроизведение, повтор, пауза, повтор. Ранние неопределённые результаты вынесены в [#411](https://github.com/decorum-guy/artem-control-center/issues/411).
- [x] На установленной панели проверены оба ручных лайка, их результаты в «Музыке» и восстановление исходной оценки YouTube. На Samsung сняты середина и низ «Системы».
- [x] Оркестратор сверил дерево/CI кандидата и main и принял проверенную музыкальную/BLE-дельту. Независимые локальные модели: 9 тестов лайков и 8 BLE; собственная повторная приёмка хостов не выполнялась.
- [ ] После **04.12.2026, 22:50 МСК** сверить итог суточного CSV Bluetooth в пределах одного PID; при новом торможении сохранить текущие данные до сброса. Память освободил перезапуск bthserv ещё на #404, а новый режим убрал частые фоновые GATT. Первопричина и окончательное устранение утечки пока не доказаны. [#412](https://github.com/decorum-guy/artem-control-center/issues/412)
- [ ] Разобрать оставшиеся отдельные pause/play без подтверждения: допуск → одна отправка ADB → readback той же сессии с одним ID. Успешная финальная серия не закрывает ранние отказы. [#411](https://github.com/decorum-guy/artem-control-center/issues/411)
- [ ] Уменьшить/объяснить задержку первого перехода после простоя при достаточной RAM; сопоставимые замеры до/после, отдельно время появления содержимого и анимации. Режим штатного интерфейса сохранён. [Новая #414](https://github.com/decorum-guy/artem-control-center/issues/414)
- [ ] Сохранить последнюю известную оценку лайка при обновлении той же песни с явной отметкой давности: сейчас через 45 с сердце временно переходит в checking. Поиск записи при этом уже не повторяется. [Остаток #389](https://github.com/decorum-guy/artem-control-center/issues/389)

## Предыдущий выпуск #404 · состояние при установке 03.12.2026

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
- [x] Принятый #408 штатно установлен в составе #410. Версии компонентов и результаты аппаратной приёмки приведены в разделе текущего выпуска.

Адресное ревью установленного #404: новых блокеров в квитанции медленного YouTube, позднем результате, отдельном VIEW телефона и скрытом запуске обновителя не найдено. Это проверка исходников и тестовых сценариев; аппаратные измерения взяты из отчёта исполнителя. 30 минут без консоли закрывают минутные вспышки в наблюдавшемся интервале. Отдельные 23 секунды видимого Happ при штатном перезапуске Edge не являются доказательством полностью бесшовного обновления.

### Адресное ревью перед выпуском 03.12.2026

- #402: блокеров в проверенной дельте не найдено. На точных gateway/cloud-hook локально прошли 6 адресных воспроизведений очереди, дедупликации, порядка, истечения и отсутствия replay.
- #388: блокеров не найдено; 39/39 тестов worker прошли. Его исходник согласуется с текущим main без других изменений этого файла.
- #403: функциональные изменения проходят ревью; 16 HTTP/Executor тестов с подставным ТВ прошли. Но при заданной на стенде задержке единственного запуска 4,2 с HA вернул `unconfirmed` примерно через 4,005 с, Executor подтвердил `app-open` через 4,203 с, поздний результат уже не принимался. Это искусственная задержка, не измерение Samsung. Этот результат послужил основанием для доработки медленного запуска в #404.
- Эти проверки не заменяют установку и очную приёмку. На хостах оркестратор изменений не делал.

### Ожидает владельца

- [ ] На играющем видео произнести «Алиса, поставь телевизор на паузу», затем «Алиса, сними телевизор с паузы» и сверить картинку и ответ колонки. Приёмка карточки и повтора на Android выполнена на #410.
- [ ] Произнести «Включи Ютуб на телевизоре» с погашенной подсветкой, при открытом приложении и после физического «Домой» на iPhone. Записать, что ответила колонка и что произошло с экраном.
- [ ] Произнести «Убери звук на ТВ» и «Верни звук на ТВ». В предыдущем раунде владелец видел обе смены. Точные фразы тогда передавались текстом. Голосовые проверки старого конфликта выключения ТВ и повтора подключённого VPN ранее приняты.
- [ ] **Отложено до завершения общего выпуска:** на пульте Яндекса сопоставить касания «++++», «−−−−», «+−+−» с аудитом и конечным уровнем. [Известный остаток #405](https://github.com/decorum-guy/artem-control-center/issues/405)
- [ ] На уже спящем ASUS произнести «Алиса, включи Асус» и дождаться health. После приёмки старый сценарий `ASUS ON` удаляет владелец.
- [ ] Проверить настоящую речь через «Диктовать» и «Остановить запись» в форме напоминания Samsung.
- [ ] На новой песне произнести «Алиса, лайк везде» и проверить слышимый итог по обоим сервисам. Составное сердце, окно и раздельные экранные действия приняты технически на установленном #410.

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
