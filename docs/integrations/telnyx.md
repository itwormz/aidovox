# Telnyx integration

## Быстрая настройка в приложении

В мастере выберите активный номер из `phone_numbers` либо подтверждённый
из `verified_numbers` и существующий активный Outbound Voice Profile.
После подтверждения плана приложение создаёт Credential Connection с именем
`aidovox-…`, уникальным для установки и номера. При повторном применении
меняется пароль этого подключения. Копирование всего каталога данных переносит
идентификатор установки. Для независимого экземпляра нужен новый том.
Проверить баланс, доступные страны и лимиты расходов нужно у провайдера.

Описанные ниже требования к аккаунту и примеры ручной настройки дополняют
мастер. Настройка направлений и покупка номеров остаются на стороне Telnyx.


Telnyx — первая качественная provider-specific интеграция AidoVox. Она дополняет [Generic SIP](generic-sip.md) пошаговым onboarding, API-audit, безопасным provisioning и диагностикой. Runtime звонка всё равно идёт через общий SIP-профиль, Asterisk и `TelephonyAdapter`.

## 1. Что предоставляет Telnyx

- выход из локального SIP/RTP в PSTN;
- verified внешний номер как исходящий Caller ID;
- маршрутизацию и тарифные ограничения через Outbound Voice Profile;
- SIP credential authentication;
- CDR и стоимость звонков;
- API для provisioning и диагностики.

Сценарий, voice profile и human supervision остаются под управлением AidoVox. STT, TTS и dialogue driver используют выбранные local/remote профили; это не зависит от Telnyx runtime.

## 2. Предварительные требования

- Paid Verified Telnyx account;
- положительный баланс;
- API v2 key в локальном secret storage;
- активный номер Telnyx или подтверждённый номер в `Voice → Verified Numbers`;
- разрешение на нужные страны в Outbound Voice Profile.

Номер должен передаваться в E.164, например `+<country-code><subscriber-number>`. Неподтверждённый внешний Caller ID будет отклонён.

## 2.1. Два onboarding-пути

### Новый аккаунт с нуля

AidoVox ведёт пользователя по актуальным шагам Telnyx: регистрация, email verification, принятие условий, KYC/Paid Verified, пополнение, создание API v2 key и подтверждение Caller ID. Действия, требующие согласия, email/SMS и KYC, всегда выполняет сам пользователь на стороне Telnyx. Интеграция показывает прогресс, проверяет достигнутый статус через API и не притворяется, что может принять условия за человека.

### Уже есть API key

Пользователь сохраняет API v2 key в локальном secret storage. Интеграция:

1. Проверяет key и account status.
2. Читает balance, verified numbers, outbound profiles, connections и доступные destinations.
3. Показывает план изменений: Caller ID, countries, rate/spend limits, connection name и channel limit.
4. Только после подтверждения создаёт или обновляет выделенные AidoVox resources.
5. Генерирует `GenericSipProfile`, сохраняет секреты и проверяет Asterisk registration.
6. Делает контролируемый test call только по отдельной команде пользователя.

Повторный запуск должен быть idempotent. Интеграция не удаляет и не меняет не принадлежащие ей Telnyx resources без явного выбора и подтверждения.

## 3. Рекомендуемый Outbound Voice Profile

Для экземпляра с одним активным звонком и ограниченными направлениями:

```yaml
name: aidovox
enabled: true
traffic_type: conversational
service_plan: global
whitelisted_destinations: [<COUNTRY_CODE>]
concurrent_call_limit: <POSITIVE_INTEGER>
max_destination_rate: <DECIMAL_RATE>
daily_spend_limit: "<DECIMAL_AMOUNT>"
daily_spend_limit_enabled: true
```

Значения являются безопасным стартовым профилем, а не универсальными production-лимитами. Пользователь должен подтвердить страны, бюджет и максимальную ставку при onboarding.

Telnyx onboarding и изменение provider limits доступны только администратору. Обычные пользователи могут выбирать разрешённый instance profile, но не получают его credentials и не изменяют hard ceilings.

