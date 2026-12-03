# Звук и воспроизведение на карточке «Телевизор»

У существующего `media_player.artem_native_tv` экран управляется через on/off, звук через `toggle.mute`, а текущее видео через `toggle.pause`. Для паузы значение `true` останавливает воспроизведение, `false` возобновляет. Фразы для очной приёмки — «Алиса, поставь телевизор на паузу» и «Алиса, сними телевизор с паузы». [Контракт Яндекса](https://yandex.ru/dev/dialogs/smart-home/doc/ru/concepts/toggle-instance)

## Что меняется в #408

HA передаёт желаемое состояние и ID. Panel Agent проверяет права и свежесть и передаёт запрос приватному HTTP-серверу Executor. До принятия Executor захватывает общую блокировку ТВ, проверяет идентичность устройства и читает звук или текущую сессию. Уже достигнутая цель сразу получает `confirmed` и обходится без клавиши. Для паузы требуется бит Android `ACTION_PAUSE=2`, для воспроизведения — `ACTION_PLAY=4`. Маска с одним `ACTION_PLAY_PAUSE=512` не разрешает ни одну из этих двух клавиш. [MediaSession API 30](https://android.googlesource.com/platform/prebuilts/fullsdk/sources/android-30/+/refs/heads/androidx-room-release/android/media/session/MediaSession.java) · [Диспетчер Android](https://android.googlesource.com/platform/prebuilts/fullsdk/sources/android-30/+/refs/heads/androidx-room-release/com/android/server/media/MediaShellCommand.java)

Для изменяемой цели Executor возвращает `accepted` после запуска единственного исполнителя под той же блокировкой. Право исполнять истекает, если предварительная проверка заняла секунду. Ожидание принятия в HA — до 1,65 с. После принятия отдельный запрос состояния возвращает последнее наблюдение телевизора. Физический результат приходит после нового чтения `STREAM_MUSIC` либо состояния того же плеера (package, tag, user, PID и UID). HA сохраняет результат команды в `mute_command_outcome` или `playback_command_outcome` и отправляет изменение наблюдаемого состояния в Яндекс. Внешний бюджет платформы — три секунды на весь запрос, включая сеть. [Требования Яндекса](https://yandex.ru/dev/dialogs/smart-home/doc/ru/start) · [Принятие и callback](https://yandex.ru/dev/dialogs/smart-home/doc/ru/reference/post-action)

При потере ответа Panel Agent читает только `GET /v1/tv/receipts/<id>` с локальным bearer. Квитанция должна совпасть по ID, действию и целевому boolean. Во время проверки она имеет состояние `checking`, во время исполнения — `running`. На одну мутацию приходится одна отправка клавиши. Executor ограничивает наблюдение после dispatch десятью секундами плюс срок одного чтения. Агент ждёт квитанцию до 32 с, HA освобождает группу через 38 с при утрате терминального события. Недоступный readback оставляет результат `unconfirmed`. Протокол сохраняет до 128 последних целевых квитанций и помнит 256 последних ID общих нативных операций. Телефон использует прежние команды, авторизацию, VIEW и relay.

## Живые измерения 03.12.2026

**Установленный #404, реальный API карточки Яндекса.** В исходном инциденте ответ того же ID пришёл в HA через 4,239 с. При повторном замере с включением mute команда вошла в HA в 19:15:43.483 МСК, YSH сообщил об ошибке в 19:15:47.491, HA получил `confirmed` в 19:15:47.705. Независимое чтение Android вернуло mute=true. Аудит Panel Agent на часах Samsung записал результат в 19:15:47.114. Обратная команда восстановила звук и громкость 30. Бюджет конкретного запроса Yaha и односторонняя задержка сети отдельно не измерены. [Исходный инцидент](https://github.com/decorum-guy/artem-control-center/issues/409)

| Действие #404 | ADB transport / проверка платы | Первое чтение звука | Отправка клавиши | Чтение результата | HA от команды до результата | Внешний API карточки |
| --- | --- | --- | --- | --- | --- | --- |
| Выключить звук | 18 / 114 мс | 169 мс | 3088 мс | 284 мс | 4,222 с | 4,575 с, INTERNAL_ERROR |
| Вернуть звук | 16 / 86 мс | 478 мс | 1318 мс | 125 мс | 2,387 с | 3,004 с, OK |

ADB измерен по времени жизни дочерних процессов штатного Executor на Samsung. В каждом действии была одна команда `KEYCODE_VOLUME_MUTE`. В обратном направлении аудит Samsung записал завершение в 19:16:00.079, HA получил его в 19:16:00.552. Отметки разных хостов приведены по их собственным часам.

**Кандидат, тот же физический Android.** Разовый процесс на Samsung загружал новый Executor в память, проверял устройство, исполнял одну операцию и отдельно читал Android. Штатный сервис продолжал работать. Изначально в YouTube был на паузе текущий плеер.

| Команда | Принятие Executor | Терминальная квитанция от начала запроса | Клавиш | Независимое наблюдение |
| --- | --- | --- | --- | --- |
| Выключить звук | 0,217 с | 2,272 с | 1 | muted=true |
| Продолжить | 0,225 с | 0,892 с | 1 | тот же плеер, playing |
| Пауза | 0,355 с | 1,385 с | 1 | тот же плеер, paused |
| Вернуть звук | 0,243 с | 1,694 с | 1 | muted=false, громкость 30 |

Повтор «выключить звук», повтор воспроизведения и повтор паузы сразу подтвердились за 0,200–0,545 с, каждый с нулём клавиш. В конце Android подтвердил исходную сессию на паузе, включённый экран, звук и подключённый VPN. Карточка и голос владельца на новом коде требуют установки после ревью.

## Стенд и воспроизведение

Стенд запускает обработчик YSH 1.1.3, HA и его сервисы, Panel Agent, настоящий HTTP handler Executor и модель Android. Для mute, паузы и продолжения искусственная задержка чтения составляла 4,24 и 5,2 с. Шесть операций приняли за 4–9 мс. Терминальный результат поступил за 4,315–4,351 и 5,256–5,271 с соответственно. В каждой последовательности было одно нажатие, одна квитанция и один исходящий callback изменения состояния. Для 5,2 с ответ HTTP POST обрывался уже после резервирования. Также проверены пропавший readback, освобождение по сроку, опоздавший ID во время следующей команды, busy/offline/blocked/no-media/unsupported, маски 512/514/516/6 и порядок относительной громкости перед абсолютной, mute, pause и play. Шесть реальных облачных отказов до локального WebSocket остаются отдельным инцидентом. [#405](https://github.com/decorum-guy/artem-control-center/issues/405) · [Протокол #407](TV_VOLUME_DELIVERY.md)

1. В отдельной копии основы Executor применить `integration-patches/home-tv-control/native-actions.patch`. Запустить `python integration-patches/home-tv-control/test_native_executor.py <путь-к-tv_executor.py>`. На Mac и Windows выполнено по 28 тестов.
2. В отдельном окружении разработчика YSH 1.1.3 применить штатные для #404 патчи 1.1.3 из `integration-patches/yandex-smart-home`. Подключить `custom_components/artem_native_devices` из кандидата. Установить зависимости тестов YSH и Panel Agent в стендовое окружение. В этом прогоне HA на стенде был 2026.9.0b4, в эксплуатации — 2026.11.2.
3. Скопировать `integration-patches/home-assistant/tests/ysh_{native_actions,target_receipts}.py` в `tests/test_artem_{native_actions,target_receipts}.py` стенда и пример экспорта в `tests/artem-native-yandex.yaml`. Задать абсолютные `ARTEM_REPO` (этот репозиторий), `ARTEM_TEST_EXECUTOR` (патченный файл) и `PYTHONPATH=$ARTEM_REPO/apps/panel-agent/src`. Из YSH выполнить `python -m pytest -q tests/test_artem_native_actions.py tests/test_artem_target_receipts.py tests/test_cloud.py`.
4. В панели выполнить `node scripts/python.mjs -m pytest apps/panel-agent/tests/test_alice_native_devices.py apps/panel-agent/tests/test_tv_api.py apps/panel-agent/tests/test_tv_volume_cloud.py` и `npm run check`. Маршрут iPhone проверяется также сценарием `tests/e2e/tv-remote.spec.ts`.

## Адресная установка и откат после ревью

1. На Samsung сохранить файл `tv_executor.py` действующей задачи и его хеш. Применить накопительный патч к чистому `home-tv-control@a54629f9b0bebc4c9725ffb62c0744db002c6f45` в отдельной копии, сверить сумму и выполнить HTTP-тесты. Переключить единственный штатный Executor. Проверить чтением `controls.nativePlayback`, `controls.nativeTargetReceipts` и состояние ТВ.
2. Выпустить объединённую панель штатным updater и проверить обслуживаемый SHA, readiness, соединение HA и публикацию `target_receipts_supported`. Старый HA продолжает использовать синхронный mute. Новый HA запрашивает квитанции только после объявления поддержки Panel Agent и Executor. Старая сторона продолжает принимать прежние запросы без поля `receipt`.
3. На HA сохранить пять файлов ниже и отдельную копию действующего блока экспорта. Установить их совместно, добавить только `custom_toggles.pause` существующему телевизору по `integration-patches/home-assistant/native-devices-yandex.example.yaml`. Сверить установленный YSH 1.1.3 и его `cloud.py` (`37ebe42e0e0edefb2f1c8fb2753db71bd4a6d06cb6edc43fea8d825f78cb00ff`), проверить конфигурацию, перезапустить HA, обновить устройства. Проверить реальный API карточки, сообщения о завершении, Android и отдельный пульт iPhone.
4. Для возврата к #404 восстановить предыдущий блок экспорта и пять файлов HA, проверить конфигурацию и перечитать её. Вернуть предыдущую панель по штатной процедуре отката, затем восстановить исходный файл Executor и перезапустить его единственную задачу. Сверить исходные хеши, readiness, экран, звук, VPN, авторизацию и открытие ссылки через iPhone. Настройки и задачи минутного updater, туннели, сертификаты и iCloud не входят в эти замены.

SHA-256 установленных файлов проверены на Samsung и HA. Для файлов HA указан путь относительно `/config/custom_components/artem_native_devices/`.

| Файл | Установлен #404 / HA 0.1.2 | Совместный кандидат / HA 0.2.1 |
| --- | --- | --- |
| `tv_executor.py` | `35535b94bea936efe69d3325082fff72cf5b5e78328de530b8545c3661f643a4` | `710bce4cf98a42bf747ece1b33403e825fffe8439a228efd0cc6c7aabe7c5f96` |
| `__init__.py` | `ba84390d6a4986d845771ab8c84fe412a3b445af6e458b0a55dc1b12e3ef257b` | `897699c19c503662acebfb659df7c5000703f4eb0133447f9ffdec7e37d9cf47` |
| `manifest.json` | `85d63c2281938ca3d506741193bc10b563477b6533dd5a77e0fb8cc37fe965bc` | `3e779ce49b0defbfd3b7e38f8fc874ff838291563e8b3b8861d4fbeca6ff1c4c` |
| `media_player.py` | `858c131298e2511eb7f1c09cc3bb09dae20d8c13e6f410d768a39f77be9c68c2` | `a8def72fee021241f067ac77b12e44e583e3a68e5d7e12c1ac7884fe7016f1b9` |
| `native_gateway.py` | `e12ccfbc9a57af625177254a92f7385ebba48074deeb81f41363a58b9faa3e5f` | `88ddc431bb838a3726e2f2952b8b7dac16a83b253be70f898b44ae0ebfea0f93` |
| `volume_cloud.py` | `4e6b2a27ceded271c1b604fd9a9648cb7c568c6c21b05d06bfbcf9a439e45739` | `594a8eab7fa54c583c2cbb66f3c5aeabdd39e562d389964ac353af369ae2e89b` |
