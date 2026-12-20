# Generic SIP integration

Generic SIP — базовый telephony connector для провайдера, который выдаёт обычные SIP credentials. Он не знает API, биллинг и внутренние объекты провайдера. Его задача — создать проверяемый Asterisk PJSIP profile и совершать звонки через общий media bridge.

## Параметры профиля

- display name и stable profile id;
- registrar/domain и SIP port;
- outbound proxy, если требуется;
- registration enabled/disabled;
- auth username, auth realm и secret reference на password;
- transport: UDP, TCP или TLS;
- media security: none или SRTP;
- allowed codecs и их priority;
- DTMF: RFC 2833, SIP INFO или in-band;
- Caller ID/From и правило его переопределения;
- формат номера и dial prefix/rewrite rules;
- опциональные keepalive, expiry и NAT settings;
- app-level destination allowlist, concurrent-call, duration и budget limits.

Passwords и private keys не хранятся в профиле. Профиль содержит только reference на закрытое локальное secret storage вне SQLite.

Создание и изменение connector profile доступны только администратору. Обычный пользователь может выбрать разрешённый ему profile для задачи, не видит credentials и не превышает instance hard ceilings.

## Проверки

1. Валидация полей без запуска Asterisk.
2. Генерация и синтаксическая проверка isolated Asterisk config.
3. DNS/connectivity проверка без вывода секретов.
4. SIP registration status и понятная диагностика auth/transport errors.
5. Обязательный local dry-run без SIP/PSTN.
6. Опциональный test call на подтверждённый пользователем номер.
7. Проверка двустороннего audio, DTMF и caller ID.

## Границы

Без provider API Generic SIP не может надёжно проверить balance, KYC, стоимость маршрута, разрешённые страны или создать credentials. Эти возможности добавляют provider-specific integrations, например Telnyx. При этом созданный ими SIP-профиль остаётся совместимым с общим runtime.