## 4. Credential Connection

Создаётся отдельное соединение, не используемое другими функциями:

```yaml
connection_name: aidovox-sip
active: true
anchorsite_override: Latency
sip_uri_calling_preference: disabled
dtmf_type: RFC 2833
outbound:
  outbound_voice_profile_id: <profile-id>
  localization: <COUNTRY_CODE>
  channel_limit: <POSITIVE_INTEGER>
  ani_override: <verified-number-in-E.164>
  ani_override_type: always
```

`ani_override_type: always` гарантирует единый verified Caller ID и защищает от ошибок `From` в SIP-клиенте. Приложение всё равно должно формировать корректные identity headers.

## 5. Секреты

Экземпляр хранит следующие значения в закрытом app-managed secret storage вне SQLite:

```text
telnyx-api-key
telnyx-sip-username
telnyx-sip-password
telnyx-sip-connection-id
telnyx-outbound-profile-id
```

Каталог доступен только владельцу сервиса; secret files имеют permissions `0600` и read-only назначаются только тем containers, которым нужны. Значения не выводятся, не передаются через CLI arguments, не включаются в database/exports/diagnostic bundles и не сохраняются в Git. Asterisk получает SIP credential только в своём runtime storage.

## 6. Runtime SIP

Начальная конфигурация Asterisk PJSIP profile:

```text
registrar/proxy: sip.telnyx.com
authentication: digest username/password
destination: E.164
DTMF: RFC 2833
caller ID: verified E.164 number
media: G.711 A-law or µ-law
```

TLS + SRTP следует включить после проверки выбранного SIP stack. Первый media milestone обязан сначала доказать двусторонний звук, DTMF и barge-in; затем transport security фиксируется как обязательная production-конфигурация.

## 7. Путь нового пользователя до звонка

1. Создать Telnyx account.
2. Перейти в Paid Verified.
3. Добавить API v2 key в локальный secret storage.
4. Подтвердить собственный Caller ID через SMS/voice.
5. Создать или выбрать Outbound Voice Profile.
6. Разрешить только нужные страны и установить spend/rate limits.
7. Создать отдельный Credential Connection.
8. Привязать connection к profile и установить verified ANI override.
9. Сохранить SIP credentials локально.
10. Проверить SIP registration.
11. Пройти local text/audio dry-run без PSTN.
12. Позвонить на контролируемый номер и проверить двусторонний звук/DTMF.
13. Проверить CDR, Caller ID и стоимость.
14. Только после этого разрешить production calls с выбранными STT, dialogue driver и TTS.

## 8. Проверки перед звонком

Проверьте список ниже перед запуском. AidoVox показывает готовность профилей
и использует preflight задачи. Состояние ресурсов Telnyx, разрешённые направления,
Caller ID и действующие лимиты сверяет оператор. После звонка сверьте CDR
и фактическую стоимость в Telnyx.

- API key и SIP credentials настроены;
- account/profile/connection enabled;
- destination country входит в allowlist;
- задача прошла preflight;
- оценочная стоимость не нарушает task и profile limits;
- SIP registration свежая;
- verified Caller ID совпадает с ожидаемым;
- выбранные STT/TTS профили warmed and healthy;
- `builtin_llm` доступен или external agent удерживает активную call lease;
- human supervision channel готов, если он обязателен задачей.

## 9. Диагностика

- `403 D35` — неправильный формат Caller ID;
- `403 D51` — внешний Caller ID не подтверждён;
- `403 D60` — account level не разрешает destination;
- `407` — неправильные SIP credentials или authentication flow;
- звонок отклонён до набора — проверить profile association, destination allowlist, max destination rate и daily spend limit;
- односторонний звук — проверить RTP/NAT, codecs и firewall;
- нет DTMF — проверить RFC 2833 в connection и media bridge.

## 10. Готовность интеграции

Интеграция считается готовой, когда она может idempotently проверить или создать выделенные resources, сформировать Generic SIP profile, подтвердить registration, совершить явно запущенный test call и показать CDR/cost без вывода секретов.
