# Установка, обновление и удаление

> CPU-профиль Compose проверялся в разработке. Установка с нуля на macOS, Linux CUDA и WSL2 ещё требует проверки.

## Режимы

| Режим | Команда | Deployment profile |
|---|---|---|
| Linux CPU (Compose) | `packaging/install.sh cpu` | `cpu-compose` |
| Linux CUDA (Compose overlay) | `packaging/install.sh cuda` | `linux-cuda` |
| macOS Apple Silicon | `packaging/install.sh macos` | `macos-mlx-hybrid` |
| WSL2 CPU (Compose) | `packaging/install.sh wsl2` | `cpu-compose` |

## Предварительная проверка

```sh
uv run python scripts/preflight_check.py
```

Проверяет Python, свободный диск, deployment profile, loopback bind, свободный порт и
наличие TLS. Секретов не читает, сеть не использует.

## Данные и секреты

- По умолчанию данные живут в Docker **named volume** `aidovox-data`
  (инициализируется из образа, поэтому non-root `app` сохраняет владение).
  Резервная копия, восстановление и перенос описаны в README, раздел «Данные и резервные копии».
  Provider/voice/SIP secrets вводятся через write-only UI и хранятся внутри volume.
- Хостовый путь — опционально:
  `docker compose -f compose.yaml -f compose.host-data.yaml up -d`,
  предварительно `mkdir -p ./.local/instance && chown -R 999:999 ./.local/instance`.
- SQLite `0600`, каталог данных `0700`.
- TLS: `scripts/gen_self_signed_tls.sh` → `AIDOVOX_TLS_CERT_FILE` /
  `AIDOVOX_TLS_KEY_FILE`.

## TLS

```sh
bash scripts/gen_self_signed_tls.sh ./.local/tls
```

Скрипт печатает SHA-256 fingerprint и печатает пути для env. Управление доменом/DNS/
ACME не входит в проект.

## Обновление и остановка

Перед обновлением сделайте резервную копию: новая версия обновляет схему базы, и
прежняя на ней уже не запустится. Порядок обновления и отката — в README, раздел
«Обновление».

Опубликованные образы:

```sh
docker compose pull
docker compose up -d
docker compose stop
```

Сборка из исходников (так же работает `packaging/install.sh`):

```sh
git pull
docker compose -f compose.yaml -f compose.build.yaml up -d --build
```

## Автономный scheduler

По умолчанию авто-dispatch выключен. Чтобы watchdog сам запускал preapproved
`builtin_llm` попытки (только при fresh confirmed preflight), задайте:

```sh
AIDOVOX_SCHEDULER_AUTORUN=1
```

## Удаление

```sh
packaging/uninstall.sh                # только остановить
packaging/uninstall.sh --data         # + user data
packaging/uninstall.sh --data --models --runtime
```

Данные, модели и runtime удаляются **раздельно и по явному выбору**.

## Generic SIP и Telnyx

- Generic SIP: [../integrations/generic-sip.md](../integrations/generic-sip.md).
- Telnyx: [../integrations/telnyx.md](../integrations/telnyx.md).
- PJSIP-конфиг генерируется в `artifact_dir/asterisk/<account>`; пароль лежит только в
  `pjsip_secrets.conf` (`0600`), основной `pjsip.conf` его не содержит.

## Статус проверки платформ

- Проверка конфигурации Compose не подтверждает установку с нуля.
- Для WSL2 описан CPU-профиль. CUDA внутри WSL2 требует отдельной проверки.
