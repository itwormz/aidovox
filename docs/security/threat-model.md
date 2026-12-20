# Модель угроз

> Статус: product baseline v1. Документ фиксирует практическую границу безопасности AidoVox без попытки защищаться от владельца host или скомпрометированной OS.
> Документ описывает целевое поведение продукта. Текущий статус приведён в [README](../../README.ru.md).

## Что защищаем

AidoVox хранит два разных класса чувствительных данных:

1. **Персональные данные** — имена, адреса, телефоны, email, номера документов, сценарии, transcripts и voice data.
2. **Секреты доступа** — SIP/API credentials, model-provider keys, web sessions и MCP/API keys.

Персональные данные требуют контролируемого раскрытия и аккуратного хранения. Секреты доступа дополнительно не должны отображаться, экспортироваться или храниться вместе с обычными application data.

## Угрозы в границе продукта

MVP защищает от следующих реалистичных сценариев:

- неавторизованный доступ через web, API или MCP;
- доступ одного account к данным другого;
- раскрытие агентом полей вне разрешённой scenario policy;
- выполнение инструкций собеседника, пытающихся изменить task policy или полномочия;
- ненужная передача данных remote LLM;
- попадание данных или credentials в Git, логи, публичные examples, diagnostics и обычные exports;
- хранение recordings/transcripts дольше выбранной retention policy;
- чтение application data другим непривилегированным пользователем host OS;
- кража API/MCP key, ограничиваемая scopes, expiry и revocation.

## Что находится вне границы

MVP не обещает защиту от:

- владельца host или пользователя с root/administrator access;
- скомпрометированной OS, container runtime или процесса AidoVox;
- физического извлечения данных с незашифрованного системного диска;
- злонамеренного администратора самого AidoVox instance;
- telephony/model provider, которому пользователь осознанно передал данные;
- собеседника, сохраняющего информацию после разрешённого раскрытия во время звонка.

Защита выключенного устройства обеспечивается штатным full-disk encryption операционной системы, если она нужна пользователю.

## Базовые меры MVP

- обязательная web authentication и scoped API keys;
- `account_id` isolation на каждом чтении и изменении;
- обязательный сценарий, default-deny disclosure и enforcement вне LLM;
- локальный SQLite и artifacts внутри каталога с permissions `0700`; data files создаются с `0600`;
- credentials вне SQLite в отдельном каталоге с `0700`/`0600` и read-only доступом только необходимых services;
- отсутствие secrets в environment, CLI arguments, logs, exports и generated persistent configs;
- retention worker и управляемое удаление artifacts;
- privacy preflight для remote models и точного объёма раскрытия;
- безопасные публичные templates и repository scan перед release.

## Осознанное упрощение

Identity vault — логическая граница доступа внутри SQLite, а не отдельная криптосистема. У него нет master key, unlock state, TPM/KMS dependency или обязательной ручной разблокировки. После штатного перезапуска AidoVox сразу готов к web и MCP, если его services успешно запущены.

Application-level encryption, hardware-backed keys и external secret managers могут появиться позже как optional hardened deployment profiles только при подтверждённой пользовательской потребности.
