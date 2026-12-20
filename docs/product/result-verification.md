# Проверка значений и письменный follow-up

> Статус: product baseline v1. Документ определяет, как AidoVox отличает услышанное значение от проверенного и как фиксирует обещание отправить информацию письменно.
> Документ описывает целевое поведение продукта. Текущий статус приведён в [README](../../README.ru.md).

## Зачем это нужно

STT или LLM могут ошибиться в одной цифре, букве или дате. Обычная строка в summary не показывает, была ли она подтверждена собеседником. Поэтому критичное значение хранится вместе с provenance и verification status.

Правило симметрично:

- агент сообщает известное значение, а собеседник повторяет или подтверждает его;
- собеседник сообщает новое значение, агент повторяет его, а собеседник подтверждает.

## Verification record

```yaml
field_ref: "output.case_number"
value_storage: "redacted_or_reference"
source:
  participant: "target"
  event_id: "<event-id>"
  timestamp: "<timestamp>"
  stt_confidence: "<confidence>"
verification:
  method: "read_back_and_confirm"
  status: "confirmed"
  repeat_event_id: "<event-id>"
  confirmation_event_id: "<event-id>"
```

Для vault value сохраняется field reference, а не копия исходного значения. Для нового значения из разговора способ хранения определяется retention/redaction policy.

## Статусы

- `captured` — значение услышано или передано, но не проверено;
- `repeated` — значение повторено одной из сторон;
- `confirmed` — другая сторона явно подтвердила повторённое значение;
- `conflicting` — существуют несовместимые варианты;
- `unavailable` — получить или проверить значение не удалось.

`confirmed` требует как минимум source event и отдельный confirmation event от другой стороны. Агент не может получить подтверждение, дважды повторив собственную строку.

Dialogue driver возвращает typed verification claim со ссылками на события. Оркестратор проверяет существование событий, их порядок и разных участников. Итог хранит evidence references, чтобы пользователь мог увидеть, почему значение имеет данный статус.

## Политика сценария

```yaml
verification:
  fields:
    - ref: "context.facts.order_number"
      method: "read_back_and_confirm"
    - ref: "participants.caller.contact.email"
      method: "read_back_and_confirm"
    - ref: "output.case_number"
      method: "read_back_and_confirm"
```

Если обязательное поле осталось `captured`, `conflicting` или `unavailable`, задача может завершиться, но success criteria не считается полностью выполненным. Результат явно показывает причину.

## Письменный follow-up

Сценарий может попросить собеседника отправить сложную инструкцию или подтверждение на email, чтобы агенту не требовалось надёжно обрабатывать большой объём деталей по телефону.

```yaml
written_followup:
  mode: "preferred"
  channels:
    - type: "email"
      recipient_ref: "participants.caller.contact.email"
      verify_recipient: "read_back_and_confirm"
  request:
    - "Письменные инструкции"
    - "Подтверждение результата и идентификатор обращения"
  capture_promised_timeframe: true
```

Режимы:

- `disabled` — письменный follow-up не запрашивается;
- `preferred` — агент предлагает email, но может завершить задачу без него;
- `required` — отсутствие согласия отправить письмо отражается как невыполненный success criterion.

Email раскрывается только согласно disclosure policy и сам проходит verification. Результат фиксирует:

- согласился ли собеседник отправить письмо;
- на какой recipient field reference;
- какое содержание обещано;
- названный срок;
- связанный case/reference number;
- verification status адреса.

MVP не подключается к почтовому ящику и не утверждает, что письмо действительно пришло. Email connector, проверка получения и автоматическое связывание сообщения с задачей находятся в backlog.
