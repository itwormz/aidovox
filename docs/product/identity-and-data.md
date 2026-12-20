# Личность, представительство и персональные данные

> Статус: product baseline v1. Документ определяет, где хранятся повторно используемые данные и как сценарий управляет объёмом их раскрытия.
> Документ описывает целевое поведение продукта. Текущий статус приведён в [README](../../README.ru.md).

## Основное решение

Персональные данные вводятся один раз в локальном разделе **People & Data**. Сценарий не копирует имя, адрес или номер документа: он назначает person profiles ролям и хранит только ссылки на поля вместе с режимом раскрытия.

Это разделяет три независимые вещи:

1. **Значение** — например, фактический адрес; хранится в identity vault.
2. **Роль** — кому принадлежит значение в этом звонке: `caller` или `represented_party`.
3. **Разрешение** — можно ли раскрыть поле: `allowed`, `requires_approval` или `forbidden`.

Изменение адреса в профиле не требует редактировать сценарии. Изменение разрешения в одном сценарии не влияет на остальные.

## Где что хранится

| Содержимое | Место хранения | Попадает в сценарий |
|---|---|---|
| Имена, телефоны, email, адреса, номера документов | Логически изолированные identity-vault таблицы локального SQLite | Нет |
| Названия и типы полей, profile ID, field ID и стабильный reference key | Тот же локальный SQLite | Только role + reference key; preflight фиксирует ID/version |
| Disclosure sets | Identity-vault таблицы как списки field references | Только ссылка на набор |
| Роли участников, отношения и основание полномочий | Сценарий | Да, без скрытых значений |
| Разрешения на наборы и отдельные поля | Сценарий | Да |
| Разовое одобрение раскрытия | Event log конкретного звонка | Не изменяет профиль |

Обычный экспорт сценария содержит ссылки и policy, но не разрешённые значения. Экспорт с персональными данными должен быть отдельным, явно подтверждаемым действием и не нужен для MVP.

Сценарий использует читаемый стабильный `reference_key`, например `contact.email`.
Пользовательская label может меняться; preflight разрешает role + reference key в конкретные
field ID и version. Сам `reference_key` создаётся интерфейсом и не содержит значение.

## Person profiles

В каждой учётной записи существуют два типа профилей:

- **Owner profile** — владелец текущей аутентифицированной учётной записи. Только этим человеком агент может представляться как самим звонящим.
- **Represented-person profile** — человек, в чьих интересах владелец совершает звонок. Агент может сообщать данные этого человека в пределах сценария, но не выдаёт себя за него.

Подтверждение `authority.confirmed_by_user` относится только к текущей задаче. Оно фиксирует описанное пользователем основание звонка, но не создаёт постоянного полномочия и не является удостоверением личности со стороны AidoVox.

Типовые группы полей:

- identity: полное и краткое имя, дата рождения;
- contact: телефоны и email;
- address: один или несколько именованных адресов;
- document: тип, страна выдачи, номер, срок действия;
- custom: расширяемые поля пользователя.

Пароли, OTP, ответы на секретные вопросы и полные платёжные реквизиты не являются допустимыми полями identity vault.

## Disclosure sets

Пользователь может собрать удобные именованные наборы, например:

- `basic_identity` — полное имя;
- `contact_details` — выбранные телефон и email;
- `postal_contact` — полное имя и основной адрес;
- `document_identity` — тип и номер основного документа.

Набор хранит только field references. Сценарий назначает набору режим раскрытия, а при необходимости переопределяет отдельное поле. Individual override всегда имеет приоритет.

Перед звонком preflight разворачивает наборы. Вместо одной строки `document_identity` пользователь видит, например:

```text
Caller
  Full name                 allowed
  Primary document type    allowed
  Primary document number  requires approval

Represented party
  Full name                 allowed
  Primary address           forbidden
```

Так удобство набора не превращается в неявное массовое разрешение.

## Настройка в web-интерфейсе

### People & Data

- редактирование owner profile;
- добавление represented-person profiles;
- категории и именованные поля;
- создание disclosure sets флажками;
- masked display для чувствительных значений и отдельное действие Reveal;
- просмотр сценариев, которые ссылаются на профиль или поле;
- удаление и ротация значения.

### Scenario: Identity & Data

1. Выбрать `caller`; в MVP это owner profile текущей учётной записи.
2. При необходимости включить **Acting for another person** и выбрать represented-person profile.
3. Указать отношения, основание и предел полномочий; подтвердить, что человек действительно попросил или уполномочил совершить звонок.
4. Выбрать, когда сообщать о представительстве и какой формулировкой.
5. Добавить disclosure sets и отдельные поля каждого участника.
6. Для каждого выбрать `allowed`, `requires approval` или `forbidden`.
7. Проверить развёрнутый список в preflight.

## Пример: звонок от своего имени

```yaml
participants:
  caller:
    person_profile_id: "<owner-profile-id>"
  represented_party:
    person_profile_id: null

identity:
  presentation: "caller_as_self"

disclosure:
  groups:
    - ref: "participants.caller.data_groups.basic_identity"
      mode: "allowed"
  fields:
    - ref: "participants.caller.address.primary.full"
      mode: "allowed"
    - ref: "participants.caller.document.primary.number"
      mode: "requires_approval"
```

Имя, адрес и номер документа не продублированы. Если номер документа запросят, web UI покажет approval с названием поля и адресатом; после одобрения значение будет разрешено только для этого действия.

## Пример: звонок в интересах другого человека

```yaml
participants:
  caller:
    person_profile_id: "<owner-profile-id>"
  represented_party:
    person_profile_id: "<represented-person-profile-id>"
    relationship_to_caller: "friend"
    authority:
      basis: "direct_request"
      scope: "resolve the described service request"
      confirmed_by_user: true

identity:
  presentation: "caller_for_represented_party"
  representation_disclosure:
    mode: "at_start"
    text: "Я звоню от своего имени по просьбе другого человека и действую в его интересах."

disclosure:
  groups:
    - ref: "participants.caller.data_groups.basic_identity"
      mode: "allowed"
    - ref: "participants.represented_party.data_groups.basic_identity"
      mode: "allowed"
  fields:
    - ref: "participants.represented_party.contact.email"
      mode: "requires_approval"
```

Агент представляется владельцем учётной записи, сообщает факт представительства и независимо контролирует раскрытие данных обоих людей.

## Передача значения в речь

Dialogue driver не обязан получать чувствительное значение. Он видит доступное поле и может сформировать реплику с непрозрачным токеном:

```text
Номер документа: {{participants.caller.document.primary.number}}
```

Оркестратор:

1. проверяет ссылку по immutable policy snapshot;
2. при необходимости получает live approval;
3. локально извлекает значение из vault;
4. подставляет его непосредственно перед TTS;
5. повторно проверяет итоговую spoken output;
6. сохраняет транскрипт и логи в соответствии с redaction policy.

Таким образом, remote LLM может построить корректную реплику, не получая номер документа или адрес.

## Изменение и удаление

- Изменение значения сохраняет field ID, но инвалидирует готовый preflight.
- Удаление поля или профиля переводит зависимые задачи в `validating`.
- Истёкший документ помечается недоступным до подтверждения или замены.
- Удаление represented-person profile удаляет его значения; event log сохраняет только минимальный факт существования ссылки согласно retention policy.
- Запрещено записывать разрешённые значения обратно в reusable templates, prompts или exception voice templates.
