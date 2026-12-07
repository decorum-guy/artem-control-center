# Передача control-panel

## Завершение текущего этапа · 07.12.2026

Владелец завершает текущий этап и останавливает новую разработку. [Протокол приёмки от 7 декабря](acceptance/CLOUD_MCP_UPDATER_2026_12_07.md) содержит версии, CI, квитанции и адресный откат. Предыдущий протокол сохранён в [#425](https://github.com/decorum-guy/artem-control-center/pull/425).

### Выпущено

- Worker и API квитанций #423 работают на Samsung. Последняя кодовая база `5b511afd0d88171a7ebb9585905b93244ae71834` прошла CI 6/6 и установлена по расписанию с квитанцией `success / updated`. Версию с этой передачей устанавливает штатный обновитель после зелёных проверок точного main. [#427](https://github.com/decorum-guy/artem-control-center/pull/427)
- Шлюз MCP #49 развёрнут. Чтение состояния Samsung подтверждено из веб-ChatGPT, доступ к инструментам установки без отдельного права отклоняется.
- TV Executor #426 установлен отдельно. Четыре квитанции карточки Яндекса подтверждены состояниями Android, отправки клавиш `1/0/1/0`, исходное состояние восстановлено. [#411 закрыта](https://github.com/decorum-guy/artem-control-center/issues/411)

### Отложено

- Todoist через Алису [#384](https://github.com/decorum-guy/artem-control-center/issues/384) и [#385](https://github.com/decorum-guy/artem-control-center/issues/385), аудиопредпрослушивание каждого кандидата [#389](https://github.com/decorum-guy/artem-control-center/issues/389), внешние журналы Яндекса/Yaha для [#405](https://github.com/decorum-guy/artem-control-center/issues/405).
- Подключение права установки `samsung:install` и сквозной запрос из ChatGPT. В личном Pro OAuth-подключение не подтвердилось. Серверный маршрут защищён, существующее подключение чтения работает.
- До отдельного поручения остаются непроверенными голосовые пауза и воспроизведение, «Домой» в виджете iPhone, микрофон Samsung, обе оценки, «Лайк везде» и отклик после обычного простоя.

ASUS полностью исключён. Для кофемашины допустимо чтение. Отдельный маршрут iPhone и ACC сохраняются.

## Предыдущее поручение: MCP и приёмка панели · 04.12.2026

Владелец согласовал новый локальный подход: **развернуть Smart Home MCP и завершить доступную приёмку актуальной панели**. [Полное активационное задание](prompts/LOCAL_PLUGIN_DEPLOY_PANEL_ACCEPTANCE_2026_12_04.md) — основной документ для нового чата исполнителя на Mac.

Перед выпуском исправить замечания ревью #418 (текст результата лайка) и #419 (известная проблема напоминаний скрывается после первого HTTP-сбоя), проверить общее дерево и установить отдельный Executor #417. AliceTG_Bot #47 принят по коду на `9aabadca932abf21564b7a90dea318aa2c8e6620`, CI 3/3; разрешены установка отдельного MCP и живая проверка. Реальные конфигурации хостов и подключение GPT пока не подтверждены.

ASUS полностью исключён; кофемашина только чтением; iPhone route сохранить; ACC не менять. #405 остаётся внешним блокером, #412 — итог существующего наблюдения после 04.12 22:50 МСК. Предыдущие паузы развёртывания из-за отсутствия Mac ниже — исторические условия, а не текущий запрет.

## Действующее ограничение владельца: ASUS · 04.12.2026

**ASUS полностью исключён из работ и приёмки.** Не обращаться к нему для диагностики, не будить (в том числе уже спящий), не отправлять в сон или гибернацию, не выключать, не включать и не перезагружать. Блоки питания также не переключать: их проверка не требуется. Существующие настройки, маршруты, сценарии `ASUS ON` и «Полная мощность» сохранить без изменений.

Это уточнение отменяет прежние задания и пункты приёмки о пробуждении/health ASUS. Они исключены по решению владельца, не считаются проверенными и не являются остатком или блокером выпуска. Для возврата к работам по ASUS необходимо новое явное поручение владельца.


## #116 · отдельный аудит после музыкального PR · 04.12.2026

Открыт на ревью музыкальный [#418](https://github.com/decorum-guy/artem-control-center/pull/418), голова `57c4af1c9b91`. Последующий аудит охватил «Обзор», «Музыку», календарь, задачи, напоминания, «Систему», настройки и общие уведомления. Изменения UI выполнены в отдельной ветке `codex/quiet-panel-audit`. Локальные сценарии воспроизводят фоновые чтения, реальные смены значений и задержанные ошибки. [Таблица причин, проверок и откат](acceptance/QUIET_UI_AUDIT_2026_12_04.md). Обе части ждут ревью и проверки на Samsung после возвращения доступа.

## Кандидат #389 · 04.12.2026

Поверх принятого сердца #415 подготовлены постоянные ручные связи, управление выбором и видимый YouTube-плеер для сравнения вариантов. Обычная проверка оценки сохраняет текст и заливку. Реализация и регрессии проверяются локально и в CI; проверка звука, referrer, перемотки и конкретной записи владельца в Edge на Samsung ждёт доступа. Новая версия пока не установлена. Отдельный аудит #116 идёт по своей методике после музыкальной дельты. [Протокол, хранение и откат](acceptance/MUSIC_LINKS_PREVIEW_2026_12_04.md)

## Новое поручение владельца и ревью #417 · 04.12.2026

**Следующий приоритет — спокойный UI лайков, постоянный ручной выбор YouTube и предпрослушивание кандидатов.** [Задание исполнителю](prompts/LOCAL_MUSIC_LIKES_QUIET_UX_2026_12_04.md) уточняет #389; последующий аудит всей панели записан в #116. В AGENTS/RULES разделены внутренние timestamps/stale/ошибки и обычное представление: фоновая проверка не должна мигать часами или текстом. Существующая заливка/кэш #415 остаются принятой основой. ASUS полностью исключён, включая диагностику и БП.

**Дополнение владельца о выборе записи.** Каждый YouTube-кандидат получает отдельный Play/Pause и seek. После первого раскрытия пауза/конец/буферизация не убирают таймлайн и хронометраж, позиция сохраняется; звучит только один preview. Прослушивание не нажимает «Выбрать», не пишет лайки/связи и не управляет Станцией/ТВ. Текущий выбор в music_save.py истекает через 90 секунд — новый контракт должен поддержать длительное сравнение с захваченным исходным Yandex ID и свежими проверками при подтверждении.

Предпрослушивание предусмотрено через видимый YouTube IFrame Player API, минимум 200×200. Общий no-referrer в index.html требует адресной проверки iframe/origin без снятия защиты всей панели. Запрет встраивания/автозапуска отдельных записей не выдаётся за работающий preview. На Samsung это пока не проверялось.

Для следующего этапа #116 создана [отдельная методика аудита](plans/QUIET_UI_AUDIT_2026_12_04.md): инвентаризация, матрица фоновых/явных состояний, воспроизведение коротких и устойчивых сбоев, визуальная стабильность и доступность, критерии завершения. Правило уже записано; аудит всей панели ещё впереди после лайков.

По сообщению владельца, у «Мои клиенты» / «Бушидо Jo» потребовалось подтвердить единственный YouTube-вариант. Метаданные и ID песни на хосте не проверялись. Чтение кода main показало: ручной выбор живёт в disposable SQLite-кэше 7 суток, зависит от метаданных/аккаунта и не имеет отдельного редактирования. Новое задание требует долговечной связи по ID и управления ею в существующем окне. Оценки лайков остаются независимыми от связи.

Код #417 на `3b6f2ad94f5e050ce09774b3ce8c1ba3ff87e3a1` принят [ревью оркестратора](https://github.com/decorum-guy/artem-control-center/pull/417#pullrequestreview-6186105663): GitHub CI 6/6; независимые 34/34 HTTP-теста в облачной среде Python 3.12.16; Executor из pinned base и exact patch имеет ожидаемый SHA-256 `9b05219717764ccb1e33f19b24d09c20014a6c61638ef334e8959d8fffe13edc`. Retry ограничен чтениями в общем бюджете, без повторной мутации.

По отчёту #417 Samsung всё ещё на `7ae580ed46d7`, readiness 200. 16/16 реальных команд карточки выполнены на #415, кандидат на Android проверял только чтения. После адресной установки нужна сквозная проверка новой правки; #411 пока не объявляется окончательно устранённой. Протокол и актуальные замеры находятся в #417, `docs/REMAINING_CLOSEOUT_2026_12_04.md`. Оркестратор хосты не подключал.

Владелец предупредил о временной недоступности локального Mac: готовить код/фикстуры/CI, аппаратную приёмку продолжить, когда доступ вернётся. #405 — внешний блокер; #412 — существующий сбор с разрывом сна, итог после 04.12 22:50 МСК; #414 — оценка владельца. Не превращать отсутствие доступа в ложный PASS или в повторное задание на ASUS.

ACC: в `ui/States.tsx::Emblem` разрывы 7 и 17 прямо заданы SVG-паттерном `96 7 31 17`. Это геометрия рисунка, не случайное растяжение. Обоснования пропорций в проверенной документации нет; после объяснения владелец принял существующие зазоры. Вопрос закрыт, логотип не менять.


## Приёмка оставшихся функций #415 · 04.12.2026

На штатном Samsung проверены `7ae580ed46d7f95076a97e9dd584a1644a6c1bf7`, readiness 200, Executor `bbee000f3deb…`. В [PR #417](https://github.com/decorum-guy/artem-control-center/pull/417) подготовлен Executor `9b0521971776…`. Новый файл проходит 34/34 HTTP-теста на Mac и Windows. На реальном Android выполнено шесть чтений из отдельной копии. Рабочий файл продолжает соответствовать #415.

- **#411.** Обычная серия и серия после 28 минут дали 16 успешных ответов карточки. Все восемь изменений отправлены по одному разу, восемь повторов подтверждены без клавиши. Для старого отказа точное исключение неизвестно. На стенде доказан и исправлен дефект неполной выборки. Телевизор оставлен на паузе, экран погашен, mute включён и сохранён исходный уровень 30.
- **#405.** Семь быстрых команд получили `UNKNOWN_ERROR` до WebSocket YSH. По девяти доставленным совпали квитанции и фактическая громкость Android. Собран пакет для официальных журналов Яндекса/Yaha. Временная диагностика HA снята и исходная контрольная сумма файла подтверждена.
- **#414.** Два отдельных 28-минутных интервала на штатном kiosk и по одному для обеих ориентаций V3. Сравнение первого перехода с повторным и условия измерения приведены в протоколе. Осталась оценка владельца.
- **#412.** Сбор продолжается до 4 декабря, 22:50 МСК. Перерыв в измерениях совпал со сном Samsung. Суточный вывод остаётся открытым.
- **Очная часть.** Дневной голос и звук ТВ, «Домой» в существующем iPhone-виджете, диктовка в микрофон Samsung, переход после простоя и «лайк везде» на новой песне собраны в одном списке. Действующие пользовательские оценки сохранены.

[Протокол с ID, измерениями, резервной копией и адресным откатом](REMAINING_CLOSEOUT_2026_12_04.md) · [План](ROADMAP.md)

## Предыдущее поручение · завершить оставшиеся пункты после #415

Владелец 04.12.2026 поручил **закрывать все перечисленные остатки**. Локальному исполнителю: прочитать [полное задание](prompts/LOCAL_REMAINING_CLOSEOUT_2026_12_04.md) и [актуальную дорожную карту](ROADMAP.md). **#405 возвращена в работу**; старая отсрочка в исторических разделах больше не действует для этого пакета.

Приоритеты: актуальный отказ повтора pause #411 → быстрые команды громкости #405; параллельно доступная работа по отклику #414, существующему наблюдению #412 и единая очная приёмка. Сердце и общий кэш #389 уже приняты и установлены, остаётся только незавершённая приёмка голосового пути. Пользовательский виджет iPhone сохраняется.

Исходная проверенная база — `7ae580ed46d7f95076a97e9dd584a1644a6c1bf7` (#415), CI 6/6. Последний отчёт установки ниже: runtime Samsung совпал, readiness 200, Executor `bbee000f3deb…`, ТВ оставлен на паузе в mute. Перед действиями сверить живое состояние; оркестратор в этом раунде хосты не проверял и production не менял.

Закрывать пункты по фактическому результату: исправлено/проверено, ожидается владелец, наблюдение до срока либо внешний блокер. Не выдавать облачную потерю до YSH или ещё не оконченный суточный сбор за исправление. Исправления подготовить к ревью с CI и адресным откатом; готовую часть не задерживать ожиданием 22:50 МСК.

## Установка #415 на Samsung · 04.12.2026

Принятую голову `b7679cc64d8c20735fa702ee208837fa08a08c62` объединили в `main` коммитом `7ae580ed46d7f95076a97e9dd584a1644a6c1bf7`. Перед установкой Samsung обслуживал `22280cfcf1260e06e11457941333f4e009da095d`. Деревья принятой головы и итогового коммита совпадают. [Ревью](https://github.com/decorum-guy/artem-control-center/pull/415#pullrequestreview-6180038972) · [Выпуск](https://github.com/decorum-guy/artem-control-center/pull/415)

На исходный файл из `home-tv-control@a54629f9b0be` наложили патч из принятого дерева. На Mac и на Samsung прошли по 31 тесту отдельной копии с подставным телевизором. До merge штатную задачу `Home TV Executor` переключили на SHA-256 `bbee000f3deb825d90b7e2d9d0563c4f0916fceb5866aecd12c3f5bb2035a5bf`. После старта подтверждены online, поддержка playback и квитанций, один слушатель.

Штатный updater Samsung установил `7ae580ed46d7` после успешных шести проверок. Рабочий агент отдал этот SHA в `dashboard-build.json` и HTTP 200 в readiness. Задача обновления включена с `pythonw.exe`, в её базе подтверждён установленный SHA. [CI Linux / Windows](https://github.com/decorum-guy/artem-control-center/actions/runs/47224020675) · [Production / browser](https://github.com/decorum-guy/artem-control-center/actions/runs/47224020588) · [Kiosk](https://github.com/decorum-guy/artem-control-center/actions/runs/47224020390) · [Edge](https://github.com/decorum-guy/artem-control-center/actions/runs/47224020717)

**Настоящая карточка Яндекса.** Каждый запрос прошёл через облачную карточку «Телевизор». В таблице интервалы от входящего события HA до результата в тех же часах. Исполнитель и независимое чтение Android подтвердили одну и ту же сессию YouTube. Сначала установлен mute. При воспроизведении Android возвращал `muted=true` и эффективную громкость 0.

| Действие | Request ID (префикс) | Принятие, мс | Итог HA, мс | Квитанция и Android |
| --- | --- | ---: | ---: | --- |
| Mute | `8519b3189` | 835 | 3043 | confirmed, muted=true |
| Повтор mute | `cc4b8aa8d` | — | 994 | Executor подтвердил достигнутую цель при допуске |
| Play | `4078a57a5` | 223 | 760 | Один dispatch play, чтение сменилось с previous на target |
| Повтор play | `997f5d11e` | — | 290 | Уже играет, в журнале нет dispatch для этого ID |
| Pause | `39698bffb` | 179 | 1014 | Один dispatch pause, readback target |
| Повтор pause | `64c25e04c` | — | 1328 | Карточка вернула INTERNAL_ERROR. Отказ при допуске, reserved=false, отправки клавиши не было. Android на паузе |
| Отдельная проверка pause на неподвижной сессии | `e72568841` | — | 213 | Проверены две исходные выборки Android, Executor записал already-at-target без dispatch |

Почему чтение при допуске запроса `64c25e04c` не дало результата, из журнала установить не удалось. [#411 открыта](https://github.com/decorum-guy/artem-control-center/issues/411). Исходное состояние ТВ было «пауза, звук включён, уровень 30». Перед завершением подтвердили паузу с выключенным звуком. Снятие mute и слышимый результат оставлены на дневное время по просьбе владельца.

Отдельный маршрут iPhone сохранил доступ. Страница пульта вернула 200, статус без сессии 401, отдельная тестовая сессия получила 200 и online, после выхода снова 401. В контейнере штатного relay тот же туннель отдал 200 для страницы и 401 для статуса без сессии. Публичный HTTPS потребовал клиентский сертификат. Задача туннеля Running, процесс SSH один. Телефон владельца в этой проверке не использовался.

**Лайк Яндекс Музыки.** До обновления на Samsung воспроизвели мигание на одной и той же записи. После истечения 45-секундного TTL #410 отдавал `checking` без прежней оценки. В «Музыке» и «Обзоре» SVG переходил из сплошной заливки в `none` примерно на 2,2 и 1,0 с в двух последовательных циклах. Последующие ответы подтвердили действующий лайк.

После установки #415 открыли обе штатные страницы в Edge на Samsung и 113 с наблюдали один трек и одну версию аккаунтов, без записи в музыкальные библиотеки. Получены три разных `checkedAt` и два промежутка `checking` с `lastKnown=liked`. После первоначальной загрузки обеих страниц цвет, заливка и непрозрачность обеих кнопок остались постоянными. Исходная проверка цвета считала сменой также применение темы при первом открытии. При сверке полного журнала от первого совместного чтения до конца интервала обе страницы показали ноль смен заливки. В размерах 1280×720 и 720×1280 окно лайков открылось в границах экрана и закрылось; цель касания 48×48.

Отдельно на этой ревизии локально прошли 18 тестов `test_current_music_likes.py` и 8 сценариев `music-likes.spec.ts`. Снятие лайка во внешнем сервисе проверено на подставном провайдере: прежняя оценка видна до ответа, затем приходит `not_liked`. На личной записи оценку не меняли.

**Отклик Samsung.** В штатном kiosk 1920×1080 после 28 мин 22 с без ввода измерили переход «Обзор» → «Система». При первом и повторном переходе 80% изменившихся контрольных пикселей достигли конечного вида за 206 и 154 мс. В обратном направлении — 282 и 269 мс. Исходная страница восстановлена, временная задача удалена.

Два отдельных сеанса Edge на Samsung загрузили штатную сборку V3. Координаты перехода «Система» → «Обзор» определили перед четырьмя минутами простоя. В таблице интервалы в миллисекундах от ввода до обработчика / появления сетки / второго кадра rAF / окончания анимации. Второй rAF оценивает возможность отрисовки. Экран физически не поворачивали.

| Viewport | Первый переход | Повтор |
| --- | --- | --- |
| 1280×720 | 3 / 120 / 137 / 455 | 2 / 23 / 32 / 300 |
| 720×1280 | 3 / 178 / 202 / 512 | 2 / 55 / 73 / 356 |

Эти пары характеризуют ночной замер. Причина всех задержек после более долгого простоя остаётся открытой в [#414](https://github.com/decorum-guy/artem-control-center/issues/414).

**Bluetooth.** На момент запроса накоплено 49 проб одного PID 7640, диапазон private 4384–5140 КиБ. Один сборщик продолжает работать. Полный период заканчивается **04.12 в 22:50 МСК**. Вопрос о причине утечки остаётся в [#412](https://github.com/decorum-guy/artem-control-center/issues/412). Серии громкости [#405](https://github.com/decorum-guy/artem-control-center/issues/405) отложены.

**Адресный откат.** На Samsung в `%LOCALAPPDATA%\ArtemControlCenter\release-backups\post410-415-20261204` до переключения сохранены прежний `tv_executor.py` (SHA-256 `710bce4cf98a42bf747ece1b33403e825fffe8439a228efd0cc6c7aabe7c5f96`), конфигурация и XML задачи. Для отката Executor выполнить лежащий там `rollback.ps1` под владельцем задачи. Он сверяет обе суммы, переключает только `Home TV Executor` и проверяет readback. Для отката панели создать отдельный PR с обратной дельтой выпуска относительно первого родителя `7ae580ed46d7`, сохранить последующие независимые изменения, дождаться зелёного CI и штатной установки, проверить обслуживаемую ревизию и readiness. После любого отката повторить проверку отдельной сессии пульта. В этой установке конфигурация HA и образ бота не менялись.

## Кандидат после #410 · 04.12.2026

На Samsung сверены обслуживаемый SHA `22280cfcf126`, readiness 200 и последняя подтверждённая установка updater. Ветка ревью включает актуальную передачу #413 (`fb37eea5ad13`, CI 6/6). Код панели и Executor находится в отдельном PR. [Кандидат #415](https://github.com/decorum-guy/artem-control-center/pull/415) · [CI головы](https://github.com/decorum-guy/artem-control-center/pull/415/checks)

**ТВ.** У двух прежних запросов паузы `6b9b4aa74` и `a872d970b` журнал HA содержит принятие и поздний неопределённый исход. Сохранённая квитанция `623981535` другого запроса содержит `reserved=false`: отказ произошёл до передачи исполнителю. Журнал Android за исходные две неудачи уже вытеснен. На установленном коде при независимом запуске класса Executor на этом же ТВ воспроизведён отказ уже достигнутой паузы: чтение той же сессии показало paused, проверка заняла 1014 мс при лимите 1000 мс, клавиш было ноль. В отдельном успешном принятом запросе отправка клавиши заняла 1178 мс при прежнем таймауте 1200 мс. Данных, связывающих два исторических отказа с параллельной диагностикой, нет.

Кандидат за один вызов ADB сверяет исходную тройку свойств платы и читает активную сессию. Свежий достигнутый результат возвращается сразу. Истёкший допуск к изменению сохраняет отказ. После принятия отправляется одна целевая клавиша, затем исполнитель читает до 10 с с проверкой той же сессии. Транспортный сбой отдельного чтения больше не завершает ожидание преждевременно. Смена владельца, потеря сессии или отсутствие подтверждения оставляют неопределённый результат. Приватный журнал связывает длительность допуска, исход и длительность отправки, наблюдения и request ID. [#411](https://github.com/decorum-guy/artem-control-center/issues/411)

На реальном Android разовый процесс кандидата `bbee000f3deb…` выполнил play, pause, повтор pause, play, pause. Число отправок 1/1/0/1/1. Пример `2c754310b`: допуск 543 мс, одна отправка pause 503 мс, чтение той же сессии подтвердило paused. Повтор `817e62635` подтвердился за 1193 мс без клавиши. Все пять квитанций подтвердились, финальное независимое чтение показало исходную паузу. Это проверка отдельного процесса на устройстве. Штатный Executor продолжал обслуживать #410. 31 проверка реального HTTP handler с моделью ТВ прошла на Windows. 32 проверки HA/YSH 1.1.3, включая штатные cloud-тесты, прошли на стенде.

**Ещё один исход реальной карточки #410.** В 00:20 МСК у запроса `a0bf674ac` HA создал событие в 21:20:36.413 UTC и записал `accepted` в 21:20:38.170 UTC. Между ними 1757 мс при отсечке ожидания 1650 мс. Внешний запрос вернул INTERNAL_ERROR через 2,08 с. На Samsung для той же операции наблюдались проверка платы, чтение сессии, один ADB dispatch play (143 мс) и последующие чтения. HA получил `confirmed` в 21:20:40.207, независимое чтение Android подтвердило playing прежней сессии. После проверки исходная пауза восстановлена. Это отдельный сбой доставки своевременного ответа, отличающийся от двух старых терминальных unconfirmed.

В установленном агенте каждая публикация в закрытый HA API синхронно создавала новый клиент HTTPX. Замер GET к тому же приватному HA на Samsung: создание 219–313 мс, чтение с уже открытым клиентом 14–27 мс. В кандидате периодические отчёты состояния и квитанции используют общий ограниченный пул, который освобождается при завершении адаптера. Ошибка POST не вызывает повтор. Измеренный выигрыш относится к инициализации клиента. Сквозное время настоящей карточки на кандидате нужно измерить после установки. Для регрессии проверены повторное использование соединения, обработка потерянного ответа, отдельный следующий отчёт, закрытие и список допустимых типов.

**Samsung после простоя.** «Обзор» раньше строил исходный набор виджетов на каждом рендере и ещё раз при нормализации загруженной раскладки. Обе лишние сборки удалены. Проверка и сортировка геометрии теперь зависят от элементов, ширины и ориентации. Регрессия проверяет нулевое число построений шаблона при поступившей раскладке, включая пустую. Режим анимации сохраняется. На Samsung в отдельном Edge измерены обработка входа, смена содержимого DOM и окончание анимации после 240 с без предварительного чтения страницы. Установленный #410 в первом горизонтальном цикле дал 4/174/508 мс при первом переходе и 3/77/389 при повторе, во втором — 2/43/378 и 3/57/394. Разброс между циклами существенный. В таблице приведены также замеры preview и портретной навигации. Физическое касание в установленном kiosk следует повторить после выпуска. [Журнал сравнений](https://github.com/decorum-guy/artem-control-center/pull/415#issuecomment-7392589491) · [#414](https://github.com/decorum-guy/artem-control-center/issues/414)

**Лайки.** Для той же песни и учётной записи сервер отдаёт время и значение последнего подтверждения во время новой проверки или сетевого сбоя. В «Обзоре» обе половины сохраняют соответствующую заливку, у сердца появляется значок часов. В окне указан статус обновления и время. Смена трека сбрасывает оба значения, смена версии учётных данных — значение соответствующего сервиса. При необходимости входа устаревшая оценка убирается. Проверены фоновая смена оценки, смена песни/аккаунта, отсутствие повторного поиска и отсутствие записи при чтении. Проверки браузера с фикстурами прошли в двух ориентациях. [#389](https://github.com/decorum-guy/artem-control-center/issues/389)

**Bluetooth, промежуточно.** В 00:15 МСК CSV содержал 19 удачных строк, PID 7640. За интервал с 22:50 МСК 03.12 private bytes менялись от 4384 до 5140 КиБ, первое значение 5088, последнее 5028 КиБ. Доступно 4789 МиБ RAM в последней точке. Сбор работает по прежнему расписанию. После 22:50 МСК 04.12 прочитать полный CSV с группировкой по PID. Причина прежнего роста на гигабайты остаётся открытой. [#412](https://github.com/decorum-guy/artem-control-center/issues/412)

**Выпуск после ревью.** Сначала сохранить установленный файл единственной задачи TV Executor и сверить его SHA-256 `710bce4cf98a42bf747ece1b33403e825fffe8439a228efd0cc6c7aabe7c5f96`. В отдельной копии базы `home-tv-control@a54629f9b0be` применить накопительный патч и проверить сумму `bbee000f3deb825d90b7e2d9d0563c4f0916fceb5866aecd12c3f5bb2035a5bf`. После HTTP-тестов переключить одну задачу, проверить readiness и квитанции через карточку. Затем выпустить панель штатным updater, проверить обслуживаемый SHA, сердце после TTL и обе ориентации. Для адресного отката вернуть сохранённый файл Executor, перезапустить его одну задачу и сверить исходную сумму. Панель при необходимости вернуть штатным откатом к #410 или более новой принятой базе. Проверить readiness и доступ к /remote с существующей парой iPhone. HA, YSH, настройки BLE, голосовые маршруты и pairing в этот rollout не входят. Задача #405 отложена. [Протокол Executor](TV_NATIVE_PLAYBACK.md) · [Обновление панели](AUTOMATIC_DEPLOYMENT.md)

## Предыдущая точка входа · установленный выпуск #410 и ревью оркестратора

**Основа — `22280cfcf1260e06e11457941333f4e009da095d`.** Оркестратор непосредственно сверил main, merge #410, включение принятого #408/#407, одинаковое Git-дерево кандидата `18e0f1b2acc5` и main (`93af52b04875d10976d788a0e3229cde79d05d38`), CI 6/6 обоих SHA. Установленный SHA Samsung, readiness 200 и аппаратные измерения — результаты локального исполнителя. В этом ревью SSH к хостам не открывался; снимки по локальным путям Mac оркестратор не просматривал.

Дополнительные поручения владельца учтены как часть выпуска: страница «Система», высота ASUS, начальная диагностика AVALAR Stage/спальни, память Bluetooth и отклик после простоя. История и адресный откат находятся [в разделе выпуска](#выпуск-410--03122026). [Дорожная карта](ROADMAP.md).

**Адресное ревью кода принято:** блокеров в проверенной музыкальной и BLE-дельте не найдено. Независимо выполнены 9 тестов `test_current_music_likes.py` и 8 тестов `test_ble_strip.py` на Python 3.12.16 с моделями сервисов/транспорта. Это не повторная аппаратная приёмка Samsung. В музыке действительно один search/verify и отдельный обязательный readback; в фоновом BLE путь завершается на объявлении, GATT остаётся для команды, физическое состояние ленты не выдумывается.

### Открытый остаток

- **[#411](https://github.com/decorum-guy/artem-control-center/issues/411): отдельные отказы pause/play.** Успешная заключительная серия подтверждает работающий путь, но не объясняет ранние accepted → unconfirmed и отказ до принятия. Следующий разбор должен связать один request ID с допуском, единственной отправкой ADB и чтением той же сессии; без автоматического повтора.
- **[#412](https://github.com/decorum-guy/artem-control-center/issues/412): суточная динамика памяти Bluetooth.** Снижение памяти произошло после восстановления bthserv ещё на #404. Новый код убрал частые фоновые GATT-подключения, но конкретное место утечки и окончательное устранение её причины не доказаны. После 04.12.2026, 22:50 МСК прочитать уже собираемый CSV, сравнивая интервалы одного PID. При раннем повторении торможения сохранить текущие данные до сброса.
- **[#414](https://github.com/decorum-guy/artem-control-center/issues/414): отклик после простоя при нормальной RAM.** Пункт выделен оркестратором из дополнительного поручения владельца. Скорректированные замеры без предварительного чтения UI — 572/147 мс после 26 минут и 419/255 мс другим методом после почти пяти минут. Отдельный опыт full/reduced показывает вклад анимации, но не объясняет весь эффект простоя. Штатная настройка motion сохранена.
- **[#389](https://github.com/decorum-guy/artem-control-center/issues/389): небольшой остаток отображения лайков.** Через 45 с liked/not_liked сменяется на checking; время предыдущей проверки остаётся, заполнение временно снимается. Повторного поиска песни нет. Следующая узкая доработка — сохранять последнюю известную оценку той же песни/аккаунта с явной отметкой обновления/давности.
- **[#405](https://github.com/decorum-guy/artem-control-center/issues/405)** по быстрым нажатиям остаётся отложенной. Не выдавать перечисленные изменения за устранение внешней потери запросов.

Очными остаются голос владельца для устройств/лайков, касание отдельного пульта iPhone, реальный микрофон Samsung и пробуждение уже спящего ASUS. Успешные автоматизированные проверки их не заменяют. Виджет iPhone и остальные сохранённые маршруты остаются обязательными.

Оркестратор в этом раунде обновил документы, статус #389 и добавил #414. Исходники, драйвер, настройки Samsung и production не менял. CI проверенной документационной головы `b52cdba0839d` был 6/6; проверки последующей правки документов оцениваются отдельно. Исторические записи ниже сохраняются как история.

## Поручение перед выпуском #410 · 03.12.2026

**Владелец разрешил реализовать новые лайки в «Обзоре», ускорить подготовку их состояния, выполнить полный CI и опубликовать/установить общий выпуск с принятым #408.** Быстрые нажатия #405 разобрать после этого; они не блокируют текущий выпуск. Повторно спрашивать разрешение на тот же merge/адресную установку не требуется.

Верхнеуровневый чат остаётся оркестратором. Локальный агент — исполнитель. Читать AGENTS.md, RULES.md, [план](ROADMAP.md) и **[полное задание на реализацию и выпуск](prompts/LOCAL_MUSIC_LIKE_CACHE_AND_RELEASE_2026_12_03.md)**. Прежние указания ожидать отдельного решения о выпуске и не добавлять кнопки лайков в «Обзор» заменены новым поручением владельца.

### Что подтверждено

- Main непосредственно сверён в GitHub: #404, `56d3ee0684ad7c9f7b7e7a4f4b1d124c7e8b5209`. Samsung на этой версии по последнему отчёту исполнителя. Новые музыка/кэш из этого задания ещё не реализованы.
- #408 `4e03d8ed22b4f4b72113227080d2b9a06c1eb2d2` принят повторным ревью оркестратора, CI 6/6; включает принятый #407 `ddb8158ab12e`. Прежние ошибки отдельных битов playback и позднего mute исправлены. #409 закрыта по разработке, но установленный runtime ещё требует обновления.
- Владелец нашёл ручной лайк в основном разделе «Музыка», проверил его и сообщил, что он работает. Это прямая обратная связь владельца. Она не заменяет проверку нового обзорного окна и не подтверждает ещё не выполненные голосовые/аппаратные пункты.
- По текущему коду предзагрузка лайков начинается от GET интерфейса. Read-path и write-path YouTube не делят подготовленное сопоставление; после readback результат снова инвалидируется. Это подтверждает повторную работу; реальные задержки Samsung по стадиям ещё нужно измерить.

### Согласованное изменение

Одна обзорная кнопка с вертикально разделённым сердцем: слева Яндекс, справа YouTube, независимые заливка/контур по оценкам. По нажатию — маленькое окно над виджетом с затемнением фона, двумя целями и статусами. Открытие окна ничего не записывает.

Подготовка начинается на сервере при новой подтверждённой песне Mini 2. Общий ограниченный RAM/SQLite-кэш разделяет найденную запись и её оценку; read API и операции записи используют одно сопоставление. Browser store общий для «Обзора», окна и /music. Проверку факта записи сохранить; её подтверждённый результат сразу обновляет общий статус без нового поиска и лишнего сброса. Источник, аккаунт, свежесть, неопределённость и запрет автоматического replay остаются обязательными.

### Следующий шаг исполнителя

Реализовать музыкальную доработку в отдельной ветке/PR, объединить её с принятым #408 и актуальными документами #406, проверить точное итоговое дерево и полный CI. Затем выполнить уже согласованный выпуск по порядку **Executor → Panel Agent → HA 0.2.1/экспорт pause**, учитывая автодеплой Samsung. Резервные копии и совместимую сторону Executor подготовить до merge; откат — HA → панель → Executor. [Протокол #408](https://github.com/decorum-guy/artem-control-center/blob/4e03d8ed22b4f4b72113227080d2b9a06c1eb2d2/docs/TV_NATIVE_PLAYBACK.md).

Виджет iPhone, updater/квота #388, iCloud, календарь, яркость, музыка, VPN/YouTube, ASUS и полная мощность сохраняются. `ASUS ON` после успешного пробуждения спящего устройства удаляет владелец. #405 оставить открытой и отложенной; новые устройства и firmware/root Мини 2 остаются отдельным backlog.

Оркестратор в этом раунде обновил постановку/документы и #389, исходники и production не менял. Исполнитель должен различать доступные автоматизированные проверки и ещё не выполненные речь/касания владельца. Короткий итог в чат, подробные доказательства и адресный откат — в передаче.

Исторические статусы ниже сохраняют контекст и не заменяют эту точку входа.

## Историческая передача: Coffee vertical slice

Date: 2026-07-29  
Status: implemented in Draft PRs; not deployed  
Primary review: [Artem Control Center PR #14](https://github.com/decorum-guy/artem-control-center/pull/14)  
Bot review: [AliceTG Bot PR #1](https://github.com/decorum-guy/AliceTG_Bot/pull/1)

This document contains the complete GitHub-first continuation context. No
production secret, Telegram identifier, notification target or private webhook
is included.

## 1. Architecture and authority

```text
Dashboard browser
  <- SSE revision hints + HTTP snapshot reconciliation
  -> typed localhost Panel Agent API
  -> fixed AliceTG Bot internal coffee API
  -> Home Assistant helpers/device
```

| Field or operation | Canonical authority | Transport / executor |
| --- | --- | --- |
| Coffee physical state and availability | Home Assistant | Panel Agent HA REST + WebSocket |
| Confirmed activation timestamp | Home Assistant | `input_datetime.coffee_last_turned_on` |
| Warm-up duration | Home Assistant | `input_number.coffee_warmup_minutes` |
| Long-running warning threshold | Home Assistant | `input_number.coffee_long_running_minutes` |
| Timing edits from Telegram | Home Assistant | AliceTG Bot `CoffeeTimingPolicyService` |
| Timing edits from dashboard | Home Assistant | Panel Agent → AliceTG Bot `CoffeeTimingPolicyService` |
| Notification enable/channel policy | AliceTG Bot persistent state | Protected bot API |
| Coffee notification delivery, receipts and retries | AliceTG Bot | Bot scheduler |
| Coffee turn-on/turn-off | Home Assistant | Narrow bot action gateway + HA read-back |
| Browser credentials | None | Browser calls Panel Agent only |

The 60-minute value is a `running too long` warning threshold, not warm-up and
not a physical overheat signal. Frontend code contains no 13/15/60 timing
constant; fixture values arrive through the same typed dashboard API shape.

### Transport matrix

| Source → consumer | Transport | Cadence / recovery |
| --- | --- | --- |
| Home Assistant → Panel Agent | REST initial snapshot + authenticated WebSocket `state_changed` | transport liveness is connection-based; reconnect performs REST reconciliation |
| AliceTG Bot settings → Panel Agent | fixed typed HTTP | request-driven with sanitized last-known cache |
| AVALAR Site → Panel Agent | HTTP live/ready polling | shared-hosting polling only; no daemon/WebSocket |
| Panel Agent → browser | SSE `/api/v1/events` | non-durable revision hints |
| Browser → Panel Agent | GET `/api/v1/snapshot` | initial, after SSE, after reconnect, visibility restore and periodic fallback |

`DashboardSnapshot` is the canonical browser reconciliation payload. SSE never
contains raw HA state or secrets and does not guarantee durable delivery.
Missing any event is recovered by a complete snapshot GET.

## 2. Implemented endpoints

### AliceTG Bot

All five routes require:

```text
Authorization: Bearer <CONTROL_CENTER_API_TOKEN>
```

Routes:

```text
GET   /internal/notification-settings/coffee
PATCH /internal/notification-settings/coffee
GET   /internal/control-center/coffee/timing
PATCH /internal/control-center/coffee/timing
POST  /internal/control-center/coffee/action
```

`CONTROL_CENTER_API_TOKEN` is independent from the existing personal
`SHORTCUTS_SECRET_TOKEN`. The personal `/shortcut/espresso` contract and its
authentication remain unchanged.

Notification settings contain only:

- warm-up notification enabled;
- warm-up Telegram/iPhone enabled;
- long-running notification enabled;
- long-running Telegram/iPhone enabled.

Timing and delivery receipts are rejected from notification PATCH. PATCH uses
an opaque `expectedRevision`, forbids unknown fields, saves atomically and
reschedules active alerts once only when settings effectively changed.
Telegram handlers call the same atomic
`AppStateStore.mutate_coffee_notification_settings` primitive for all six
notification values. Every effective Telegram change updates the persistent
opaque revision and `updatedAt`; unchanged mutations preserve both. Therefore
a dashboard PATCH using a revision obtained before a Telegram change receives
`409`. Timing and PushWard show-seconds remain outside this revision domain.

Timing GET/PATCH reads and writes the two HA helpers. PATCH:

- accepts at least one whole-minute field;
- checks current HA revision;
- validates the actual helper `min`, `max` and `step`;
- writes through `input_number.set_value`;
- reads both helpers back;
- attempts rollback if a multi-field update fails;
- never changes the initialization marker or writes defaults on error.

Actions accept only `turn_on` and `turn_off` plus a constrained `requestId`.
They have a bounded in-process idempotency cache, serialized execution,
rate-limit, pre-read and HA confirmation read-back. Already-satisfied state is
a confirmed no-op and does not create a new activation cycle.

### Panel Agent

```text
GET   /api/v1/snapshot
GET   /api/v1/events
GET   /api/v1/settings/coffee/timing
PATCH /api/v1/settings/coffee/timing
GET   /api/v1/settings/notifications/coffee
PATCH /api/v1/settings/notifications/coffee
POST  /api/v1/actions/home/coffee
```

Panel Agent attaches the upstream Bearer token server-side. It never returns
that token to the browser. There is no generic forwarding route.

Independent mutation gates:

```text
PANEL_WRITES_ENABLED
PANEL_COFFEE_TIMING_WRITES_ENABLED
PANEL_COFFEE_NOTIFICATION_WRITES_ENABLED
PANEL_COFFEE_ACTIONS_ENABLED
```

A mutation requires the global gate and its specific coffee gate. All default
to `false`. Timing and action mutations additionally refresh the Panel Agent HA
snapshot and compare the new helper/device state with the bot-confirmed result.
Mutation responses use `Cache-Control: no-store`.

`SnapshotPublisher` owns the latest normalized snapshot. Meaningful service,
source, health, capability or data changes increment a process-local monotonic
revision and update `generatedAt`. Volatile freshness/latency/observation
timestamps do not by themselves create revisions. Subscriber queues hold only
the latest revision, so slow/disconnected browsers cannot block adapters or
leak unbounded memory.

Home Assistant transport liveness is independent from entity timestamps:

- `last_changed` and `last_updated` remain device observations only;
- a successful REST snapshot is live during startup/reconnect grace;
- authenticated and subscribed WebSocket plus a confirmed snapshot remains
  live indefinitely even when no allow-listed entity changes;
- disconnect records transport failure immediately and exposes last-known
  state as `cached`, then `stale` after `PANEL_HA_STALE_AFTER_SECONDS`;
- reconnect performs a fresh REST snapshot before actions become available
  again;
- WebSocket ping/pong and repeated connectivity observations do not publish
  snapshot revisions.

Sanitized HA service data exposes `websocketConnected`, `snapshotConfirmed`,
`lastSuccessfulRestAt`, `lastTransportConnectedAt` and
`lastTransportFailureAt`. These timestamps are diagnostic metadata and are
excluded from snapshot fingerprinting.

SSE event types:

- `connected` with current revision and generation time;
- `snapshot` with the new revision;
- `heartbeat` with current revision.

The browser performs a deduplicated full GET after a newer revision and after
every reconnect. It keeps a calm 45-second reconciliation while SSE is healthy,
falls back to 5-second polling while visible if SSE fails, uses a non-aggressive
60-second interval while hidden, and refreshes immediately on visibility
restore. One coordinator owns an AbortController and coalesces concurrent
refresh requests.

GET responses expose `live`, `stale` or fixture source mode. The server-side
Alice client retains the latest successful GET as an in-memory stale fallback.

### Dashboard

`/settings` contains a compact Coffee section:

- current warm-up and long-running values from the API;
- explanation that values are shared with Telegram and stored in HA;
- pending, confirmed, validation, conflict, unavailable and writes-disabled
  states;
- separate warm-up and long-running notification/channel toggles;
- a 30-second refresh that observes Telegram-side timing changes without a
  dashboard restart.

Home and Overview coffee buttons use the typed action endpoint. Disabled gates
have an explicit explanation. Enabled turn-on requires confirmation, displays
pending state and reports only the HA-confirmed result. After confirmation the
browser fetches a complete snapshot; it never manually mutates the coffee
service. Timeout/unknown result never produces fake success.

Coffee elapsed/progress/remaining presentation uses a local one-second clock
anchored to the last snapshot time. It derives state only from HA
`turnedOnAt` and canonical timing helpers; stale/unavailable timing disables
precise derivation. Warming can therefore become ready and later
running-too-long without waiting for another snapshot.

## 3. Environment variables

Values are intentionally omitted.

AliceTG Bot:

```text
CONTROL_CENTER_API_TOKEN
SHORTCUTS_SECRET_TOKEN
HA_URL
HA_LONG_LIVED_TOKEN
APP_STATE_PATH
COFFEE_TIMING_REFRESH_INTERVAL_SECONDS
COFFEE_TIMING_STALE_AFTER_SECONDS
COFFEE_TIMING_REFRESH_MAX_BACKOFF_SECONDS
```

Panel Agent:

```text
PANEL_ALICE_BASE_URL
PANEL_ALICE_CONTROL_CENTER_TOKEN
PANEL_HA_URL
PANEL_HA_TOKEN
PANEL_HA_STALE_AFTER_SECONDS
PANEL_WRITES_ENABLED
PANEL_COFFEE_TIMING_WRITES_ENABLED
PANEL_COFFEE_NOTIFICATION_WRITES_ENABLED
PANEL_COFFEE_ACTIONS_ENABLED
PANEL_HTTP_REQUEST_TIMEOUT_SECONDS
PANEL_SSE_HEARTBEAT_SECONDS
```

`PANEL_ALICE_CONTROL_CENTER_TOKEN` and `CONTROL_CENTER_API_TOKEN` must contain
the same newly generated value at deployment. Neither is the personal Shortcut
token.

## 4. Branches and review commits

| Project | Branch | Review commit at handoff preparation | Draft PR |
| --- | --- | --- | --- |
| Artem Control Center | `feat/local-integrations-foundation` | reviewed base `cdebb69`; transport-liveness correction is the PR HEAD | [#14](https://github.com/decorum-guy/artem-control-center/pull/14) |
| AliceTG Bot | `feat/control-center-ha-timing` | `75cb62d350ea0b6d9f11f9f927f9226fb11a1de4` | [#1](https://github.com/decorum-guy/AliceTG_Bot/pull/1) |
| AVALAR | `feat/control-center-integration` | `ef7d119` | [#1](https://github.com/decorum-guy/AVALAR/pull/1); unchanged by this slice |

Use the PR metadata as the authoritative full SHA after documentation
publication.

## 5. Files changed in this slice

AliceTG Bot:

- `.env.example`, `README.md`;
- `app/config.py`, `app/main.py`;
- `app/services/app_state.py`;
- `app/services/coffee_timing_policy.py`;
- `app/services/control_center_coffee.py`;
- `app/web/internal_routes.py`;
- `docs/CONTROL_CENTER_API.md`;
- `tests/test_coffee_timing_policy.py`;
- `tests/test_control_center_api.py`.

Control Center:

- dashboard: `App.tsx`, `CoffeeSettings.tsx`, `coffeeApi.ts`, `pages.tsx`,
  `snapshotStream.ts`, `widgets.tsx`, `styles.css`;
- Panel Agent: `alice_control.py`, `contracts.py`, `home_assistant.py`,
  `integrations.py`, `main.py`, `settings.py`, `snapshot.py`;
- shared TypeScript contracts;
- Panel Agent and Playwright tests;
- development and integration documentation.

## 6. Tests and exact commands

AliceTG Bot:

```text
/Users/aartemida/Documents/artem-control-panel-proj/.tooling/alice-bot-venv/bin/python \
  -m unittest discover -s tests -v
/Users/aartemida/Documents/artem-control-panel-proj/.tooling/alice-bot-venv/bin/python \
  -m compileall app tests
git diff --check
```

Control Center:

```text
npm run lint
npm run typecheck
npm run test:unit
npm run test:python
npm run build
npm run test:e2e
git diff --check
```

Current verified totals:

- AliceTG Bot: 34 tests;
- dashboard unit: 11 tests;
- Panel Agent: 35 tests;
- Home Assistant mirror contracts: 4 tests;
- Playwright Chromium: 12 tests.

Screenshots, generated from fixtures and excluded from Git:

```text
/Users/aartemida/Documents/artem-control-panel-proj/artifacts/ui-review/coffee-settings.png
/Users/aartemida/Documents/artem-control-panel-proj/artifacts/ui-review/coffee-home.png
```

## 7. Home Assistant non-Git files and mirror

The local HA config is not a Git repository. Reviewable non-secret copies and
contracts are mirrored in:

```text
integration-patches/home-assistant/
```

Expected entities/scripts:

- `input_number.coffee_warmup_minutes`;
- `input_number.coffee_long_running_minutes`;
- `input_boolean.coffee_timing_initialized`;
- `input_datetime.coffee_last_turned_on`;
- `script.coffee_turn_on`;
- `script.coffee_turn_off`.

The helpers have no permanent `initial`. Initialization is explicit and
idempotent; restart restores the prior HA state. The long-running binary sensor
requires `input_boolean.coffee_timing_initialized == on` in both state and
availability templates, so pre-bootstrap helper values cannot raise a warning.

## 8. Deployment and migration order

No step below was run in this session.

1. Merge/review the HA patch and use the portable HA deployment script in a
   separately approved window.
2. Run HA config validation, apply configuration, and perform the separately
   approved HA reload/restart needed to create entities.
3. Verify helper bounds, script presence, activation automation and restored
   state without operating the physical device.
4. Merge/deploy AliceTG Bot PR #1 with a new random
   `CONTROL_CENTER_API_TOKEN`; keep the personal Shortcut token unchanged.
5. Run migration `status`, then `dry-run`; review legacy/current HA values.
6. Only with explicit approval, run migration `apply`. Verify both values and
   that the initialization marker is set last.
7. Configure Panel Agent with the same new token, HA read credentials and all
   coffee write gates `false`.
8. Verify Bot/Panel GET contracts, automatic Telegram-side refresh and stale
   behavior.
9. Enable notification writes, then timing writes, one gate at a time after
   review.
10. Enable coffee actions last, only after stable HA scripts and a separately
    approved non-device validation plan.

## 9. Rollout verification

- Bot health is live/ready and timing helpers are available.
- Bot readiness is `200` only for fresh, initialized canonical timing;
  cached/stale/uninitialized timing is `503` while liveness remains `200`.
- Snapshot SSE connects, emits heartbeat and causes a full GET after a newer
  revision; temporary GET failure keeps the last successful UI.
- Leave HA entities unchanged beyond `PANEL_HA_STALE_AFTER_SECONDS` while the
  authenticated WebSocket stays connected: source remains `live` and the
  state-appropriate coffee action remains available.
- Disconnect the WebSocket: source becomes `cached`, then `stale`; actions are
  disabled. Reconnect and REST reconciliation restore `live` and capabilities.
- GET timing returns current HA values and a changing opaque revision.
- Change timing through Telegram; Bot refresh and dashboard refresh show it
  without restart.
- Change a notification toggle through Telegram; Bot revision and `updatedAt`
  change, and a Control Center PATCH with the pre-change revision returns
  `409`.
- With writes still disabled, all PATCH/action calls return policy-disabled.
- After enabling a settings gate, PATCH returns only after HA/bot read-back.
- Stale revision returns `409` and UI asks for refresh.
- Notification channel disabled state is not shown as delivery failure.
- Browser network payloads contain no upstream Bearer token.
- Existing personal Shortcut continues using its original token and behavior.
- Action validation must not be performed on the physical coffee machine
  without separate explicit approval.

## 10. Rollback

1. Disable all three narrow Panel Agent coffee gates first.
2. Roll back Control Center UI/Panel Agent to the prior image/commit.
3. Roll back AliceTG Bot to the prior image/commit; do not alter the personal
   Shortcut token.
4. Retain initialized HA timing helper values unless the HA package itself is
   deliberately rolled back.
5. If rolling back the HA package, validate config and use the documented HA
   configuration backup; do not fabricate or reset helper values.

## 11. Known gaps and disabled behavior

- HA package and initialization migration are not deployed.
- New runtime token is not generated or installed.
- All production coffee write gates remain disabled.
- No production coffee action has been executed.
- The action gateway currently reuses the confirmed switch implementation
  until the reviewed HA scripts are deployed; its public contract is already
  script-compatible.
- `requestId` idempotency is bounded and in-memory; it does not survive a bot
  restart. Durable idempotency is a later hardening task.
- Panel GET cache is in-memory; durable sanitized settings cache is later.
- Snapshot revisions and subscriber state are process-local and intentionally
  non-durable; a Panel Agent restart is recovered by full snapshot GET.
- Loopback-only deployment remains the current security boundary. LAN/public
  authentication is a future deployment gate, not added here.
- Delivery receipts remain bot-internal and have no dashboard UI.
- Dashboard screenshots and E2E mutations use deterministic fixtures.
- Calendar, tasks, backups and unrelated service actions remain fixture or
  placeholder work outside this slice.

## 12. Recommended next task

Perform a GitHub-only security and rollout review of PR #1 and PR #14:

1. inspect route schemas and error redaction;
2. confirm HA helper bounds/scripts in the mirrored patch;
3. review token distribution and gate defaults;
4. prepare an operator checklist for a no-device staging rollout.

Do not broaden that review into AVALAR, a general notification platform or UI
redesign.

## Единый выпуск панели и устройств Алисы · 02.12.2026

В интеграционном [PR #399](https://github.com/decorum-guy/artem-control-center/pull/399) зафиксировано проверенное дерево кандидата `cebece1dfe3b77be86c933b2114ea6a0bc26fd4e`. В него включены #390–#393 и ночной календарь из #394–#398. [Проверки интеграционного PR](https://github.com/decorum-guy/artem-control-center/actions/runs/46752154348).

Перед выпуском Samsung обслуживал `4a7eb8433b5e1d9ec4909b0dca13bcc4c91156f5` с профилем `accepted-v2`. Стартовое значение `PANEL_ALICE_NATIVE_DEVICES_ENABLED` — `false` по умолчанию. На Samsung в `ArtemControlCenter/release-backups/release-399` сохранены прежний файл исполнителя, настройки, XML задачи и `runtime.env`. Исполнитель ТВ стартовал задачей `Home TV Executor` из ревизии `a54629f9b0bebc4c9725ffb62c0744db002c6f45`. Для адресного отката остановить только эту задачу, восстановить `tv_executor.py.before` в её каталоге и снова запустить задачу. Проверить доступность через статус исполнителя.

На VPS проверены Home Assistant 2026.11.2 и Yandex Smart Home 1.1.3. В закрытом каталоге `/home/codex/homeassistant/backups/release-399` сохранены исходные файлы HA/YSH и Compose. В отдельной копии `check_config` подтвердил совместимость конфигурации. В объединённом YAML есть яркость панели и четыре новых экспорта. Для отката восстановить исходный `capability_custom.py`, убрать добавленные каталог компонента и пакет экспорта, запустить проверку конфигурации и перезапустить только HA. Старые сценарии возвращаются обратимым переключателем в «Доме с Алисой». [Протокол установки и живой приёмки](ALICE_NATIVE_TV_ASUS.md).

Образ бота до выпуска сохранён под тегом `homeassistant-telegram-bot:rollback-pr399` и в архиве `bot-original-image.tar.gz` с проверенным gzip. Его digest начинается с `83223f85cc74`. Кандидат `homeassistant-telegram-bot:icloud-pr46-live-base` (`2f63329ce220`) добавляет к точному live-образу четыре файла адаптера из [AliceTG_Bot #46](https://github.com/decorum-guy/AliceTG_Bot/pull/46) на `d55b4531d072`. Исходные версии заменяемых файлов совпали с live. Проверены хеши сохранённых рабочих изменений Telegram polling из локального checkout. В контейнерах без сети прошли 48 тестов провайдера, 10 API-тестов и 6 тестов Telegram polling. Для отката снова выбрать сохранённый тег и пересоздать только сервис `telegram-bot` с сохранённым Compose и тем же data volume. Проверить `/health/live` и `/health/ready`.

Выпуск `9533c275219e1c043f589401de1c876a95e645f6` совпал деревом с кандидатом. #390–#393 отмечены как merged. Samsung штатно установил выпуск, отдал тот же SHA в `dashboard-build.json` и вернул 200 для readiness и календаря. [CI итогового main](https://github.com/decorum-guy/artem-control-center/actions/runs/46756862713).

Патч TV Executor установлен в единственной задаче, SHA-256 файла начинается с `a79d44611bfb`. HA загрузил `artem_native_devices` и адресный патч YSH 1.1.3. После штатного запуска Samsung с флагом по умолчанию отдельно включён `PANEL_ALICE_NATIVE_DEVICES_ENABLED=true`. В «Доме с Алисой» импортированы Телевизор, Ютуб на телевизоре, ВПН телевизора и Асус. Три имени сохранены кириллицей по требованию интерфейса Яндекса. Все четыре карточки настроены для зала. Пять старых ТВ-сценариев выключены переключателем с сохранением фраз. Сценарий ASUS ON сохранён, его прежняя обработка пробуждения подавлена флагом. Проверенные старые фразы не совпадают с «включи Асус».

Живой вызов через HA подтвердил экран, mute/unmute, абсолютную и относительную громкость, запуск YouTube после погашения экрана. В аудите есть `alice-native:…:confirmed`. Для VPN и ASUS отдельно зафиксированы `accepted` и `confirmed`. ASUS уже был доступен, так что этот шаг проверял повтор на готовом backend. Яркость панели вновь публикуется в HA. Проверка распознавания фраз самой колонкой и слышимого звука остаётся очной.

Адаптер iCloud установлен поверх сохранённого образа после нового Samsung. Готовность бота на `/health/ready` подтверждена. На временном событии правка заголовка через UI сохранила исходное время, часовой пояс и одно уведомление по независимому чтению iCloud. Устаревший редактор сообщил о конфликте. Более новая правка и её ETag остались сохранены. Событие удалено. HSE открылся в панели только для просмотра.

На Samsung добавлены два пути к ранее проверенным файлам Whisper. Производственный endpoint распознал синтетическое русское аудио. Реальная запись микрофоном остаётся для приёмки. Для отката настроек нативного маршрута и диктовки существуют поэтапные копии `runtime.env.pre-native` и `runtime.env.pre-dictation`. [Руководство по диктовке](ALICE_REMINDER_DICTATION.md).

Контроль VPN выполнен на самом ТВ. Android и HA подтвердили исходное отключение, подключение через нативную кнопку, сохранение соединения после YouTube и mute, затем повторное включение без разрыва. Отдельный запуск с погашенного экрана через карточку Яндекса подтвердился в аудите и вернул экран в состояние on. Первый облачный запуск дал `unconfirmed`, дальнейший запуск из подтверждённого off прошёл. Серверный запуск и браузерная карточка не проверяют распознавание конкретной голосовой фразы.

В живой панели через туннель к Samsung проверены сетка до `24:00`, стрелки, «Сегодня» и открытие событий при `1280×720` и `720×1280`. Временное напоминание создано штатной формой и удалено до срока. На момент проверки у Станции отсутствовал активный трек для безопасной проверки двух сердечек. Маршрут команд музыки проверен CI. [Старт без сенсорной блокировки](https://github.com/decorum-guy/artem-control-center/pull/400) выпущен отдельным изменением того же профиля. Ручная блокировка проверяется удержанием, а перезагрузка открывает новую сессию разблокированной.

Samsung обслуживает `72a96c9b579a19596fa11d80493b3ab01d8cacdb`. Для этого SHA прошли шесть проверок на main. Из-за `github_unavailable` на Samsung объект Git передан по существующему SSH, сверены SHA и контрольная сумма bundle. Обычный updater применил сборку, а после прерванной передачи процесса предусмотренное восстановление того же SHA выполнено через временную задачу планировщика. Подтверждены readiness 200, last-known-good на новом SHA, отсутствие транзакции и один kiosk-процесс. В браузере живой сборки свежая страница открылась разблокированной, удержание замка сработало, перезагрузка снова открыла разблокированную страницу. [CI на main](https://github.com/decorum-guy/artem-control-center/actions/runs/46764765924).

## Голосовое выключение ТВ и серии громкости · 02.12.2026

Samsung при входе в этот раунд обслуживал `72a96c9b579a19596fa11d80493b3ab01d8cacdb`, профиль `accepted-v2`. Основной выпуск и iCloud-адаптер повторно не устанавливались. Состояние адаптера и проверки тестового события приведены в предыдущем разделе. [Выпуск панели](https://github.com/decorum-guy/artem-control-center/pull/399) · [Запуск разблокированной](https://github.com/decorum-guy/artem-control-center/pull/400) · [Серверный PR](https://github.com/decorum-guy/AliceTG_Bot/pull/46).

**Применено в Яндексе.** Карточка «Телевизор» в зале экспортирует экран, mute и громкость. Все пять выключенных сценариев «Панель ТВ» всё ещё имели по четыре голосовых условия. Среди них была точная фраза «выключи телевизор». Владелец услышал ответ об отключённом сценарии. До правки при отправке той же фразы текстом на Мини 2 в журнале отсутствовал нативный вызов. Для выключенных сценариев включения, выключения и трёх вариантов YouTube сохранены исходные объекты. Двадцать прежних голосовых условий заменены пятью различными архивными фразами. Повторное чтение всех пяти подтвердило выключенное состояние и совпадение остальных полей с копией. При обновлении Яндекс может включить сценарий, если опустить `is_active`, поэтому при записи явно передавалось `false`. Сценарий `ASUS ON` сохранён.

После переключения текстовые команды «Выключи телевизор», «Включи телевизор», «Включи Ютуб на телевизоре» по одному разу прошли через HA и TV Executor. В аудите Samsung записаны `alice-native:screen-off:confirmed`, `alice-native:screen-on:confirmed`, `alice-native:youtube-start:confirmed`. Идентификаторы совпали с результатами HA. Событий пяти старых маршрутов в том же интервале не наблюдалось. Это техническая проверка пути. Погашение было подтверждено исполнителем во время команды, при следующем отдельном чтении статус уже был `on`. Причина последующего изменения не установлена. Физическая подсветка, слышимый ответ и фраза, произнесённая человеком после исправления, ещё не проверены.

**Откат голосовых условий.** В контейнере HA на VPS находится приватная копия пяти сценариев `/config/.artem-recovery/tv-voice-20261202/five-disabled.json` с режимом 0600. Рядом сохранён адресный инструмент восстановления. В режиме `check` он сверил все пять объектов. По команде ниже он возвращает исходные условия с прежними ID, шагами и выключенным состоянием и перечитывает результат. При расхождении конфигурации выполнение останавливается. Откат сам вернёт исходную коллизию.

```sh
ssh ha-vps 'docker exec homeassistant python /config/.artem-recovery/tv-voice-20261202/restore_five.py check'
# Для согласованного отката заменить последний аргумент check на restore.
```

**Громкость установленного выпуска.** В облачной серии из четырёх «+» один запрос дошёл до HA и исполнителя, уровень изменился с 27 до 28. В серии из четырёх «−» три ответа Яндекса были HTTP 200 с `UNKNOWN_ERROR` и сообщением «Что-то пошло не так. Попробуйте позднее ещё раз». Один запрос дал нативное подтверждение и 28 → 27. При четырёх прямых вызовах сервиса HA с чередованием знаков первый шаг дошёл до Samsung, остальные три HA отклонил с сообщением «Команда уже выполняется». Это два разных места отказа. Закрытое облако не сообщает, почему оно отклонило недоставленные запросы.

**Только в PR.** [Исправление громкости #402](https://github.com/decorum-guy/artem-control-center/pull/402), ветка `codex/native-tv-volume-bursts`, SHA `b283a85169278377293c6740a77ab8c7f2ee8996`. На точной версии YSH 1.1.3 дополнительно воспроизведено последовательное чтение кадров облачного WebSocket. Кандидат допускает несколько доставленных относительных команд и подтверждает каждую по идентификатору после проверки итоговой громкости. Обрабатываются порядок, округление, границы шкалы, повторный идентификатор, занятость, таймаут и потеря ответа. Локальный кандидат не может исполнить команду, которую внешняя платформа не передала. Установка и возврат каждого файла описаны в [протоколе на SHA кандидата](https://github.com/decorum-guy/artem-control-center/blob/b283a85169278377293c6740a77ab8c7f2ee8996/docs/ALICE_NATIVE_TV_ASUS.md). Слияние может запустить автообновление панели. Рабочие компоненты из #402 ещё не устанавливались.

Локально прошли `npm run check`, 45 адресных тестов Panel Agent/HA/TV API, 12 тестов исполнителя с настоящим HTTP-обработчиком, 11 тестов облачного клиента YSH 1.1.3 и 17 сценариев Chromium в штатном V3-профиле CI. На сквозном стенде с подставным ТВ результат четырёх «+» был 5 → 9, четырёх «−» — 9 → 5, чередования — 5 → 5. Серия «+,+,−» на верхней границе 32 дала 31. Каждая группа имела одно совпавшее подтверждение. [CI на SHA кандидата](https://github.com/decorum-guy/artem-control-center/actions/runs/46951351018) · [Все проверки PR](https://github.com/decorum-guy/artem-control-center/pull/402/checks).

**Пульт iPhone.** Телефон использует отдельный защищённый веб-пульт и маршруты `/remote/api/{status,command}`. Запросы передаются через relay, SSH-туннель и локальный исполнитель. До изменения сценариев четыре задачи Samsung работали, оболочка через relay возвращала 200, статус без авторизации — 401. Внешний HTTPS-вход требовал клиентский сертификат. Изменения голосовых условий не затронули эту цепочку. Сценарии мобильного веб-пульта проверены в Chromium. Касание на физическом iPhone осталось для владельца.

**Оставшаяся приёмка.** По просьбе владельца испытания на работающем телевизоре отложены. Нет оставленного наблюдателя и запланированного автоматического возобновления. Когда просмотр завершён и владелец сообщит, что проверку можно продолжить:

1. Проверить вслух выключение и включение экрана, «Включи Ютуб на телевизоре», «Убери звук на ТВ», «Верни звук на ТВ» и «Включи ВПН телевизора». Сверить экран, звук и ответ колонки. Нажать «Домой» в отдельном пульте iPhone. После согласованной установки #402 сопоставить быстрые «+», «−» и чередование в пульте Яндекса с аудитом и фактическим уровнем Android.
2. Когда ASUS спит, произнести «Алиса, включи Асус». Исполнитель сверяет появление health. Старый сценарий остаётся до приёмки.
3. На Samsung в описании напоминания нажать «Диктовать», сказать короткую фразу и нажать кнопку ещё раз. Проверить получившийся текст.
4. На играющем треке проверить тихие сердечки панели. На свежем треке произнести «Алиса, лайк везде» и сверить слышимый ответ и результат обоих сервисов. Во время чтения состояния в этом раунде воспроизведение было на паузе.

### Очная фраза, пульт и вспышки Samsung · 03.12.2026

**Выпуск.** Эндпоинт production-build Samsung отдал `72a96c9b579a19596fa11d80493b3ab01d8cacdb`, readiness — 200. Файл штатного TV Executor имеет SHA-256 `a79d44611bfbcf76a2dc157310a228f5ad4164171c1b14669d0128ff29a5df8e`. Ниже московское время.

| Проверка | Маршрут и наблюдение |
| --- | --- |
| Голос владельца «Выключи телевизор» | В 00:10:33 зарегистрирован один `screen-off`, аудит `50f2ffba…:confirmed`. В 00:10:36 Android показал подсветку `4` и `screen=off`, в следующих шести чтениях состояние сохранялось. Владелец сообщил, что колонка промолчала. |
| Голос владельца «Включи Ютуб на телевизоре» | Один `youtube-start` в 00:10:55, аудит `e055dc52…:unconfirmed` через 3,77 с. YSH записал `INTERNAL_ERROR` для `button.artem_tv_youtube`. Владелец услышал ошибку. В 00:10:58 подсветка уже была включена, отдельное чтение обнаружило YouTube на переднем плане. На обеих фразах прежние ТВ-сценарии отсутствовали в подписке HA. |
| Голос владельца «Включи ВПН телевизора» | В 00:46:29 одна команда `vpn-connect`, принятие через 0,44 с, подтверждение через 0,82 с (`2dcb8ebd…`). Владелец услышал стандартный сигнал умного устройства. До и после Android сообщал о подключённом VPN, YouTube остался на экране. Это живой повтор на уже подключённом VPN. |
| «Убери звук на ТВ» и «Верни звук на ТВ» | Обе точные фразы переданы текстом на Мини 2 в 00:48. Каждая дала один `mute-set:confirmed` на телевизоре. Android независимо показал `muted=true`, уровень 0, затем `muted=false` и исходные 27. Владелец видел обе смены на телевизоре. Ввод с микрофона для этих двух действий отдельно не изолировался. Формулировки без названия устройства владелец наблюдал как команды самой колонке. |
| Карточки Яндекса | При исходно открытом YouTube карточка погасила подсветку. Два независимых чтения Android вернули `4/off`. Карточка YouTube получила `confirmed`, чтение показало `0/on` и нужный пакет. После выхода из YouTube на домашний экран и погашения подсветки карточка также получила один `confirmed` за 3,91 с. Android показал открытый YouTube и включённый экран. Повторный цикл включения экрана также подтверждён. Mute/unmute дали активный mute и уровень `0`, затем снятие mute и прежние `27`. Уже подключённый VPN остался подключённым после YouTube, звука и повторного запуска. |
| Быстрая громкость на установленном выпуске | Четыре плюса дали `27 → 28`, четыре минуса `28 → 26`, чередование `+ − + −` дало `26 → 27`. До HA/исполнителя дошли 1, 2 и 1 команда соответственно. Для остальных восьми запросов облако вернуло `UNKNOWN_ERROR`. Каждый исполненный шаг подтвердился один раз. В конце Android показал исходные `27`, звук включён. [Кандидат #402](https://github.com/decorum-guy/artem-control-center/pull/402) ожидает ревью и адресной установки. |
| Пульт iPhone | Четыре службы маршрута Samsung работали. Из Caddy через штатный Unix-сокет оболочка ответила 200, API без сессии — 401. Вход снаружи требует клиентский сертификат. Касание на телефоне владельца остаётся отдельной проверкой. |

**Кандидат YouTube.** [PR #403](https://github.com/decorum-guy/artem-control-center/pull/403), `22351b476ec210a857d461812cd6c848fe097f4c`. Штатная версия после включения экрана повторно запускает даже открытый YouTube и читает фокус один раз. Журнал сохранил общее `unconfirmed` без причины конкретной внутренней проверки. Кандидат сверяет включение подсветки и текущий пакет. На другом приложении отправляет одну команду и допускает запоздалое подтверждение фокуса. На Mac и Samsung прошли 16 адресных проверок с подставным ТВ и 18 на совмещённом исходнике с #402. Два отдельных запуска кандидата на Samsung с запрещёнными мутациями прочитали настоящий включённый экран и открытый YouTube за 1,28 и 1,64 с. Для приёмки после установки повторить человеческую фразу с погашенной подсветкой и запуск из другого приложения. Отдельно записать ответ колонки и подтверждение Android.

**Порядок наблюдений VPN на Windows.** В изолированной копии установленного исполнителя на Samsung воспроизведена гонка. В Python 3.12.10 `time.monotonic()` использует `GetTickCount64` с шагом 15,625 мс. Старый снимок `false` и отдельное новое подтверждение `true` могли получить одинаковую метку. Поздняя публикация старого снимка тогда затёрла новый результат. В #403 все метки наблюдений и проверки их возраста используют монотонный счётчик `QueryPerformanceCounter`. Регрессия задерживает старое чтение, подтверждает подключение, выпускает старое чтение и затем проверяет настоящий новый `false`. На рабочем телевизоре во время приёмки VPN оставался подключённым.

**Вспышки экрана панели.** В активном сеансе Windows с 00:03:36 по 00:13:36 регистратор наблюдал рабочий стол 600,16 с. Семь отдельных консольных окон выходили поверх kiosk Edge на 0,28–1,34 с. Размер окна — 1368 × 776 при экране 1920 × 1080. Сопоставление PID, WMI и действия задачи показало минутный запуск `python.exe auto_deploy.py reconcile` задачей `Artem Control Center Auto Deploy` в интерактивном сеансе. Скрипт на хосте совпал с #388, SHA-256 начинается с `96b0586fd54f`. В разовой изолированной задаче тот же скрипт через `pythonw.exe` завершил `reconcile` с кодом 0, в конфигурации был пустой список целей. Зарегистрированного выхода окна этой пробы поверх Edge не было. Исполнение настоящего обновления и его дочерних процессов этим опытом не проверялось. Штатная задача по-прежнему включена. Все три временные задачи и каталог наблюдения удалены. Диагностические журналы и содержимое экрана в GitHub не выгружались.

**Ещё требуют владельца.** После адресной установки — повтор голосового YouTube и серии на пульте Яндекса. Физический результат обеих команд звука и голосовой повтор ВПН приняты. Для отдельной проверки распознавания звука с микрофона использовать «Убери звук на ТВ» и «Верни звук на ТВ». На текущей системе остаются кнопка «Домой» на iPhone, пробуждение спящего ASUS (в этот раз health был online), запись с микрофона Samsung и два тихих сердечка на играющем треке с последующим голосовым «лайк везде» на свежем треке. За время проверки статус Станции сменился с playing на paused. Когда был открыт плеер, кнопки были недоступны. Версию музыки за владельца не выбирали.

## Закрытие выпуска на Samsung и HA · 03.12.2026

Samsung обслуживает `56d3ee0684ad7c9f7b7e7a4f4b1d124c7e8b5209`. Это общий выпуск от установленного #400. Дерево `42e07e70176c307949e58a671ecc11817679203b` совпало у кандидата `4b98776caae157fd0ee6536a8faac4c99e38336f` и коммита слияния в main. GitHub отмечает #388, #401, #402 и #403 как merged. Все шесть проверок прошли на обоих SHA. [Выпуск #404](https://github.com/decorum-guy/artem-control-center/pull/404) · [CI main](https://github.com/decorum-guy/artem-control-center/actions/runs/47070371159) · [проверки updater и браузера](https://github.com/decorum-guy/artem-control-center/actions/runs/47070371344) · [присутствие kiosk](https://github.com/decorum-guy/artem-control-center/actions/runs/47070371466) · [дерево процессов Edge](https://github.com/decorum-guy/artem-control-center/actions/runs/47070371223).

### Установленные компоненты

| Узел | Установка и независимая проверка |
| --- | --- |
| Samsung, автообновитель | Состояние `waiting/ci_not_green` сменилось на `deploying` в 12:12:48 МСК, затем на `deployed` в 12:17:02. Обслуживаемый SHA совпал с main, readiness 200, один Edge kiosk. Минутная задача включена, выполняется с ограниченными правами, последний код выхода 0. Файл worker имеет SHA-256 `2aa04178032f2cfbd201393e7f74197a0594ca230d538ab95b0c386e0dd771b9`. Ранее отдельно установленная защита квоты #388 вошла в исходник. |
| Samsung, TV Executor | Единый патч применён к `home-tv-control@a54629f9b0bebc4c9725ffb62c0744db002c6f45`. Установленный SHA-256 файла `35535b94bea936efe69d3325082fff72cf5b5e78328de530b8545c3661f643a4`. Проверены один слушающий экземпляр, `nativeHome`, `nativeVolumeSteps` и `nativeYoutubeLaunch`. |
| ha-vps, Home Assistant | После установки панели проверена копия конфигурации в том же образе HA, затем адресно обновлены файлы и перезапущен только `homeassistant`. HA 2026.11.2, `artem_native_devices` 0.1.2, YSH 1.1.3. SHA-256 `cloud.py` — `37ebe42e0e0edefb2f1c8fb2753db71bd4a6d06cb6edc43fea8d825f78cb00ff`, сохранённого `capability_custom.py` — `b6f9986c335ff80a730474038cb9ad170a0347af2c4a9909ae3112944f3f6579`. Worker #388 на VPS сохранил SHA-256 `96b0586fd54fb660d56c5be09955f72d81251334519eef027220a56bd73a497d`. |
| ha-vps, iCloud | Четыре файла провайдера и серверного пути совпали с головой #46 `d55b4531d072295ce6bba0ca3f0c5f81d94b4de0`. Git main бота — `d6011c04a26e6ab9782e422d5f97026581397bfd`. Работает прежний образ `2f63329ce220`, readiness 200, автодеплой бота выключен. Для этого слияния контейнер продолжал работать. Предыдущая живая проверка сохранности времени, часового пояса, уведомления и конфликта описана в разделе за 02.12. [PR бота](https://github.com/decorum-guy/AliceTG_Bot/pull/46) · [CI main бота](https://github.com/decorum-guy/AliceTG_Bot/actions/runs/47066452925) |

### Что показали устройства

| Проверка | Источник и результат |
| --- | --- |
| Вспышки | В интерактивном сеансе Samsung с 11:35:47 до 12:21:17 МСК наблюдали окна переднего плана. До переключения минутной задачи зафиксированы 15 выходов консоли `python.exe`. После переключения в 11:51:04 за 30 мин 13 с не было ни одной консоли поверх панели. В этот интервал вошла реальная установка с дочерними PowerShell. При штатном перезапуске Edge на 23 с был виден Happ, затем вернулся kiosk. Временная задача наблюдателя удалена. |
| YouTube | В авторизованной сессии отдельного пульта команда «Домой» вывела ТВ из YouTube. С погашенной подсветкой карточка Яндекса получила `ok`. HA увидел `accepted` через 0,768 с и `confirmed` через 3,811 с от единственного запроса. Независимое чтение Android показало включённую подсветку и точный пакет YouTube на переднем плане. При повторе из открытого приложения результат Яндекса снова `ok`, сроки 0,535 с и 3,338 с. Аудит Samsung содержал те же идентификаторы. |
| Громкость | Через API реальной карточки три серии по четыре нажатия с интервалом 75 мс дали 1, 2 и 2 вызова сервиса HA. Android показал 27 → 28, 28 → 26, 26 → 26. Все пять запросов подтвердились один раз. Для семи остальных Яндекс вернул `UNKNOWN_ERROR`. Для них нет соответствующего вызова сервиса HA. На тех же устройствах прямой вызов сервиса HA обработал 12/12 шагов шестью подтверждёнными командами с группировкой. Android показал 27 → 31 → 27 → 27. Узел отказа до вызова сервиса предстоит локализовать. [Открытая задача #405](https://github.com/decorum-guy/artem-control-center/issues/405) |
| VPN и mute | Поддерживаемое действие Happ на ТВ отключило активный VPN. Android и HA показали `false`. Одно включение через карточку дало `accepted` и поздний `confirmed` с одним ID, Android и HA показали `true`. После YouTube и mute/unmute состояние VPN осталось подтверждённым, повтор включения сохранил соединение. Android показал mute и уровень 0, затем unmute и прежние 27. Перед передачей ТВ возвращён к исходным состояниям экрана, звука и VPN. |
| iPhone и маршруты | Оболочка `/remote/` доступна через штатный relay, внешний вход требует клиентский сертификат, API без сессии вернул 401. На установленном origin отдельная тестовая сессия прочла статус и выполнила «Домой». Android подтвердил выход на домашний экран. После выхода тестовой сессии API снова дал 401. Работают Executor, Domain Origin, Domain Tunnel и PWA. В «Зале» сохранились четыре карточки и яркость панели. Пять ТВ-сценариев выключены, у каждого осталось одно архивное условие. В наблюдаемых сериях ни один из этих сценариев не сработал. |
| Остальная панель | В Chromium на обслуживаемой версии проверены 1280×720 и 720×1280, сетка 00:00–24:00, прокрутка, стрелки, «Сегодня» и открытие событий. Это проверка двух размеров окна. Доступность локальной диктовки подтверждена API. HA показывал яркость Samsung 100%. Сценарии музыки и «Полная мощность» активны, `ASUS ON` сохранён. ASUS был online. Станция была на паузе, запись в музыкальные библиотеки в этой проверке не выполнялась. |

На итоговом дереве прошли `npm run check` (включая 1562 Python-проверки, 540 тестов интерфейса и наборы updater 39 и 34), production build и проверка diff. На Mac и Samsung отдельно прошли 18 тестов HTTP/Executor и три теста полного маршрута со стендовым ТВ. Они охватывают запуск дольше 4,2 с, потерю ответа единственной мутации и позднее неподтверждение. Для YSH 1.1.3 прошли 12 тестов. При задержке более четырёх секунд шлюз принял позднее подтверждение с исходным ID. [Контракт и команды воспроизведения](ALICE_NATIVE_TV_ASUS.md#подтверждение-медленного-запуска-youtube).

### Очная приёмка и восстановление

Ранее владелец голосом подтвердил выключение ТВ и повтор уже подключённого VPN, а на телевизоре видел обе смены mute. Для точных фраз mute на прежней проверке использовался текстовый ввод. После #404 у владельца запрошены голосовой YouTube в трёх исходных состояниях, касание «Домой» на iPhone, серии громкости с экрана приложения, произнесённые «Убери звук на ТВ» и «Верни звук на ТВ». Остались пробуждение уже спящего ASUS до готовности backend, диктовка настоящим микрофоном Samsung и два тихих сердечка с последующим «лайк везде» на другом треке. Сценарий `ASUS ON` после успешного пробуждения удаляет владелец. [Список приёмки](ROADMAP.md#ожидает-владельца).

- Samsung хранит файлы, XML задач, конфигурацию и инструкцию `RESTORE.md` в `%LOCALAPPDATA%\ArtemControlCenter\release-backups\closeout-20261203`. Перед установкой создана копия рабочей SQLite через API резервного копирования. Проверка `integrity_check` вернула `ok`. Для отката запуска worker после окончания транзакции вернуть сохранённый worker #388 и действие задачи. Оставить актуальные историю и квоту в рабочей БД.
- Для отката HA в `~/homeassistant/backups/closeout-20261203` на `ha-vps` выполнить `python3 switch.py restore`, проверить конфигурацию и перезапустить только `homeassistant`. Скрипт проверяет контрольные суммы и восстанавливает только файлы компонента и `cloud.py`.
- Для отката панели после успешной установки выпустить обратное изменение runtime через штатный CI и updater, сохранив #400 и #388. Для Executor вернуть прежний `tv_executor.py` с SHA-256 `a79d44611bfbcf76a2dc157310a228f5ad4164171c1b14669d0128ff29a5df8e` в рабочую папку сохранённой задачи, запустить единственный `Home TV Executor`, проверить readback и слушатель. При откате всего комплекта порядок обратный установке — HA, панель, Executor. Конфигурация и сессии отдельного пульта iPhone сохраняются.

## Быстрая громкость и пауза ТВ · 03.12.2026

**Установленная основа** — #404, `56d3ee0684ad7c9f7b7e7a4f4b1d124c7e8b5209`. При входе Samsung обслуживал этот SHA, readiness 200, один kiosk и один TV Executor. На сервере HA 2026.11.2, YSH 1.1.3 и artem_native_devices 0.1.2. По завершении временной трассировки восстановлены исходные файлы по контрольным суммам, HA перезапущен, все четыре сущности доступны. Остальные установленные компоненты продолжают работать на прежних версиях.

**Громкость на настоящей карточке.** Запросы к API карточки выполнялись с Mac. Интервал быстрого темпа 75 мс, обычного — 1,8 с. Значения уровня получены чтением Android.

| Серия | Отправлено | Принято по WebSocket YSH | Сервис HA | Подтверждено Samsung | Ответы карточки | Громкость |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Обычная +−+− | 4 | 4 | 4 | 4 | 4 успеха | 27 → 27 |
| Быстрая ++++ | 4 | 2 | 2 | 2 | 2 успеха, 2 ошибки | 27 → 29 |
| Быстрая −−−− | 4 | 2 | 2 | 2 | 2 успеха, 2 ошибки | 29 → 27 |
| Быстрая +−+− | 4 | 2 | 2 | 2 | 2 успеха, 2 ошибки | 27 → 27 |

Все 16 внешних идентификаторов различны. Десять успешных прослежены от входящего кадра до одного подтверждённого исполнения и отправленного ответа. Для шести `UNKNOWN_ERROR` отсутствует уже первый входящий кадр. Промежуточных query, разрыва соединения и ошибки отправки в этих сериях не было. Доступные наблюдения ограничивают место отказа участком от API карточки до входа WebSocket в YSH. Внутренние журналы Яндекса и Yaha Cloud в исследовании отсутствовали. Касания на телефоне остаются очной проверкой. [Протокол #405](https://github.com/decorum-guy/artem-control-center/issues/405#issuecomment-7378623846)

**Стенд громкости.** Исправлен независимый барьер чтения. При удержании первого шага на 200 мс следующий шаг с промежуточным query приходил через 201,4 мс, в кандидате — меньше 1 мс. Проверены ограничение ёмкости, дедупликация между соединениями, конфликт шага при повторе ID, ошибки ответа и отправки, последовательность мутаций и фактическое значение при чтении. Ветка `codex/405-volume-delivery`, `ddb8158ab12e36c08531ed501734c636078ff171`. Для установки и отката нужен один файл `volume_cloud.py` на HA. [PR #407 и протокол с хешами](https://github.com/decorum-guy/artem-control-center/pull/407) · [CI](https://github.com/decorum-guy/artem-control-center/pull/407/checks)

**Пауза и продолжение.** Ветка `codex/native-tv-playback`, `267bd930235c8703ce4d629fb4f4fe23b355d6d0`. Штатная возможность `toggle/pause` использует отдельное наблюдение Android. Состояние питания по-прежнему определяется экраном. На настоящем Android TV API 30 разовый процесс выполнил четыре команды на публичном тестовом фильме. Независимый readback показал «пауза, пауза, воспроизведение, воспроизведение». Отправлено соответственно 1, 0, 1, 0 управляющих нажатий. Без плеера команда завершилась ошибкой и не отправила нажатия. Тестовый фильм закрыт, YouTube возвращён, экран погашен, уровень 27, mute=false, VPN подключён. Затем проверены 23 теста HTTP/Executor на Mac и Windows с подставным ТВ. На совместном дереве #407 и #408 прошли 60 тестов Panel Agent и облачного обработчика и 13 тестов в точной версии YSH 1.1.3. [PR #408, установка и откат](https://github.com/decorum-guy/artem-control-center/pull/408) · [CI](https://github.com/decorum-guy/artem-control-center/pull/408/checks)

**После ревью.** Адресно установить изменения по протоколам PR. На телефоне при работающем ролике сверить серии громкости с уровнем Android, проверить паузу и продолжение через карточку и произнести «Алиса, поставь телевизор на паузу» и «Алиса, сними телевизор с паузы». Открыть отдельный виджет-пульт iPhone и проверить «Домой». Его публичный API, сертификат, авторизация, relay и туннель сохраняются. Очные остатки предыдущего выпуска перечислены в ROADMAP.

## Ревью #407/#408 и позднее подтверждение mute · 03.12.2026

На проверенных головах #407 `ddb8158ab12e36c08531ed501734c636078ff171`, #408 `267bd930235c8703ce4d629fb4f4fe23b355d6d0` и прежней голове передачи `a74626edab651b87d02534f68657366ec6b97c26` GitHub подтвердил CI 6/6. Main остался `56d3ee0684ad`. Последующие изменения этой передачи затрагивают только документы.

**#407 — принят в своём scope.** Прочитаны исходники и протокол, в изолированном Python 3.12 выполнены 13 адресных сценариев из точного test_tv_volume_cloud.py. Чтения имеют отдельную ёмкость, absolute/mute сохраняют барьер после relative, обработка ошибок не отменяет соседа, квитанции исключают повтор. Само исправление не меняет лимит mute и не устраняет шесть недоставленных до WebSocket запросов. Источник живых измерений — отчёт исполнителя.

**#408 — небольшая проверка поддерживаемого действия требует исправления.** В накопительном патче `set_media_paused` общий ACTION_PLAY_PAUSE=512 разрешает отправить отдельную клавишу pause/play. В стандартном Android API 30 отдельные клавиши требуют ACTION_PAUSE=2 и ACTION_PLAY=4. На точном методе с подставным Android по этим правилам маска 512 и переход paused→play с 514 отправляют неподдерживаемую клавишу, затем дают unconfirmed. Минимальный фикс — требовать соответствующий отдельный бит до отправки; уже достигнутое состояние подтверждать без клавиши. Это стенд совместимости, не опровержение живой проверки YouTube. [Официальный Callback](https://android.googlesource.com/platform/prebuilts/fullsdk/sources/android-30/+/refs/heads/androidx-room-release/android/media/session/MediaSession.java) · [Диспетчер](https://android.googlesource.com/platform/prebuilts/fullsdk/sources/android-30/+/refs/heads/androidx-room-release/com/android/server/media/MediaShellCommand.java).

**Поздний mute — отдельный подтверждённый инцидент.** В [диагностике](https://github.com/decorum-guy/artem-control-center/pull/406#issuecomment-7380691235) HA выдал mute=false в 16:54:20.466 МСК, истечение ожидания записано в 16:54:24.478, confirmed пришёл в 16:54:24.705. Физический итог mute=false и уровень 27 подтверждены чтением. Точное распределение 4,239 с по стадиям неизвестно.

На gateway установленного SHA изолированно воспроизведено: искусственный результат через 4,239 с при timeout4 даёт unconfirmed и удалённый pending; при timeout5 локальное ожидание успевает. Это не облачная приёмка. Документация Яндекса устанавливает общий срок ответа 3 с; фактический дедлайн Yaha в эпизоде не измерен. Для медленных действий платформа допускает раннее принятие и отдельный callback фактического состояния. [Срок](https://yandex.ru/dev/dialogs/smart-home/doc/ru/start) · [Асинхронный контракт](https://yandex.ru/dev/dialogs/smart-home/doc/ru/reference/post-action).

В #408 pause/play используют тот же синхронный путь. Следующий кандидат должен сохранить одно исполнение и поздний результат mute/pause/play по существующему принципу квитанций YouTube; не скрывать ошибку общим slow и не ограничиваться увеличением timeout. [#409](https://github.com/decorum-guy/artem-control-center/issues/409) · [Задание](prompts/LOCAL_TV_LATE_CONFIRMATION_2026_12_03.md). Адресный откат и прежняя очная приёмка сохраняются.

## Кандидат #408 после ревью громкости и playback · 03.12.2026

Для повторного ревью опубликована ветка `codex/native-tv-playback` на `4e03d8ed22b4f4b72113227080d2b9a06c1eb2d2`. Она включает принятую голову #407 `ddb8158ab12e`. Установленный на Samsung SHA `56d3ee0684ad7c9f7b7e7a4f4b1d124c7e8b5209`, HA 2026.11.2, компонент 0.1.2 и YSH 1.1.3. Доступ использовали через `control-panel-pc` и `ha-vps`. [Совместный PR](https://github.com/decorum-guy/artem-control-center/pull/408) · [Протокол с файлами, хешами и откатом](https://github.com/decorum-guy/artem-control-center/blob/4e03d8ed22b4f4b72113227080d2b9a06c1eb2d2/docs/TV_NATIVE_PLAYBACK.md)

| Наблюдение | Результат |
| --- | --- |
| #404, API реальной карточки | Штатный запрос mute вошёл в HA в 19:15:43.483 МСК. Ошибка YSH в 19:15:47.491, подтверждение того же ID в 19:15:47.705. Из 4,222 с один вызов Android для клавиши занял 3,088 с. Обратная команда восстановила звук и уровень 30. |
| Совместный кандидат, сквозной стенд | YSH 1.1.3, HA, Panel Agent и настоящий HTTP Executor. При задержках Android 4,24/5,2 с все шесть mute/pause/play приняты за 4–9 мс и подтверждены за 4,315–5,271 с. Один ID, одна клавиша и один callback на каждую. Потеря ответа POST, поздняя ошибка, недоступное чтение, истечение, чужой ID и относительная громкость перед следующей мутацией покрыты тестами. |
| Совместный кандидат, физический Android | Разовый запуск на Samsung с независимым чтением сессии и звука. Принятие mute/unmute и play/pause за 0,217–0,355 с, подтверждение за 0,892–2,272 с. Три повтора уже достигнутой цели отправили ноль клавиш. Сохранены та же сессия на паузе, включённый экран, звук, уровень 30 и VPN. |
| iPhone и медленный YouTube | На рабочем origin пульта 200, без авторизации 401, отдельная авторизованная сессия увидела ТВ online, после выхода 401. Внешний HTTPS потребовал клиентский сертификат. Стенд сохранил отдельный VIEW и три сквозных сценария YouTube. Контакт с экраном самого iPhone ожидает владельца. |
| Выпуск | #408 предъявлен на ревью. Задачи, службы, HA-экспорт, публичный API телефона, сертификат и рабочий образ iCloud не переключались. Временный процесс диагностики ADB и процесс кандидата завершились. |

**Проверки головы.** Локально прошли `npm run check` (540 frontend и 1588 backend-тестов, runtime и updater), `build:production` с точным SHA, 71 адресный тест агента, 28 HTTP-тестов на каждой из двух ОС, три сквозных сценария медленного YouTube и 32 теста YSH. В профиле V3 из CI пройдены все 17 сценариев ТВ и пульта в Chromium. Первый запуск браузерного набора без флагов V3 не показал четыре виджета, требующие этого профиля. Автоматические результаты шести заданий для опубликованной головы доступны в [GitHub Checks](https://github.com/decorum-guy/artem-control-center/pull/408/checks) и [основном запуске Actions](https://github.com/decorum-guy/artem-control-center/actions/runs/47151482064).

**Дальше.** После решения о выпуске сверить исходные хеши, сохранить штатный файл Executor, пять файлов компонента HA и текущий блок экспорта. Установить Executor → Panel Agent → HA 0.2.1 и `custom_toggles.pause`. Для возврата к #404 восстановить блок и файлы HA, прежнюю панель, затем штатный Executor. После установки через API реальной карточки проверить корреляцию, время ответа и наблюдение Android. С владельцем проверить карточку и произнесённые «поставь телевизор на паузу», «сними телевизор с паузы», «убери звук на ТВ», «верни звук на ТВ» и касание отдельного пульта iPhone. Реальная речь и ответ Алисы на кандидате ещё не проверены.

#405 остаётся открытой по шести прежним отказам до WebSocket. Отдельно в плане остаются микрофон Samsung, пробуждение спящего ASUS до health (сценарий ASUS ON удаляет владелец после приёмки) и тихие сердечки/голосовой «лайк везде» на активном треке. Рабочие iCloud, календарь, яркость, музыка, полная мощность ASUS, скрытый updater и квота #388 сохраняются в установленном #404.

## Итог повторного ревью #408 и расположение лайков · 03.12.2026

Непосредственно сверены текущий main `56d3ee0684ad`, голова #408 `4e03d8ed22b4`, её история с #407 и шесть успешных проверок GitHub. Документационная голова #406 `4698a90c7bcf` до этой записи также имела 6/6; проверки последующего изменения документов оцениваются отдельно.

На точных исходниках подтверждены отдельные биты Android 2/4, отсутствие клавиши для неподдерживаемой смены и уже достигнутой цели, резервирование единственного исполнителя, проверка квитанции по ID/действию/boolean, только GET после неопределённого POST и удержание группы до терминального результата. Состояние mute/паузы приходит из наблюдения; accepted не подменяет confirmed. Сохранены барьер мутаций после relative из #407, отдельный VIEW телефона и согласованный порядок установки.

Независимые проверки ревью: 28 тестов настоящего локального HTTP handler с моделью Android; три дополнительные пробы отказа запуска worker, повтора ID при потерянном ответе и смены владельца сессии; 7 адресных pytest gateway/Panel Agent. В шести дополнительных моделях mute/pause/play с задержками 4,24/5,2 с принятие занимало 1–2 мс, терминальный результат приходил через 4,389–5,296 с. Для 5,2 с первоначальный POST возвращал неопределённый результат. Во всех случаях один POST, удержанный ID, отказ второй команды как busy, игнорирование постороннего ID и подтверждение через чтение. Эти измерения не относятся к облаку, настоящему HA или физическому ТВ.

**Вердикт — принять код #408 и перейти к решению о выпуске.** Дополнительная реализация прежних замечаний не требуется. #409 закрыта по разработке, но установленный #404 сохраняет прежний путь до обновления. #405 остаётся открытой. Протокол и прежний список физической приёмки действуют.

По вопросу владельца о двух лайках прочитаны [MusicPage](https://github.com/decorum-guy/artem-control-center/blob/56d3ee0684ad7c9f7b7e7a4f4b1d124c7e8b5209/apps/dashboard/src/features/music/MusicPage.tsx), [обзорный виджет](https://github.com/decorum-guy/artem-control-center/blob/56d3ee0684ad7c9f7b7e7a4f4b1d124c7e8b5209/apps/dashboard/src/features/overview/StationMiniWidget.tsx) и навигация. Две подписанные кнопки находятся на основной странице «Музыка», без условия V3 и без скрытия при отсутствии песни. Яндекс ставит лайк текущей записи Станции; YouTube ищет соответствующую запись. Это не рейтинг текущего видео Android TV. Нажатие ставит лайк, повтор не снимает его. В «Обзоре» оставлен прежний один лайк, а вложенная кнопка «Музыка» открывает выбор подборок. Возможная путаница между этими экранами — вывод из кода, не наблюдение текущего экрана владельца.

В этом раунде оркестратор изменил только документы #406. Слияние, штатная установка, переключение HA, отправка команд устройствам и изменения iCloud не выполнялись.

## Новое поручение: обзорное сердце, предварительная проверка и выпуск · 03.12.2026

Владелец подтвердил, что нашёл ручной лайк и проверил его работу. Попросил разделить обзорное сердце на две независимые половины и открыть из него компактное окно рядом с виджетом, с текущими оценками двух сервисов. Также поручил заранее проверять новую песню и запоминать сопоставление/оценки, чтобы открытие интерфейса и первое нажатие не начинали один поиск заново.

По исходникам #404 установлено: CurrentTrackLikes уже имеет ограниченный RAM-кэш, но запускает чтение от projection/GET; currentLikes.ts имеет состояние на mount; MusicSave при отсутствии своего saved повторяет поиск, уже выполненный read-path; результат post-write readback затем инвалидируется. Время каждого этапа на Samsung оркестратором не измерялось.

[Единое задание](prompts/LOCAL_MUSIC_LIKE_CACHE_AND_RELEASE_2026_12_03.md) предусматривает один серверный координатор и browser store, неблокирующую подготовку по новой песне, ограниченный отдельный SQLite-кэш, независимые сопоставление/оценку/ошибки, сохранение подтверждающего readback и защиты от гонок. Подтверждённое сердце обновляется по rating сразу; уточнение наличия YouTube-записи в музыкальной библиотеке остаётся отдельным результатом.

Поручение владельца включает полный CI, публикацию и установку музыки вместе с принятым #408. Повторного согласования этого scope не требуется. #405 сознательно отложена до завершения выпуска. Новые изменения пока только поставлены в работу, не объявлены реализованными.

## Лайки Mini 2, страница «Система» и Bluetooth Samsung · 03.12.2026

Кандидат `codex/overview-likes-release` объединяет основной выпуск #404, принятую голову #408 `4e03d8ed22b4` (включает #407) и документы #406 `fe188bad552b`. #405 отложен. Исходная версия Samsung — `56d3ee0684ad`, readiness 200. Результат установки фиксируется по обслуживаемой версии.

**Музыка.** Сердце Mini 2 открывает окно возле кнопки. Яндекс слева, YouTube справа. Обе поверхности используют общий источник состояния и одни ручные обработчики. Провайдер подтверждает каждую реальную запись независимым чтением. Проверка новой композиции использует существующий Glagol collector и сохраняет только последнюю ожидающую композицию каждого провайдера. Защита от неопределённой записи, выбор версии и голосовая обратная связь сохраняются. Новая необязательная БД `%LOCALAPPDATA%\ArtemControlCenter\music-likes.sqlite3` ограничена 1000 строками на провайдера. Срок оценки 45 секунд, ошибка 20 секунд, отсутствие совпадения и варианты 5 минут, проверка video ID 1 час, автоматическое совпадение 24 часа, явный выбор 7 суток. Проверка прав и аккаунта выполняется при записи.

На одинаковом стенде с задержкой 10 мс на вызов до изменения было 2 поиска YouTube, 2 проверки video ID, 4 чтения рейтинга и 4 чтения списка Яндекса. После изменения — 1, 1, 2 и 2 соответственно. Обе записи и вторичная проверка музыкальной библиотеки по одному разу. Два последовательных нажатия после открытия занимали 99 и 56 мс. Отдельный живой read-only замер на Samsung через штатные адаптеры дал 1563 мс на поиск YouTube, 1687 мс на проверку video ID, 703 мс на рейтинг и 328 мс на индекс Яндекса. Личное содержимое и диагностические снимки в Git не включены.

**Система.** Снимки рабочего Edge на Samsung 1920×1080 сделаны после прокрутки до конца и возврата точно на 50%. В viewport 1280×720 у контейнера ASUS было 495 px внутренней высоты при 990 px содержимого. Блоки питания выходили под управление панелью и нижние строки. При 720×1280 соотношение составляло 555 и 1110 px. Теперь высота узлов зависит от содержимого, колонки независимы. История восстановлений раскрывается отдельно. AVALAR Stage на Samsung возвращал healthy, публичная страница закрыта HTTP 403, проверка приложения на сервере прошла. В истории были краткие сбои и восстановления. Для одного перехода установлена причина. Процесс на 8787 запустился в 18:16:29 UTC. В 18:16:32 монитор объявил Stage и спальню offline до первой проверки, в 18:16:36 и 18:16:37 получил их реальные состояния. Теперь незавершённая первая проверка получает отдельную метку в диагностике. История открывает инцидент при наблюдаемом отказе и закрывает после восстановления. Для более ранних переходов история не содержит причины.

**Спальня и ресурсы Samsung.** В исходном состоянии Bluetooth был включён, драйвер Intel показывал OK, четыре сканирования по восемь секунд в SSH и интерактивной сессии дали ноль объявлений. Настроенное устройство известно Windows, прямое GATT-чтение зависло. `bthserv` в отдельном процессе занимал 16986 МиБ private bytes и 3513 МиБ рабочего набора на машине с 8108 МиБ ОЗУ. Проверка WinRT перед восстановлением показала ноль подключённых Classic/LE устройств. Штатная остановка зависла в STOP_PENDING, завершили только проверенный отдельный процесс службы. Служба и её ранее активная пользовательская зависимость вернулись в Running. Новый процесс занимал 4 МиБ private bytes и 15 МиБ рабочего набора. Свободно примерно 5,4 ГиБ, использование лимита commit снизилось с 88 до 32%. Старый Panel Agent самостоятельно снова увидел ленту. Состояние питания ленты не читается. Полное устранение накопления памяти в Windows требует повторного наблюдения через длительный интервал. В кандидате фоновое присутствие проверяет только объявления без подключения GATT, частота уменьшается до 2 минут при доступности и до 5 минут при последовательных пропусках. Команда по кнопке проверяет профиль устройства и отправляется один раз. После разового пропуска доступно последнее датированное наблюдение. Новые диагностические сообщения различают отсутствие сигнала, неподходящий профиль и неопределённую запись.

**Адресная подготовка.** На Samsung сохранены исходный `tv_executor.py`, настройки и XML единственной задачи в `%LOCALAPPDATA%\ArtemControlCenter\release-backups\likes-playback-20261203`. Кандидат Executor `710bce4cf98a…` проверен на отдельной копии и установлен до обновления панели. Рабочий Executor сообщил nativePlayback, nativeTargetReceipts и один listener. На ha-vps сохранены прежние пять файлов HA 0.1.2 и экспорт в `~/homeassistant/backups/likes-playback-20261203/previous.tar`. Подготовленный `ha-install.py` сравнивает хеши и проверяет, что в структуре экспорта меняется исключительно pause у ТВ. Обратная последовательность — HA (`python3 ha-install.py restore`, проверка конфигурации и перезапуск), панель (штатный откат к #404), Executor (сохранённый файл SHA-256 `35535b94bea9…` и та же задача). Отдельный пульт iPhone, квота #388, iCloud, маршруты сна и полная мощность ASUS в набор изменений не входят.

## Выпуск #410 · 03.12.2026

**Состав и проверки.** Интеграционный PR #410 на `18e0f1b2acc5888d7857a7243f6f48510212aed7` прошёл шесть обязательных проверок. Merge-коммит `22280cfcf1260e06e11457941333f4e009da095d` имеет то же Git-дерево `93af52b04875d10976d788a0e3229cde79d05d38`. На итоговом SHA в main также прошли все шесть проверок. В него вошли точные головы #406, #407 и #408. GitHub отметил все три PR как merged. Быстрые серии громкости #405 остались открытой отдельной задачей. [Выпуск](https://github.com/decorum-guy/artem-control-center/pull/410) · [CI кандидата](https://github.com/decorum-guy/artem-control-center/actions/runs/47178023950) · [CI main](https://github.com/decorum-guy/artem-control-center/actions/runs/47181504117)

**Стенд.** Полная локальная проверка прошла на голове PR, в том числе 541 тест интерфейса и 1 594 серверных теста. Production build подтвердил SHA. В адресном запуске V3 прошли 87 браузерных сценариев, два сценария отключённого скина пропущены по их условиям. Отдельно прошли 28 тестов патча TV Executor с HTTP-обработчиком. Тест первой проверки воспроизводит оба исхода. Успешная первая проверка ничего не добавляет в историю. Неудачная открывает инцидент, а последующее успешное чтение закрывает его. Для сценария лайков число запросов и время на стенде приведены в предыдущем разделе.

**Отклик Samsung.** В течение десяти минут замеры охватили 34 интервала до восстановления Bluetooth и 20 после. У Windows было 8 108 МиБ физической памяти. Служба `bthserv` выделила 16 986 МиБ частной памяти, из них 3 513 МиБ находились в оперативной памяти. Минимальный свободный остаток составил 142 МиБ. После восстановления медиана доступной ОЗУ выросла с 1 675 до 5 448 МиБ, медианная загрузка процессора снизилась с 23% до 13,5%. Через 24 минуты служба занимала 5 МиБ частной и 15 МиБ резидентной памяти. Первые переходы «Система → Обзор» в штатном Edge после 9, 14 и почти 30 минут простоя заняли 199, 266 и 209 мс. Повторные переходы заняли 135, 95 и 148 мс. Ввод выполнялся указателем Windows, появление страницы подтверждалось UI Automation. Многосекундная задержка в этих трёх замерах не повторилась. Длительное наблюдение за накоплением памяти потребует большего времени работы службы.

**Что установлено.** Минутный обновитель Samsung закончил в 22:31 МСК. В статусе установки `deployed`, локальный HTTP-сервер на 8787 обслуживает `22280cfcf1260e06e11457941333f4e009da095d`, readiness 200. На хосте по одному Edge kiosk и TV Executor. Задача обновителя запускает `pythonw.exe` с прежними правами и интервалом. SHA-256 worker `2aa04178032f2cfbd201393e7f74197a0594ca230d538ab95b0c386e0dd771b9`. Executor `710bce4cf98a42bf747ece1b33403e825fffe8439a228efd0cc6c7aabe7c5f96` объявил поддержку воспроизведения и подтверждений по ID. После этого на HA установлены пять файлов `artem_native_devices` 0.2.1 и `toggle.pause` существующего ТВ. Установленный SHA-256 файла экспорта `8721499c9a5defe6eb90b3a0f774659c6712b18f2db8e07d9394a3b366f15a95`. Проверка конфигурации прошла, перезапущен только контейнер Home Assistant. HA 2026.11.2, YSH 1.1.3, контрольная сумма ранее установленного `cloud.py` совпала. [Файлы HA и протокол отката](TV_NATIVE_PLAYBACK.md#адресная-установка-и-откат-после-ревью)

**«Система» на установленном Samsung.** В штатном окне Edge 1920×1080 выполнили прокрутку до конца, затем до 50% по диапазону Windows UI Automation. На снимках видны отдельные карточки ASUS и Home Assistant, оба блока питания и нижние настройки панели. Элементы управления остаются в своих карточках. В отдельном окне Edge на том же Samsung проверены области просмотра 1280×720 и 720×1280. Высота видимой части ASUS и её содержимого совпала в обоих случаях (495 и 555 CSS-пикселей). На старой версии высота содержимого была вдвое больше. Снимки штатного окна `system-final-middle.png`, `system-final-bottom.png` сохранены в локальном каталоге проверки.

При запуске в 19:31:16 UTC AVALAR Stage и спальня показали состояние первичной проверки. AVALAR перешёл в `healthy` через 6 с без записи об отказе. Внешний 403 соответствует закрытому сайту, проверка отрисовки успешна. Ранее старт до первого наблюдения создавал ложную пару «недоступен / восстановлен». Отдельно у ленты действительно не пришло первое BLE-объявление. Через 9 с следующий сигнал подтвердил доступность. Дальнейшее чтение обнаружило правильный контроллер, GATT-сервис и командную характеристику. Проверка не записывала данные в ленту. Физическое питание и цвет контроллер не сообщает.

**Музыка на устройстве.** В штатном kiosk открыто окно сердца Mini 2. В Edge на Samsung при обеих ориентациях окна касание 48×48 открывает его у кнопки, целиком в пределах экрана. На текущей записи Яндекс уже имел лайк, YouTube — без оценки. Нажатие Яндекса из «Обзора» за 64 мс вернуло `already_liked`. Кнопка YouTube произвела одну запись с ручным источником. Чтение оценки и музыкальной библиотеки подтвердило результат за 841 мс. Раздельное чтение аккаунтов и открытие «Музыки» подтвердили оба заполненных сердца. После проверки вернули исходную оценку только целевому видео YouTube. Ещё одно чтение подтвердило исходную пару, панель показала её через 12,4 с. У ручных действий не было запроса речи. Звук в комнате в этом тесте не записывался.

На Samsung два чтения проекции лайков заняли по 2 мс. Перед обновлением первое чтение занимало 324 мс, второе 4 мс. При первом чтении после установки YouTube ещё показывал временную недоступность и затем восстановился. Это длительности HTTP-ответов панели. Замеры отдельных запросов провайдеров и сравнение их количества приведены в предыдущем разделе. В отдельной БД кэша прошёл `quick_check`.

**Живые команды ТВ.** В настоящей карточке аккаунта Яндекса появились `mute` и `pause`. Mute и unmute прошли через принятие и подтверждение. Android подтвердил оба состояния и возврат звука на исходный уровень 30. В заключительной серии на той же сессии YouTube получили следующие результаты.

| Нажатие карточки | Ответ облака | Терминальный результат и отдельное чтение Android |
| --- | ---: | --- |
| Продолжить | 1,56 с | `confirmed`, видео играет |
| Продолжить повторно | 0,96 с | `confirmed`, видео продолжает играть |
| Пауза | 1,15 с | `confirmed`, видео на паузе |
| Пауза повторно | 1,43 с | `confirmed`, видео осталось на паузе |

Два первых запроса паузы получили `accepted`, через 10,4 с — `unconfirmed`, Android продолжал воспроизведение. Ещё один запрос продолжения вернул `INTERNAL_ERROR` без предшествующего принятия. В заключительной серии независимое чтение начиналось после терминального результата. Влияние параллельной диагностики на первые отказы не установлено. Исходные пауза, экран, звук и VPN восстановлены. [Отдельное наблюдение по воспроизведению #411](https://github.com/decorum-guy/artem-control-center/issues/411)

**Bluetooth и долгий простой.** На Samsung 940X3M установлены Windows 10 Pro 22H2 `19045.6456` и Intel Wireless Bluetooth `21.110.0.3` для Dual Band Wireless-AC 8265. В прежнем процессе службу `bthserv` обслуживал отдельный svchost. При зависании четыре сканирования не увидели ни одного объявления. После восстановления службы объявления и GATT снова доступны. Освобождение памяти наблюдалось сразу после восстановления службы, пока панель ещё работала на #404. Через 84 минуты у процесса было 5 МиБ частной и 16 МиБ резидентной памяти. После трёх новых проверок по BLE-объявлениям частная память изменилась с 4 716 до 4 828 КиБ. Три адресных чтения GATT подняли её до 5 404 КиБ, через 45 с осталось 5 200 КиБ. Команд в ленту не отправляли. Наблюдение не установило, где именно накопились прежние 16,6 ГиБ.

Microsoft описала похожее зависание приложения при утечке Bluetooth в сборке `19045.4842`. Установленная `19045.6456` вышла позднее. У Intel доступна финальная версия `22.200.0.2` для 8265. Подтверждения исправления именно наблюдавшегося сбоя этим драйвером не найдено. На Samsung Windows Update успешно проверил драйверы и не предложил Intel Bluetooth. Драйвер оставлен прежним. Документация Windows предупреждает, что начатое соединение GATT нельзя отменить. Поэтому частое открытие соединений увеличивало нагрузку и могло усугубить зависание. Изменённый в #410 монитор использует объявление для проверки наличия ленты, а профиль открывает при команде. Десять адресных тестов BLE прошли, включая запрет фонового открытия GATT. [Жизненный цикл GATT в Windows](https://learn.microsoft.com/en-us/windows/apps/develop/devices-sensors/gatt-client) [Microsoft KB5041582](https://support.microsoft.com/en-us/servicing/os/windows-10/2024/08/august-29-2024-kb5041582-os-build-19045-4842-preview) · [Microsoft KB5066791](https://support.microsoft.com/en-us/servicing/os/windows-10/2025/10/october-14-2025-kb5066791-os-builds-19044-6456-and-19045-6456) · [Intel 8265](https://www.intel.com/content/www/us/en/download/774186/intel-wireless-bluetooth-drivers-for-intel-dual-band-wireless-ac-8260-and-intel-dual-band-wireless-ac-8265.html)

С 03.12 22:50:42 МСК работает один временный сборщик счётчиков `pythonw.exe` с пониженным приоритетом. Каждые пять минут он записывает в `%LOCALAPPDATA%\ArtemControlCenter\diagnostics\ble-memory-20261203\bthserv-24h.csv` время, PID, private/resident, число дескрипторов службы и свободную память Windows. Первые строки проверены. Последняя проба запланирована на 04.12 22:50:42 МСК, затем процесс выйдет. Сборщик не выполняет запросы Bluetooth или перезапуски. При досрочной остановке проверить путь `diagnostics\ble-memory-20261203\observe.py` в командной строке процесса. Длительная динамика пока остаётся открытой. [Наблюдение #412](https://github.com/decorum-guy/artem-control-center/issues/412)

**Остальные маршруты и очная приёмка.** У отдельного пульта iPhone открылась страница, закрытый статус вернул 401, тестовая сессия прочла статус, после выхода снова получила 401. На установленном выпуске доступны редактирование календаря и нативные напоминания, ASUS отвечает, включены оба блока питания и полная мощность, яркость Samsung 100%, Android и HA видят подключённый VPN. В этом выпуске бот и iCloud не переустанавливались.

Для очной проверки на играющем видео произнести «Алиса, поставь телевизор на паузу», затем «Алиса, сними телевизор с паузы», проверить физическую картинку и ответ. Касанием «Домой» на отдельном iPhone-пульте проверить телефон, затем голосом открыть YouTube. На новой песне Mini 2 произнести «лайк везде» и услышать результат для каждого сервиса. В форме напоминания Samsung записать и остановить диктовку через настоящий микрофон. Когда ASUS уже спит, проверить голосовое пробуждение с последующим появлением health. Старый сценарий ASUS удаляет владелец после успешного пробуждения. [Протокол устройств](ALICE_NATIVE_TV_ASUS.md)

**Откат.** На ha-vps из `~/homeassistant/backups/likes-playback-20261203` выполнить `python3 ha-install.py restore`, проверить конфигурацию и перезапустить Home Assistant. Затем выпустить через PR обратное изменение runtime до состояния #404 `56d3ee0684ad7c9f7b7e7a4f4b1d124c7e8b5209`, сохранив последующие независимые изменения. После зелёного CI штатный обновитель устанавливает этот новый коммит main. Проверить его обслуживаемый SHA и readiness. На Samsung восстановить только `tv_executor.py` с SHA-256 `35535b94bea936efe69d3325082fff72cf5b5e78328de530b8545c3661f643a4` из сохранённого каталога `release-backups\likes-playback-20261203`, перезапустить его единственную задачу. Сверить обслуживаемый SHA, readiness, listener, TV readback и доступ отдельного пульта. Откат не требует изменения квоты #388, iCloud или пользовательского кэша музыки. [Протокол установки и отката](TV_NATIVE_PLAYBACK.md#адресная-установка-и-откат-после-ревью)
