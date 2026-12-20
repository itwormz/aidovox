# AidoVox

[English](README.md)

<img src="src/aidovox/web/static/aidovox.svg" alt="Логотип AidoVox" width="96">

[![Tests](https://github.com/itwormz/aidovox/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/itwormz/aidovox/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/itwormz/aidovox)](https://github.com/itwormz/aidovox/releases)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-2ea44f)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Docker image](https://img.shields.io/badge/docker-ghcr.io%2Fitwormz%2Faidovox-2496ED?logo=docker&logoColor=white)](https://github.com/itwormz/aidovox/pkgs/container/aidovox)

AidoVox — голосовой помощник для исходящих звонков, который вы запускаете
на своём компьютере или сервере. Задайте цель, проверьте план звонка
и сведения, которые помощник может сообщить, затем запустите звонок.
Во время разговора можно дать подсказку, поставить звонок на паузу,
продолжить или завершить его.

> 🚧 **Предварительная версия.** Реализованы текстовая симуляция и голосовой
> контур на базе Asterisk AudioSocket. Исходящий звонок через Telnyx уже проверен.
> Попытки, запускаемые по расписанию, ещё предстоит связать с результатами реальных
> звонков. Установку с нуля на macOS, Linux с CUDA и WSL2 ещё предстоит проверить.

## ✨ Возможности

- 📝 **Сценарий звонка**: кому звонить, чего добиться, что можно сообщить и пообещать.
- ✅ **Проверка перед звонком**: вы видите итоговый план и подтверждаете каждый звонок.
- 🎙️ **Живой разговор**: распознавание речи, ответ модели и синтез голоса в реальном времени.
- 🕹️ **Управление на ходу**: подсказка, пауза, продолжение и завершение звонка.
- 🔒 **Ваши данные у вас**: учётные записи, ключи и записи остаются на вашем сервере.
- 🤖 **Работа через AI-агента**: Claude Code, Codex и другие MCP-клиенты готовят звонок за вас.

## 🚀 Быстрый старт: Docker Compose

Скачайте [`compose.yaml`](compose.yaml) и запустите:

```sh
curl -fsSLO https://raw.githubusercontent.com/itwormz/aidovox/main/compose.yaml
docker compose up -d
docker compose logs core
```

<details>
<summary>Что внутри <code>compose.yaml</code></summary>

```yaml
services:
  core:
    image: ghcr.io/itwormz/aidovox:${AIDOVOX_TAG:-latest}
    environment:
      AIDOVOX_DATA_DIR: /data
      AIDOVOX_WEB_BIND: 0.0.0.0
      AIDOVOX_WEB_PORT: 8000
      AIDOVOX_DEPLOYMENT_PROFILE: cpu-compose
      AIDOVOX_RUNTIME_ENABLED: "true"
      AIDOVOX_AMI_HOST: asterisk
      AIDOVOX_ASTERISK_CONFIG_DIR: /asterisk-config
      AIDOVOX_TRUST_LOOPBACK_PUBLISH: "true"
    ports:
      - "127.0.0.1:${AIDOVOX_HOST_PORT:-8000}:8000"
    volumes:
      - aidovox-data:/data
      - aidovox-asterisk-config:/asterisk-config
    restart: unless-stopped
  asterisk:
    image: ghcr.io/itwormz/aidovox-asterisk:${AIDOVOX_TAG:-latest}
    command: ["/usr/local/bin/managed-asterisk"]
    depends_on: [core]
    volumes:
      - aidovox-asterisk-config:/asterisk-config:ro
    restart: unless-stopped

volumes:
  aidovox-data:
    name: aidovox-data
  aidovox-asterisk-config:
    name: aidovox-asterisk-config
```

</details>

Откройте <http://127.0.0.1:8000> и создайте первого администратора: логин,
пароль и одноразовый токен из `docker compose logs core`. Оставьте порт
привязанным к loopback, как в примере. К удалённому серверу подключайтесь
через SSH-туннель к этому порту. [Сетевой доступ](docs/architecture/network-exposure.md)

### 🏷️ Теги образов

| Тег | Что это |
| --- | --- |
| `latest` | Последний стабильный релиз из `main` |
| `0.0.1` | Конкретный релиз (тег `v0.0.1`) |
| `latest-dev` | Последняя сборка ветки `dev` |
| `dev-<commit>` | Конкретная сборка ветки `dev` |

Ядро и Asterisk публикуются с одинаковыми тегами для amd64 и arm64. Что
изменилось в версиях — в [CHANGELOG.md](CHANGELOG.md). Чтобы закрепить версию,
задайте `AIDOVOX_TAG=0.0.1` в окружении или в файле `.env` рядом с `compose.yaml`.

### 🔄 Обновление

1. **Сделайте резервную копию.** Новая версия при первом старте обновляет схему базы,
   и вернуться на прежнюю версию можно только с копией, сделанной до обновления:

   ```sh
   read -rs AIDOVOX_BACKUP_PASSWORD && export AIDOVOX_BACKUP_PASSWORD
   docker compose exec -T -e AIDOVOX_BACKUP_PASSWORD core aidovox backup > before-update.avbk
   ```

   То же можно сделать в интерфейсе. [Резервные копии](#-данные-и-резервные-копии)

2. **Обновите `compose.yaml`**, если не правили его сами: файл может меняться между
   релизами. Свои настройки держите в `.env` рядом с ним.

   ```sh
   curl -fsSLO https://raw.githubusercontent.com/itwormz/aidovox/main/compose.yaml
   ```

3. **Скачайте и запустите новую версию:**

   ```sh
   docker compose pull
   docker compose up -d
   docker compose exec core aidovox --version
   ```

   Версия видна и в «Настройки → О программе». Старые образы можно удалить:
   `docker image prune`.

Данные лежат в томе `aidovox-data` и переживают обновление и пересоздание
контейнеров. Обновлять стоит между звонками: перезапуск обрывает идущий разговор.

<details>
<summary>↩️ Откат на прежнюю версию</summary>

Прежняя версия не запустится на базе, которую обновила более новая: в
`docker compose logs core` будет сообщение об этом. Закрепите прежний тег и
восстановите копию, сделанную до обновления:

```sh
echo AIDOVOX_TAG=0.0.1 >> .env
docker compose pull
docker compose stop core
docker compose run --rm -T -e AIDOVOX_BACKUP_PASSWORD core aidovox restore < before-update.avbk
docker compose up -d
```

Копия применяется при старте; данные, которые были до восстановления, остаются в
`/data/restore-previous`.

</details>

## 🧭 Первая настройка

После создания администратора откроется **Настройки → Быстрая настройка**.
Любой шаг можно пропустить и вернуться позже.

1. 🧠 Введите один ключ OpenRouter для запросов к моделям. Проверьте три ID и голос,
   затем подтвердите три потенциально платных теста. После успешных ответов
   приложение заменит и активирует все три профиля. Для встроенного голоса
   загружать образец речи не требуется.
2. ☎️ Введите ключ Telnyx, выберите активный номер Telnyx или подтверждённый
   Caller ID и включённый исходящий профиль. Если их нет, сначала подготовьте
   аккаунт у провайдера. Проверьте доступ к нужным направлениям и лимиты расходов.
   Обновите план после изменения выбора и нажмите **Применить**.
   Для каждой установки и номера создаётся отдельное SIP-подключение.
   Повторное применение к тому же номеру обновляет пароль этого подключения.
   [Настройка Telnyx](docs/integrations/telnyx.md)
3. 💬 Укажите язык новых звонков, первую фразу и базовый промпт.
4. 🩺 Проверьте модели, голос, регистрацию SIP и AudioSocket. В Compose смена
   линии может занять несколько секунд. При необходимости обновите статус.

### 🎛️ Рекомендуемые модели

AidoVox распознаёт речь собеседника (STT), формирует ответ (LLM) и озвучивает
его (TTS). Быстрая настройка подключает все три профиля через OpenRouter.
Каждый профиль можно настроить отдельно в разделе **Настройки → Модели**.

| Профиль | ID модели | Голос (TTS) |
| --- | --- | --- |
| STT · Whisper Large V3 | `openai/whisper-large-v3` | Оставьте пустым |
| LLM · GPT-4o mini | `openai/gpt-4o-mini` | Оставьте пустым |
| TTS · Eleven Flash v2.5 | `elevenlabs/eleven-flash-v2.5` | `george` |

Для ручной настройки выберите в профиле источник **Внешний endpoint**,
адаптер `openai_compatible`, Base URL `https://openrouter.ai/api/v1` и тайм-аут
`60`. Введите ID модели и ключ OpenRouter, затем нажмите **Сохранить**,
**Проверить** и **Активировать**. Проверка может тарифицироваться OpenRouter.
[Настройка и проверка OpenRouter](docs/integrations/openrouter.md)

## 📞 Звонки

В разделе **Звонки** доступны предстоящие задачи, черновики и история. Создайте
звонок с нуля или на основе сохранённого сценария: укажите адресата, цель,
номер в формате E.164 и исходящую линию. Сохраните сценарий и выполните проверку.
На экране проверки отметьте просмотр версии, нажмите **Позвонить** и подтвердите
получателя и стоимость по тарифам провайдера. Набор можно отменить, после ответа
доступны пауза, подсказки и завершение. Для повтора нужна новая проверка.
Текстовая симуляция не набирает номер.

- 🗣️ **Помощник.** В **Настройки → Помощник** задаются базовый промпт, приветствия
  и шаблоны инструкций. Пустое приветствие сценария наследуется из общих настроек,
  своё произносится дословно. Обе заметки из «Памяти сценария» видит модель,
  поэтому не помещайте туда секреты: фильтр точных совпадений не защищает от пересказа.
- 🔁 **Изменения инструкций.** Изменение общих инструкций требует новой проверки
  сценария. Текущий разговор сохраняет прежние инструкции. Пока выбранный сценарий
  не пройдёт повторную проверку, голосовой сервер отклоняет новые подключения.
- ☎️ **Линии.** В **Настройки → Телефония** можно сохранить несколько SIP-линий,
  включая настроенные через Telnyx, и выбрать основную. Asterisk использует одну
  активную линию. После переключения проверьте регистрацию.
  [Настройка SIP](docs/integrations/generic-sip.md)
- ⏱️ **Ограничения.** Длительность разговора ограничена меньшим из двух значений:
  из сценария и из настроек сервера (по умолчанию 300 секунд). Денежные лимиты
  сценария не останавливают тарификацию, поэтому настройте ограничения у провайдеров.
- 🎧 **Записи.** **Настройки → Хранение** задаёт отдельные правила для аудио
  и расшифровок, по умолчанию оба хранятся семь дней. Аудио пишется, только если
  при применении сценария вы подтвердили согласие собеседника. В расшифровке
  по умолчанию скрываются распознанные номера телефонов и почта. В **Звонки → История**
  запись можно прослушать, скачать как стерео WAV или удалить.
- 🔬 **Отладка.** **Диагностика → Отладка звонка** показывает интервалы STT, LLM
  и TTS, время до первого аудиокадра и последний запрос модели.

В Compose адрес AudioSocket для Asterisk по умолчанию — `core:9092`. Для отдельной
АТС задайте доступный ей хост в `AIDOVOX_AUDIOSOCKET_HOST` и примените
сгенерированные настройки PJSIP на АТС.

## 💾 Данные и резервные копии

Всё состояние AidoVox хранится в одном каталоге `/data`. В Compose это том
`aidovox-data`, при запуске из исходников — `.local/instance/`.

| Путь | Что там |
| --- | --- |
| `aidovox.sqlite3` | Учётные записи, сценарии, люди и данные, настройки, история звонков, ключи агентов |
| `secrets/` | Ключи провайдеров, SIP-пароли и доступ к Asterisk |
| `artifacts/` | Записи и расшифровки звонков, голосовые файлы |

Том `aidovox-asterisk-config` сохранять не нужно: приложение генерирует его заново.

**📤 Резервная копия из интерфейса.** «Настройки → Хранение → Резервная копия»:
задайте пароль и скачайте один файл `.avbk` со всеми данными. Он зашифрован
(AES-256-GCM, ключ из пароля через scrypt); без пароля его не открыть, пароль
нигде не сохраняется. Приложение при этом продолжает работать.

**📥 Восстановление** там же: выберите файл и введите пароль. AidoVox проверит
копию и подготовит её, а кнопка «Перезапустить и восстановить» перезапустит ядро
и заменит данные при старте. Прежние данные остаются в `/data/restore-previous`
до следующего восстановления. Во время звонка восстановление недоступно.

**⌨️ Из командной строки** — для расписаний и скриптов:

```sh
read -rs AIDOVOX_BACKUP_PASSWORD && export AIDOVOX_BACKUP_PASSWORD
docker compose exec -T -e AIDOVOX_BACKUP_PASSWORD core aidovox backup > aidovox.avbk

docker compose exec -T -e AIDOVOX_BACKUP_PASSWORD core aidovox restore < aidovox.avbk
docker compose restart core   # копия применяется при старте
```

Без переменной `AIDOVOX_BACKUP_PASSWORD` команда спросит пароль в терминале.

<details>
<summary>🕒 Копия по расписанию</summary>

Пароль хранится в файле, доступном только вам, копии старше двух недель удаляются.
Строка для `crontab -e`, каталог `/opt/aidovox` замените своим:

```sh
0 3 * * * cd /opt/aidovox && mkdir -p backups && umask 077 && AIDOVOX_BACKUP_PASSWORD="$(cat ~/.aidovox-backup-password)" docker compose exec -T -e AIDOVOX_BACKUP_PASSWORD core aidovox backup > backups/aidovox-$(date +\%F).avbk && find backups -name '*.avbk' -mtime +14 -delete
```

</details>

**🧬 Версии.** Копию из более старой версии можно восстановить в новую: схема
базы обновится при старте. Копию из более новой версии прежняя не примет.

**🚚 Перенос на другой сервер.** Запустите AidoVox на новом сервере
(`docker compose up -d`) и восстановите копию любым способом выше.

**📄 Отдельные сценарии** переносятся без остальных данных: «Экспорт в YAML» в
редакторе сценария и «Импорт сценария» на странице звонков. В файл не попадают
сведения из «Людей и данных», ключи и номера линий; при импорте звонящим
становится владелец, линия — линия по умолчанию.

> ⚠️ В полной копии лежат ключи провайдеров и SIP-пароли. Храните файл и
> пароль раздельно. [Модель угроз](docs/security/threat-model.md)

<details>
<summary>Копия тома без участия приложения</summary>

```sh
docker compose stop core
docker run --rm -v aidovox-data:/data:ro -v "$PWD":/backup alpine \
  tar czf /backup/aidovox-data.tgz -C /data .
chmod 600 aidovox-data.tgz
docker compose start core
```

Архив не зашифрован и сохраняет владельца и права файлов. Восстановление:

```sh
docker compose stop core
docker run --rm -v aidovox-data:/data -v "$PWD":/backup:ro alpine \
  sh -c 'find /data -mindepth 1 -delete && tar xzpf /backup/aidovox-data.tgz -C /data'
docker compose start core
```

</details>

Если нужен прямой доступ к файлам с хоста, данные можно держать в каталоге
хоста. [Установка и данные](docs/operations/install.md)

## 🤖 Работа через AI-агента (MCP)

AidoVox может быть инструментом для Claude Code, Codex или другого MCP-клиента.
Агент расспрашивает вас о звонке: кому звонить, чего добиться, от чьего имени,
какие факты и персональные данные можно назвать, что можно обещать и когда
звонить. Затем он составляет сценарий и просит позвонить. Плашка в
веб-интерфейсе открывает проверку, вы подтверждаете платный звонок и согласие
на запись и нажимаете **Позвонить**. Дальше агент следит за звонком, может
отправить текстовую подсказку или остановить его и читает итог. Набрать номер,
одобрить действие или прочитать сохранённые персональные данные сам он не может.

Ключ создаётся в разделе **Настройки → Агенты (MCP)**, там же готовые команды
для Claude Code и Codex. Инструменты, права и порядок работы описаны в
[руководстве по MCP](docs/integrations/mcp.md).

## ☎️ Asterisk

Asterisk мы собираем сами, сторонние образы не используются.
[`packaging/asterisk/Dockerfile`](packaging/asterisk/Dockerfile) скачивает официальный
архив Asterisk 22.11.0 с `downloads.asterisk.org`, сверяет его SHA-256 и собирает
минимальный набор модулей без звуковых пакетов. В образ добавляются наши настройки
и скрипт, который применяет выбранную в приложении SIP-линию. CI публикует образ как
`ghcr.io/itwormz/aidovox-asterisk` с теми же тегами, что и ядро.

## 🧑‍💻 Запуск из исходников

Установите [uv](https://docs.astral.sh/uv/) и выполните команды из корня репозитория:

```sh
uv sync --frozen --python 3.13
uv run python -m aidovox
```

Откройте <http://127.0.0.1:8000> и создайте учётную запись с помощью
одноразового токена из терминала. Создайте задачу с вымышленными данными,
проверьте план и выполните текстовую симуляцию. Для этого не нужны
телефонный провайдер, загрузка моделей или микрофон.

Собрать оба образа из исходников и запустить их:

```sh
docker compose -f compose.yaml -f compose.build.yaml up -d --build
```

- 🧩 **Модели.** Подключите OpenAI-совместимые API или настройте локальное
  распознавание речи через Whisper и синтез через OmniVoice.
  [Проверка голосового контура без звонка](docs/operations/local-run.md)
- 🖥️ **Платформы.** Linux с CUDA, macOS и WSL2 описаны в
  [инструкции по установке](docs/operations/install.md).
- 📄 **Формат сценария.** Пример есть в [шаблоне задачи звонка](templates/call-task.yaml).

## 🛠️ Разработка

Для тестов интерфейса потребуется Node.js.

```sh
uv run pytest
node --test tests/web/*.mjs
uv run ruff check .
uv run ruff format --check .
uv run python scripts/privacy_scan.py
uv run python scripts/release.py check
```

Изменения идут в ветку `dev`; пуш в `dev` публикует образы `latest-dev` и
`dev-<commit>`. Ветка `main` защищена и получает релизы через pull request
`release/vX.Y.Z`. Тег релиза публикует `X.Y.Z` и `latest` для amd64 и arm64 и
создаёт релиз на GitHub из [CHANGELOG.md](CHANGELOG.md). Названия веток и
pull request, порядок релиза — в [CONTRIBUTING.md](CONTRIBUTING.md) (на английском).

## 📄 Лицензия

AidoVox распространяется под лицензией [Apache License 2.0](LICENSE).

- Asterisk распространяется по GPLv2 или коммерческой лицензии поставщика.
  При распространении образа Asterisk соблюдайте условия применимой лицензии.
  [Лицензирование Asterisk](https://docs.asterisk.org/About-the-Project/License-Information/)
- Код OmniVoice выпущен под Apache-2.0, а предобученные веса — под CC BY-NC.
  Для коммерческого использования выберите модель синтеза речи, условия
  которой это разрешают. [Условия OmniVoice](https://github.com/k2-fsa/OmniVoice/issues/211)
