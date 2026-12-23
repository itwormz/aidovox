"use strict";
const messages = {
  ru: {
    audio_capture_required: "Явно выберите, записывать ли аудио.", invalid_retention_content: "Выберите допустимое содержимое артефакта.",
    duplicate_followup_recipient_ref: "Этот адресат уже выбран. Уберите повтор.",
    unsupported_followup_recipient_ref: "Выберите текстовый факт или email участника.",
    followup_recipient_not_text: "Адресат в фактах должен быть непустым текстом.",
    followup_recipient_not_email: "Выберите поле участника с типом email.",
    followup_recipient_not_disclosed: "Разрешите этот адрес в разделе данных или уберите адресата.",
    followup_recipient_required: "Выберите хотя бы одного адресата или отключите письменный ответ.",
    followup_request_required: "Укажите, что попросить прислать.",
    output_field_name_required: "Задайте непустой ключ поля результата.",
    output_field_type_required: "Укажите тип или описание ожидаемого значения.",
    retry_conditions_required: "Укажите хотя бы одну причину повтора или отключите повторы.",
    retry_attempts_required: "Разрешите хотя бы одну дополнительную попытку или отключите повторы.",
    ephemeral_single_use_required: "Одноразовый ввод должен удаляться после первого использования.",
    exception_template_required: "Укажите идентификатор шаблона исключения.",
    timestamp_timezone_required: "Укажите часовую зону в отметке времени.",
    invalid_locale: "Укажите допустимый языковой тег BCP 47.", invalid_timestamp: "Укажите время ISO 8601.",
    invalid_timezone: "Укажите часовую зону IANA.", invalid_local_time: "Укажите местное время без смещения.", empty_allowed_window: "Выберите хотя бы один день.",
    invalid_retention_ttl: "Укажите срок ISO 8601, например P7D или PT12H.",
    retention_ttl_not_positive: "Срок хранения должен быть больше нуля.",
    retention_ttl_missing: "Укажите срок хранения.",
    unexpected_retention_ttl: "Для этого правила срок не применяется. Выберите правило хранения заново.",
    explicit_retention_missing: "Задайте правила для всех четырёх артефактов.",
    unexpected_explicit_retention: "Выберите индивидуальные правила или подтвердите переход к общим.",
    audio_consent_required: "Для записи аудио укажите правило получения согласия.",
    workbench: "Рабочий стенд · текстовый прогон", logout: "Выйти", tasks: "Сценарии", history: "История прогонов", library: "Персональные данные",
    notice: "Стенд для разработки: провайдеры STT/LLM/TTS и SIP настраиваются через профили; PSTN-звонок — только по отдельному подтверждению. Палитра и тема переключаются в шапке.",
    theme: "Тема", themeSystem: "Системная", themeLight: "Светлая", themeDark: "Тёмная",
    palette: "Палитра", paletteWarm: "Warm Paper", paletteCalm: "Calm Operations (A)", paletteNordic: "Nordic Frost (D)", appearance: "Оформление",
    setupHelp: "Создайте первый аккаунт администратора. Одноразовый токен находится в журнале приложения.", setupConfirm: "Повторите пароль", setupPasswordMismatch: "Пароли не совпадают.",
    setup: "Создать администратора", login: "Войти", setupToken: "Токен первого запуска из локальной консоли", username: "Имя пользователя", password: "Пароль (от 12 символов)",
    activeRun: "Идёт текстовый прогон.", returnCall: "К управлению", createDemo: "Создать тестовый сценарий",
    demoHelp: "Создаётся отдельный сценарий с вымышленными данными и тремя режимами раскрытия. Его можно изменить и повторно проверить.",
    editorHelp: "Заполните разделы, сохраните версию, затем проверьте её. Сохранение не разрешает запуск: подтверждение выполняется отдельно перед прогоном.",
    advancedEditor: "Расширенный редактор JSON", formEditor: "Вернуться к форме", discardChanges: "Отменить несохранённые изменения", scenarioSummary: "Сводка сценария",
    advancedHelp: "Полный документ для редких настроек и импорта. При возвращении к форме остальные поля сохраняются. Ошибочный JSON не применяется и не удаляется.",
    draftDirty: "Черновик изменён — требуется сохранение и новая проверка.", draftSaved: "Версия сохранена — ещё не проверена.", draftValid: "Сохранённая версия проверена для текстового прогона.", savedWithChanges: "Отправленная версия сохранена. Более свежие изменения остались в черновике — сохраните их отдельно.",
    listHelp: "Один пункт на строку", moreFields: "Дополнительно", loadingData: "Загружаем данные…", telnyxLoading: "Проверяем аккаунт Telnyx…", notChecked: "Не проверено", sectionIssues: "Нужно исправить", sectionChecked: "Проверено", backEditor: "Вернуться к редактированию",
    identityHelp: "Звонящий — владелец учётной записи. Можно выбрать, в интересах какого сохранённого человека он действует.",
    dataHelp: "Выберите поле или группу, посмотрите состав, затем укажите режим раскрытия. Отдельное правило поля имеет приоритет над группами; из нескольких групп действует более строгий режим. Удаление правила поля возвращает режим его групп, а не обязательно запрет. Библиотека при этом не меняется.",
    factsTitle:"Факты сценария", factsHelp:"Факты хранятся в сценарии. Для защищённых значений используйте библиотеку. Новый факт запрещён к раскрытию, пока вы явно не выберете режим.",
    factAdd:"Добавить факт", factEdit:"Изменить факт", factDelete:"Удалить факт", factApply:"Применить к черновику", factCancel:"Отменить",
    factKey:"Ключ факта", factType:"Тип значения", factValue:"Значение факта", factType_string:"Текст", factType_number:"Число", factType_boolean:"Да / нет", factType_null:"Нет значения (null)", factTrue:"Да (true)", factFalse:"Нет (false)",
    factDefaultDeny:"Не добавлен — раскрытие запрещено", factOutput:"Ожидаемый результат", factFollowup:"Адресаты письменного ответа",
    factRenameHelp:"Ключ начинается с латинской буквы; далее допустимы буквы, цифры, _ и -. Переименование перенесёт ссылки раскрытия, перепроверки и письменного ответа с прежними настройками.",
    factKeyInvalid:"Используйте ключ из латинских букв, цифр, _ и -, начиная с буквы.", factKeyUsed:"Этот ключ уже занят другим фактом.", factNumberInvalid:"Введите конечное число с точкой. Длинные идентификаторы храните как текст, чтобы сохранить точность.",
    factDeleteHelp:"Удаление уберёт факт и связанные правила из черновика. Проверьте настройки письменного ответа. Затронутые ссылки:", factDeleteConfirm:"Удалить факт и связанные правила", factApplyFirst:"Сначала примените или отмените редактирование факта.",
    verificationSelectHelp:"Выберите значения, которые нужно повторить и подтвердить другой стороной. Это не разрешает раскрытие и не создаёт доказательство проверки: оно появится только в журнале разговора.",
    draftSession:"Сессия истекла. Черновик сохранён в этой вкладке. Войдите в тот же аккаунт в другой вкладке и повторите сохранение.", accountChanged:"В другой вкладке открыт другой аккаунт. Черновик не отправлен. Войдите в исходный аккаунт и повторите сохранение.",
    catalogLoad: "Загрузить / обновить список данных", catalogUnavailable: "Список данных не загружен. Его можно загрузить повторно; черновик сохраняется.",
    catalogEmpty: "Для этого участника нет сохранённых полей или групп. Добавьте их в разделе «Персональные данные».",
    callerPerson: "От чьего имени звонить", representedPerson: "В интересах кого", selfOnly: "Только от своего имени", missingPerson: "Участник недоступен",
    changePerson: "Применить выбор участника", participantChangeHelp: "При замене участника сбросятся его поля, группы, проверки значений, адресаты письменного ответа и полномочия представительства. Цель, текст разговора и лимиты сохранятся — проверьте, что они подходят новому человеку.",
    participantReset: "Участник изменён. Выберите его данные заново, заполните и подтвердите полномочия, проверьте адресатов ответа и свободный текст. Предыдущая проверка запуска сброшена. Сохранение — отдельным действием.",
    dataSearch: "Поиск по названиям, типам и тегам", dataItem: "Поле или группа", chooseItem: "Выберите элемент", chooseMode: "Выберите режим раскрытия", dataMode: "Режим раскрытия", addData: "Добавить / обновить правило", groupLabel: "Группа", fieldLabel: "Поле", removeRule: "Убрать правило из сценария", emptyGroup: "Пустая группа — выбрать нельзя", missingData: "Данные недоступны — исправьте ссылку или уберите правило", groupMembers: "Состав группы", noMatches: "Ничего не найдено", metadataOnly: "Показаны только метки, не значения данных.",
    resultSettingsHelp: "Задайте ожидаемые поля результата, адресатов письменного ответа и правила хранения. Настройки применяются к текущему черновику; сохранение версии выполняется отдельно.",
    outputAdd:"Добавить поле результата", outputEdit:"Изменить поле результата", outputDelete:"Удалить поле результата", outputKey:"Ключ поля результата", outputType:"Тип или описание ожидаемого значения",
    outputHelp:"Например: string, string|null, list[string]. Сохраняется описание ожидаемого результата, а не полученное значение. Переименование переносит его правила перепроверки.",
    outputKeyUsed:"Этот ключ результата уже занят.", outputTypeRequired:"Укажите тип или описание ожидаемого значения.", outputDeleteHelp:"Удаление уберёт поле результата и его правила перепроверки из черновика. Затронуто правил:", outputDeleteConfirm:"Удалить поле и правила перепроверки", outputApplyFirst:"Сначала примените или отмените редактирование результата.",
    retentionMode:"Источник правил хранения", retentionInherit:"Наследовать общие настройки", retentionExplicit:"Задать для сценария", retentionInheritHelp:"Переход к общим настройкам удалит индивидуальные правила хранения из черновика. Остальные настройки сценария сохранятся.", retentionInheritConfirm:"Удалить overrides и наследовать", retentionDefaultsHelp:"При выборе индивидуальных правил начальный набор: без записи аудио, скрытие чувствительных значений в тексте на 7 дней, результат до ручного удаления, метаданные аудита на 30 дней. Проверьте каждое правило.",
    followupHelp:"Выберите email из библиотеки или текстовый факт с адресом. Разрешение на раскрытие задаётся отдельно в разделе данных. Адресат должен повторить или подтвердить адрес; получение письма здесь не проверяется.",
    confirmExternal: "Разрешить запуск внешнему агенту", externalConfirmed: "Версия подтверждена. Внешний агент может запустить текстовый прогон.",
    externalTurnWaiting: "Ожидается решение внешнего агента. Остановка и текстовые подсказки доступны.",
    external_agent_required: "Для этого сценария запуск выполняет внешний агент через MCP.",
    external_agent_decision: "Решение внешнего агента", turn_ready: "Ход передан внешнему агенту",
    external_agent_disconnected: "Внешний агент отключился", external_agent_key_unavailable: "Доступ внешнего агента отозван или истёк",
    external_agent_turn_timeout: "Внешний агент не ответил вовремя", external_agent_lease_timeout: "Потеряна связь с внешним агентом",
    runtimeWarning: "В этом стенде выбранные модели, расписание, повторы и автоматическое удаление ещё не исполняются. Текстовые прогоны используют ручной тестовый драйвер или внешний агент через MCP. Используйте вымышленные данные; текст хранится в локальной базе. Режим «без мозга» не допускает разговорный прогон.",
    conversationPolicyWarning: "Текстовый драйвер проверяет явное отклонение от темы, шаблоны исключений и разрешение текстовых подсказок. IVR, готовность голоса, режим наблюдения и срок одноразового ввода пока только сохраняются.",
    schedulePolicyWarning: "Расписание и повторы сохраняются в сценарии, но этот стенд не запускает их автоматически.",
    disclosureReview: "Точный объём раскрытия", authorityReview: "Полномочия на эту версию", defaultDeny: "Неуказанные данные и действия запрещены. Подтверждение прогона не расширяет эти разрешения.",
    participantsLabel: "Участники (ссылки)", factsLabel: "Факты сценария", retentionLabel: "Хранение (запрошенные настройки)", verificationFields: "Что перепроверять", revisionLabel: "Версия", snapshotLabel: "Снимок разрешений", noEntries: "Нет выбранных элементов", invalidJson: "JSON не распознан. Исправьте синтаксис или отмените изменения.",
    callBudget: "Бюджет звонка", taskBudget: "Бюджет всей задачи", commitmentBudget: "Лимит финансовых обязательств",
    dialogue_driver_required: "Выбран режим только диагностики. Для разговорного прогона выберите встроенную LLM или внешнего агента.",
    int_parsing: "Введите целое число.", int_type: "Введите целое число.", greater_than_equal: "Значение меньше разрешённого минимума.", string_too_short: "Заполните это поле.", invalid_money: "Введите конечную неотрицательную сумму.",
    scenario: "Сценарий JSON", save: "Сохранить версию", validate: "Проверить", preflight: "Проверка перед запуском",
    syntheticOnly: "Проверка относится только к текстовому прогону. Данные профилей и факты заменяются тестовыми значениями.",
    details: "Полномочия, лимиты и настройки", confirmText: "Я просмотрел эту версию и разрешаю прогон с тестовым драйвером и вымышленными значениями.",
    start: "Запустить текстовый прогон", simulation: "Текстовый прогон", pause: "Пауза", resume: "Продолжить", stop: "Остановить",
    approval: "Нужно ваше решение", approve: "Разрешить один раз", deny: "Отказать", coaching: "Подсказка человека", sendCoach: "Добавить подсказку",
    coachingHelp: "Подсказка сохраняется отдельно и не меняет разрешения. Тестовый драйвер не интерпретирует её как LLM.",
    callee: "Реплика собеседника (используйте вымышленные данные)", testDecision: "Следующее решение тестового драйвера",
    testHelp: "Выбирайте ветку для проверки. Драйвер не понимает естественный язык; текст собеседника не может изменить policy.",
    decision: "Ветка", continue: "Продолжить обсуждение", off_topic: "Отклонение от темы", offTopicApproval: "Вернуться к цели разговора", disclose: "Раскрыть поле", action: "Выполнить действие", finish: "Завершить прогон",
    field: "Поле", amount: "Сумма для проверки лимита", currency: "Валюта", sendTurn: "Отправить реплику и проверить решение",
    result: "Результат прогона", resultHelp: "Это отчёт о проверенных ветках. Он не доказывает достижение цели настоящего звонка. У каждого важного значения есть собственный статус и ссылки на доказательства, если они собраны.",
    backTasks: "К сценариям", open: "Открыть", noTasks: "Сценариев пока нет.", taskRevision: "версия", taskConfirmed: "Готов к звонку", taskDraft: "Черновик", taskNoTarget: "Получатель не указан", noRuns: "История пока пуста.",
    realCallTranscript: "Расшифровка звонка", transcriptCallee: "Собеседник", transcriptAgent: "AidoVox", keypadPressed: "Нажаты кнопки", keypad: "Кнопки телефона", agentNote: "Заметка помощника", transcriptOperator: "Вы (оператор)", microphone_denied: "Браузер не дал доступ к микрофону.", microphone_unavailable: "Микрофон недоступен в этом браузере.", microphone_not_connected: "Связь с прослушиванием звонка прервалась. Попробуйте ещё раз.", microphone_busy: "Звонок уже ведёт другой оператор.", dtmf_failed: "Не все кнопки дошли до линии.", lineIvr: "автоответчик", lineHold: "ожидание на линии", lineSurvey: "опрос о качестве",
    callResult: "Итог звонка", callOutcome: "Исход", endReason: "Как завершился", callLength: "Длительность",
    outcome_resolved: "Решено", outcome_partially_resolved: "Решено частично", outcome_not_resolved: "Не решено",
    outcome_callback_promised: "Обещали перезвонить", outcome_channel_required: "Нужен другой канал",
    outcome_holder_required: "Нужен владелец договора", outcome_ai_refused: "Отказались говорить с ИИ",
    outcome_voicemail: "Автоответчик или голосовая почта", outcome_closed: "Не работают сейчас",
    outcome_ivr_failed: "Не прошли голосовое меню", outcome_wrong_number: "Не туда попали",
    outcome_hold_limit: "Слишком долгое ожидание", outcome_time_limit: "Лимит длительности", outcome_service_failure: "Сбой голосового сервиса",
    outcome_stopped: "Остановлен оператором", outcome_ended: "Завершён без итога",
    outcome_hung_up: "Собеседник положил трубку", outcome_silent: "Никто не ответил",
    outcome_dropped: "Связь оборвалась на ожидании", outcome_no_connection: "Не дозвонились",
    retryCall: "↻ Повторить звонок", retryAfter: "повторить не раньше", retrySoon: "повторить можно сейчас",
    retryLeft: "попыток осталось:",
    end_assistant: "помощник", end_operator: "оператор", end_hangup: "другая сторона",
    end_hold_limit: "лимит ожидания", end_time_limit: "лимит длительности", end_service_failure: "сбой сервиса",
    result_case_number: "Номер обращения", result_staff_name: "Сотрудник", result_next_step: "Следующий шаг",
    result_deadline: "Срок", result_offers: "Предложения", result_survey: "Оценка качества", result_hours: "Часы работы", callAlerts: "Сигналы",
    alert_code: "Просят код, пароль или PIN", alert_holder: "Просят владельца договора",
    alert_ai_refused: "Не хотят говорить с ИИ", alert_question: "Вопрос, на который ответить можете только вы", alert_service: "Сбой голосового сервиса", holdAlert: "Долго ждём на линии — проверьте звонок.",
    deleteTranscript: "Удалить расшифровку", confirmDeleteTranscript: "Удалить расшифровку этого звонка?",
    saved: "Версия сохранена. Выполните проверку заново.", valid: "Сценарий проверен. Можно открыть preflight.", invalid: "Исправьте указанные поля.",
    unsaved: "Есть несохранённые изменения. Сначала сохраните их.", error: "Действие не выполнено", lost: "Соединение потеряно. Автоматическая повторная проверка состояния…",
    allowed: "Разрешено", requires_approval: "По подтверждению", forbidden: "Запрещено",
    "active.agent": "Агент активен", "active.awaiting_approval": "Ожидается подтверждение", "active.paused": "Пауза",
    completed: "Прогон завершён", failed: "Прогон прерван", cancelled: "Остановлено пользователем", remaining: "Осталось", seconds: "с",
    target: "Собеседник", caller: "Тестовый агент", state_changed: "Состояние",
    ready: "Готов", dialing: "Набор", ringing: "Ожидание ответа", completing: "Завершение",
    simulation_started: "Начало симуляции", approval_requested: "Запрос разрешения", approval_resolved: "Решение человека", off_topic_redirect: "Возврат к цели", return_to_goal: "Вернёмся к цели разговора.",
    disclosure: "Раскрытие", decision_blocked: "Решение заблокировано", playback_stopped: "Воспроизведение остановлено", hangup: "Соединение завершено", exception_template: "Шаблон исключения",
    resultStatus: "Состояние", resultReason: "Причина", resultCost: "Стоимость", resultDisclosures: "Раскрытий", resultActions: "Действий", resultBlocked: "Заблокировано", resultOutput: "Ожидаемый результат", resultWrittenFollowup: "Письменный ответ", resultTechnical: "Подробный отчёт JSON",
    not_evaluated: "Не проверено", not_checked: "Не проверялась доставка", disabled: "Отключено", preferred: "Желательно", required: "Обязательно",
    resultEvents: "Журнал текстового прогона",
    verificationTitle: "Проверка важных значений", verificationHelp: "Ручная разметка вымышленного разговора. Сначала отправьте реплику, затем выберите её и точную цитату. Для ответа агента используйте ветку «Повторить полученное значение». Подтверждение собеседника — отдельная реплика целиком «Да.» или «Yes.». Это не автоматическая проверка смысла разговора.",
    evidenceOperation: "Что показывает реплика", evidenceEvent: "Реплика из журнала", evidenceQuote: "Точная цитата значения или подтверждения", saveEvidence: "Проверить и сохранить разметку", selectEvent: "Выберите реплику",
    resetEvidence: "Сбросить разметку",
    capture: "Получено значение", repeat: "Другая сторона повторила", confirm: "Повторение подтверждено", conflict: "Противоречие или исправление",
    captured: "Получено, не проверено", repeated: "Повторено, ждём подтверждения", confirmed: "Подтверждено в тесте", conflicting: "Противоречие", unavailable: "Нет доказательств",
    repeat_value: "Повторить полученное значение", confirm_value: "Подтвердить повторение собеседником", verification_updated: "Проверка значения",
    verification_invalid_evidence: "Проверьте цитату, участников и порядок реплик. Обновлённое значение требует новой разметки.", verification_field_not_declared: "Поле не указано в проверках сценария.", verification_not_available: "Разметка сейчас недоступна.",
    simulation_finished: "Тестовый драйвер завершил прогон", emergency_stop: "Остановлено человеком", off_topic_limit: "Исчерпаны попытки вернуть разговор к цели", off_topic_declined: "Человек не разрешил продолжить отклонение от темы", approval_timeout: "Время подтверждения истекло", duration_limit: "Достигнут лимит времени", server_restart: "Сервер перезапущен", server_shutdown: "Сервер остановлен", account_disabled: "Учётная запись отключена",
    simulation_opening: "Тестовый разговор начат. Перейдём к цели сценария.", continue_toward_goal: "Продолжим обсуждать вопрос в рамках сценария.",
    polite_refusal: "Это действие или раскрытие не разрешено.", synthetic_disclosure: "Передано вымышленное значение", action_simulated: "Действие проверено в симуляции",
    preflight_confirmation_required: "Сначала подтвердите preflight.", stale_revision_or_preflight: "Версия изменилась. Проверьте сценарий и preflight заново.",
    instance_busy: "На экземпляре уже идёт прогон.", approval_not_pending: "Это подтверждение уже обработано или истекло.", idempotency_conflict: "Идентификатор запроса уже использован для другого действия.",
    turn_not_available: "Сейчас агент не принимает новые реплики.", human_session_required: "Нужна пользовательская web-сессия.", invalid_request: "Проверьте формат и обязательные поля.",
    task_validation_failed: "Сценарий пока не готов. Исправьте ошибки проверки.", dialogue_engine_missing: "Диалог отключён в сценарии.",
    field_expired: "Срок актуальности истёк. Обновите поле в библиотеке.", field_review_due: "Подтвердите актуальность поля в библиотеке.",
    models: "Модели", status: "Статус",
    statusTitle: "Статус и задержки", statusContextLabel: "Контекст",
    statusContext_synthetic_test: "Синтетический тест", statusContext_current_call: "Текущий звонок", statusContext_recent_5m: "Последние 5 минут", statusContext_recent_1h: "Последний час",
    statusPause: "Пауза", statusResume: "Продолжить",
    statusPipeline: "Цепочка задержек", statusPipelineLegend: "current / p95 / цель; метка — цель, цвет — превышение цели.",
    component_stt: "Распознавание речи (STT)", component_llm: "Диалог (LLM)", component_tts: "Синтез речи (TTS)",
    voiceStateLabel: "Состояние", voiceState_missing: "Не настроено", voiceState_saved_untested: "Сохранено, не проверено", voiceState_testing: "Проверка", voiceState_tested: "Проверено", voiceState_failed: "Ошибка", voiceState_active: "Активно",
    voiceHealthLabel: "Проверка", voiceHealth_ok: "Работает", voiceHealth_not_configured: "Не настроено", voiceHealth_unsupported_source: "Неподдерживаемый источник", voiceHealth_dns: "Ошибка DNS", voiceHealth_connect: "Нет соединения", voiceHealth_tls: "Ошибка TLS", voiceHealth_auth: "Ошибка авторизации", voiceHealth_protocol: "Ошибка протокола", voiceHealth_model: "Модель недоступна", voiceHealth_capability: "Не хватает возможностей", voiceHealth_timeout: "Тайм-аут",
    metric_stt_final: "STT финал", metric_llm_first_token: "LLM первый токен", metric_llm_total: "LLM всего", metric_tts_first_audio: "TTS первый звук", metric_tts_total: "TTS всего", metric_turn: "Полный ход",
    latencyCurrent: "сейчас", latencyP95: "p95", latencyTarget: "цель", latencyUnit: "мс", latencyEmpty: "Нет данных",
    modelsTitle: "Модели", modelsHelp: "Отдельные профили STT, LLM и TTS. Токен вводится только для записи и не отображается после сохранения. Проверка и активация выполняются отдельно.",
    modelConfigured: "Настроено", modelNotConfigured: "Не настроено", modelEdit: "Изменить",
    sourceLabel: "Источник", source_local_worker: "Локальный worker", source_local_endpoint: "Локальный endpoint", source_external_endpoint: "Внешний endpoint",
    adapterLabel: "Адаптер", modelIdLabel: "Модель", baseUrlLabel: "Base URL", timeoutLabel: "Тайм-аут, с", voiceLabel: "Голос (TTS)", tokenLabel: "API-токен (только запись)", tokenConfigured: "Токен сохранён", tokenNotConfigured: "Токен не задан",
    saveProfile: "Сохранить", testProfile: "Проверить", activateProfile: "Активировать", voiceProfileSaved: "Профиль сохранён и не проверен.", voiceProfileActivated: "Профиль активирован.", voiceProfileNotTested: "Сначала успешно проверьте профиль.", voiceNotConfigured: "Сначала настройте профиль.",
    local_worker_must_not_have_url: "Для локального worker URL не нужен.", base_url_required: "Укажите Base URL.", invalid_base_url: "Укажите корректный Base URL.", local_endpoint_must_be_loopback_http: "Локальный endpoint должен быть http на loopback.", secret_header_not_allowed: "Секретные заголовки недопустимы — используйте поле токена.", invalid_header_value: "Недопустимое значение заголовка.", credential_required_for_external_endpoint: "Для внешнего endpoint укажите API-токен.", profile_not_configured: "Сначала настройте профиль.", profile_not_tested: "Сначала успешно проверьте профиль.",
    voicesTitle: "Голоса", voicesHelp: "Профили голоса: создайте профиль, добавьте образец (файл или запись), проверьте распознавание и активируйте. Исходные записи и производные данные остаются локально.",
    voiceName: "Название", voiceConsent: "Подтверждаю право использовать этот голос", voiceCreate: "Создать профиль",
    voiceAddReference: "Добавить образец", voiceRecord: "Записать", voiceStopRecording: "Остановить запись", voiceVerify: "Проверить", voicePlay: "Прослушать", voiceActivate: "Активировать", voiceDelete: "Удалить",
    voiceActive: "Активен", voiceInactive: "Не активен", voiceNoReferences: "Нет образцов", voiceQualityIssues: "Проблемы: ",
    voiceReferenceStatus_draft: "Черновик", voiceReferenceStatus_verified: "Проверен", voiceReferenceStatus_failed: "Не прошёл",
    voiceNameRequired: "Укажите название профиля.", voiceReferenceRequired: "Выберите или запишите образец.",
    language: "Язык", voiceCreateTitle: "Новый профиль голоса", voiceLocale: "Язык", voiceFile: "Файл WAV/WebM", voiceTranscript: "Текст образца",
    voiceTranscriptHint: "Что вы прочитали?", voiceRecordHint: "Нажмите «Записать» и прочитайте вслух 1–30 секунд. Например: «Здравствуйте, это тестовое сообщение для проверки голоса». Для проверки укажите прочитанный текст.",
    voiceRecording: "Идёт запись", voiceFakeSttWarning: "Активен тестовый STT (заглушка): проверка образца сравнивает запись с фиктивным текстом и всегда падает. Настройте реальный STT в разделе «Модели».",
    voicePromptLanguage: "Язык для записи",
    voiceStepRecord: "Запись", voiceStepSamples: "Образцы", voiceStepActivate: "Активация", voiceUpload: "или загрузите файл",
    callMetricsTitle: "Метрики звонков", callMetricsEmpty: "Ожидаем первую реплику",
    callMetricsOffline: "Связь с дашбордом потеряна", callMetricsLive: "Обновление каждую секунду",
    callMetricSession: "Звонок / реплика", callMetricTime: "Время", callMetricFirst: "До первого PCM",
    callMetricBuffer: "Синтез и буфер", callMetricInput: "Вход", callMetricOutput: "Ответ",
    callMetricEnd: "Финал", callMetricProfiles: "Профили", callMetricListening: "Слушает",
    callMetricStt: "Распознаёт", callMetricLlm: "Формирует ответ", callMetricTts: "Синтезирует",
    callMetricPlayback: "Озвучивает", callMetricPaused: "Пауза", callMetricFinished: "Завершён",
    telephonyTitle: "Телефония", telephonyHelp: "SIP-профиль и регистрация. Пароль вводится только для записи.", telephonyFormTitle: "Профиль SIP", telephonyCheck: "Проверить регистрацию", telephonyRegistration: "Регистрация",
    nameLabel: "Название", hostLabel: "Хост", portLabel: "Порт", usernameLabel: "Логин", callerIdLabel: "Caller ID", transportLabel: "Транспорт",
    registration_registered: "зарегистрирован", registration_unregistered: "не зарегистрирован", registration_not_configured: "не настроено", registration_unreachable: "Asterisk недоступен", registration_unknown: "неизвестно",
    telnyxCallerId: "Исходящий номер", telnyxOutboundProfile: "Исходящий профиль", telnyxRefreshPlan: "Обновить план",
    telnyxTitle: "Интеграция Telnyx", telnyxHelp: "Вставьте API key Telnyx: система проверит баланс, номера и Caller ID, исходящий voice-профиль, SIP-подключение и регуляторные требования (KYC).", telnyxToken: "API key Telnyx", telnyxTokenStored: "Токен сохранён — вставьте новый, чтобы заменить", telnyxSave: "Сохранить токен", telnyxCheck: "Проверить интеграцию", telnyxNotConfigured: "Не настроено", telnyxReady: "Готово", telnyxNotReady: "Не готово", telnyxTokenRequired: "Вставьте API key Telnyx.", telnyxChecking: "Проверяю…", telnyxBalance: "Баланс",
    integrationAdd: "Добавить интеграцию", integrationChoose: "Какую интеграцию добавить?", integrationSip: "SIP (логин и пароль)", integrationTelnyx: "Telnyx", integrationEmpty: "Интеграции не настроены. Добавьте первую.", integrationSipName: "SIP-подключение", integrationCancel: "Отмена", integrationRemove: "Удалить интеграцию", integrationAddHint: "Готовые интеграции: SIP-провайдер по логину и паролю или Telnyx по API key.",
    supervisionTitle: "Управление звонками", supervisionRefresh: "Обновить", supervisionEmpty: "Активных звонков нет.", supervisionLive: "в эфире", supervisionPaused: "пауза", supervisionTurns: "ходов", supervisionPause: "Пауза", supervisionResume: "Продолжить", supervisionStop: "Стоп",
    supervisionScenario: "Сценарий звонка (preflight)", supervisionLatest: "Последний подтверждённый", supervisionApply: "Применить", supervisionNoSnapshots: "Нет подтверждённых preflight", supervisionCurrent: "Текущий", supervisionStale: "устарел", supervisionExplicit: "выбран",
    telnyxProvision: "Настроить SIP из Telnyx", telnyxPlanTitle: "Предлагаемые изменения", telnyxApply: "Применить", telnyxBlockers: "Не хватает:",
    voiceActivateNeedsVerified: "Сначала добавьте и успешно проверьте образец.",
    verified_reference_required: "Нужен проверенный образец голоса.", consent_required: "Нужно подтвердить право использовать голос.",
    reference_transcript_required: "Укажите текст образца для проверки.", invalid_audio: "Не удалось прочитать аудио.",
    unsupported_audio_format: "Поддерживается только WAV/WebM PCM.", voice_profile_not_found: "Профиль голоса не найден.",
    voice_reference_not_found: "Образец не найден.",
    voiceIssue_too_short: "слишком короткий", voiceIssue_too_long: "слишком длинный", voiceIssue_clipping: "перегрузка",
    voiceIssue_too_quiet: "слишком тихо", voiceIssue_mostly_silence: "почти тишина",
    voiceMatch: "совпадение с прочитанным текстом", voiceFailReason: "Причина", voiceFailUnknown: "речь не распознана", voiceRecognized: "Распознано",
    loopbackTitle: "Аудио loopback (диагностика)", loopbackHelp: "Загрузите WAV с репликой: STT → LLM → TTS с активными профилями. Без телефонии.",
    loopbackRun: "Запустить loopback", loopbackRecord: "Записать и запустить", loopbackTranscript: "Распознано", loopbackReply: "Ответ", loopbackLatency: "Всего",
    stt_not_active: "Сначала активируйте STT-профиль.", llm_not_active: "Сначала активируйте LLM-профиль.", tts_not_active: "Сначала активируйте TTS-профиль.", stt_failed: "Ошибка STT.", llm_failed: "Ошибка LLM.", tts_failed: "Ошибка TTS.",
    readinessTitle: "Готовность", readiness_can_create_tasks: "можно создавать задачи", readiness_can_run_dry_run: "можно запускать dry-run", readiness_can_call: "можно звонить", configure: "Настроить",
    readinessHint: "STT/LLM/TTS/диалог — в «Моделях», голос — в «Голосах», телефония — в «Телефонии»; шаблоны исключений и retention настраиваются внутри сценария.",
    readiness_core: "Ядро", readiness_stt: "STT", readiness_tts: "TTS", readiness_llm: "LLM", readiness_dialogue: "Диалог", readiness_voice: "Голос", readiness_telephony: "Телефония", readiness_exception_templates: "Шаблоны исключений", readiness_privacy_defaults: "Приватность по умолчанию",
    readinessState_ready: "готово", readinessState_missing: "не настроено", readinessState_active: "активно", readinessState_needs_choice: "нужен выбор", readinessState_saved_untested: "сохранено, не проверено", readinessState_tested: "проверено", readinessState_failed: "ошибка",
    readinessState_placeholder: "заглушка", readinessState_unregistered: "не зарегистрирован", readinessState_unreachable: "недоступен", readinessState_unknown: "неизвестно", readinessState_configured: "настроено",
    modelPlaceholder: "заглушка — не считается настроенной", componentPlaceholder: "Тестовая заглушка: не считается настроенной.",
    remote_llm_data_boundary: "LLM выбран как внешний endpoint: речь собеседника уходит на удалённый сервис до реализации inbound redaction.",
  },
  en: {
    audio_capture_required: "Explicitly choose whether to record audio.", invalid_retention_content: "Choose valid artifact content.",
    duplicate_followup_recipient_ref: "This recipient is already selected. Remove the duplicate.",
    unsupported_followup_recipient_ref: "Choose a text fact or a participant email.",
    followup_recipient_not_text: "The recipient fact must contain non-empty text.",
    followup_recipient_not_email: "Choose a participant field of type email.",
    followup_recipient_not_disclosed: "Authorize this address in the data section or remove the recipient.",
    followup_recipient_required: "Choose at least one recipient or disable written follow-up.",
    followup_request_required: "Describe what to request in writing.",
    output_field_name_required: "Enter a non-empty result field key.",
    output_field_type_required: "Enter an expected value type or description.",
    retry_conditions_required: "Add at least one retry condition or disable retries.",
    retry_attempts_required: "Allow at least one additional attempt or disable retries.",
    ephemeral_single_use_required: "One-time input must be removed after its first use.",
    exception_template_required: "Enter an exception template identifier.",
    timestamp_timezone_required: "Include a time zone in the timestamp.",
    invalid_locale: "Enter a valid BCP 47 language tag.", invalid_timestamp: "Enter an ISO 8601 timestamp.",
    invalid_timezone: "Enter an IANA time zone.", invalid_local_time: "Enter a local time without an offset.", empty_allowed_window: "Choose at least one day.",
    invalid_retention_ttl: "Enter an ISO 8601 duration, e.g. P7D or PT12H.",
    retention_ttl_not_positive: "Retention duration must be greater than zero.",
    retention_ttl_missing: "Enter a retention duration.",
    unexpected_retention_ttl: "This policy does not use a duration. Reselect the retention policy.",
    explicit_retention_missing: "Set policies for all four artifacts.",
    unexpected_explicit_retention: "Select explicit rules or confirm switching to inherited rules.",
    audio_consent_required: "Specify a consent policy before enabling audio recording.",
    workbench: "Workbench · text simulation", logout: "Sign out", tasks: "Scenarios", history: "Simulation history", library: "Personal data",
    notice: "Development workbench: STT/LLM/TTS and SIP providers are configured via profiles; PSTN calls run only with explicit approval. Palette and theme are switchable in the header.",
    theme: "Theme", themeSystem: "System", themeLight: "Light", themeDark: "Dark",
    palette: "Palette", paletteWarm: "Warm Paper", paletteCalm: "Calm Operations (A)", paletteNordic: "Nordic Frost (D)", appearance: "Appearance",
    setupHelp: "Create the first administrator account. Find the one-time token in the application log.", setupConfirm: "Confirm password", setupPasswordMismatch: "Passwords do not match.",
    setup: "Create administrator", login: "Sign in", setupToken: "First-run token from the local console", username: "Username", password: "Password (at least 12 characters)",
    activeRun: "A text simulation is running.", returnCall: "Open controls", createDemo: "Create test scenario",
    demoHelp: "Creates a separate scenario with fictional facts and three disclosure modes. You can edit it and validate again.",
    editorHelp: "Complete the sections, save a revision, then validate it. Saving does not authorize a run: review and confirmation are separate steps.",
    advancedEditor: "Advanced JSON editor", formEditor: "Return to form", discardChanges: "Discard unsaved changes", scenarioSummary: "Scenario summary",
    advancedHelp: "Full document for less common settings and imports. Other fields are preserved when returning to the form. Invalid JSON is neither applied nor discarded.",
    draftDirty: "Draft changed — save and validate again.", draftSaved: "Revision saved — not yet validated.", draftValid: "Saved revision validated for text simulation.", savedWithChanges: "Submitted revision saved. Newer edits remain in the draft — save them separately.",
    listHelp: "One item per line", moreFields: "More settings", loadingData: "Loading…", telnyxLoading: "Checking the Telnyx account…", notChecked: "Not validated", sectionIssues: "Needs attention", sectionChecked: "Validated", backEditor: "Back to editing",
    identityHelp: "The caller is the account owner. Choose a saved person when acting on someone else's behalf.",
    dataHelp: "Choose a field or group, review its members, then choose a disclosure mode. Explicit field rules override groups; overlapping groups use the stricter mode. Removing a field rule restores its group rules, not necessarily a prohibition. The library is unchanged.",
    catalogLoad: "Load / refresh data catalog", catalogUnavailable: "Data catalog is unavailable. Retry loading it; your draft is preserved.",
    catalogEmpty: "No saved fields or groups for this participant. Add them in Personal data.",
    callerPerson: "Caller's identity", representedPerson: "Acting on behalf of", selfOnly: "Only on my own behalf", missingPerson: "Participant unavailable",
    changePerson: "Apply participant selection", participantChangeHelp: "Replacing a participant resets their fields, groups, value checks, written-reply destinations and representation authority. The objective, conversation text and limits stay — review whether they fit the new person.",
    participantReset: "Participant changed. Reselect their data, complete and confirm authority, review reply destinations and free text. Previous preflight is reset. Save as a separate action.",
    dataSearch: "Search names, types and tags", dataItem: "Field or group", chooseItem: "Choose an item", chooseMode: "Choose disclosure mode", dataMode: "Disclosure mode", addData: "Add / update rule", groupLabel: "Group", fieldLabel: "Field", removeRule: "Remove rule from scenario", emptyGroup: "Empty group — cannot select", missingData: "Data unavailable — repair the reference or remove the rule", groupMembers: "Group members", noMatches: "No matches", metadataOnly: "Only labels are shown, not data values.",
    resultSettingsHelp: "Choose expected result fields, written follow-up recipients and retention rules. Changes apply to the current draft; saving a revision is a separate action.",
    outputAdd:"Add result field", outputEdit:"Edit result field", outputDelete:"Delete result field", outputKey:"Result field key", outputType:"Expected value type or description",
    outputHelp:"Examples: string, string|null, list[string]. This describes the expected result, not a captured value. Renaming moves its verification rules.",
    outputKeyUsed:"This result key is already in use.", outputTypeRequired:"Enter an expected type or description.", outputDeleteHelp:"Deleting removes the result field and its verification rules from the draft. Affected rules:", outputDeleteConfirm:"Delete field and verification rules", outputApplyFirst:"Apply or cancel the result edit first.",
    retentionMode:"Retention rules source", retentionInherit:"Inherit general settings", retentionExplicit:"Set for this scenario", retentionInheritHelp:"Switching to general settings removes this draft's individual retention rules. Other scenario settings are preserved.", retentionInheritConfirm:"Remove overrides and inherit", retentionDefaultsHelp:"When choosing explicit rules, the starting set is: no audio recording, redacted transcript for 7 days, result until manual deletion, audit metadata for 30 days. Review each rule.",
    followupHelp:"Choose a library email or a text fact containing the address. Authorize disclosure separately in the data section. The recipient must repeat or confirm the address; mailbox delivery is not checked here.",
    confirmExternal: "Allow external agent to start", externalConfirmed: "Revision confirmed. The external agent may start the text simulation.",
    externalTurnWaiting: "Waiting for the external agent. Stop and text coaching remain available.",
    external_agent_required: "This scenario must be started by an external agent through MCP.",
    external_agent_decision: "External agent decision", turn_ready: "Turn sent to the external agent",
    external_agent_disconnected: "External agent disconnected", external_agent_key_unavailable: "External agent access was revoked or expired",
    external_agent_turn_timeout: "External agent response timed out", external_agent_lease_timeout: "External agent connection lost",
    runtimeWarning: "Selected models, schedules, retries and automatic deletion are not executed by this workbench yet. Text simulations use the manual test driver or an external agent through MCP. Use fictional data; text is stored in the local database. No-engine mode cannot start a conversational simulation.",
    conversationPolicyWarning: "The text driver exercises explicit off-topic decisions, exception templates, and text-coaching permission. IVR, voice readiness, supervision mode, and one-time input lifetime are stored settings only.",
    schedulePolicyWarning: "Schedule and retry settings are saved with the scenario, but this workbench does not run them automatically.",
    disclosureReview: "Exact disclosure scope", authorityReview: "Authority for this revision", defaultDeny: "Unlisted data and actions are forbidden. Confirming the run does not extend these permissions.",
    participantsLabel: "Participants (references)", factsLabel: "Scenario facts", retentionLabel: "Retention (requested settings)", verificationFields: "Values to verify", revisionLabel: "Revision", snapshotLabel: "Permission snapshot", noEntries: "No items selected", invalidJson: "Cannot parse JSON. Fix its syntax or discard changes.",
    callBudget: "Call budget", taskBudget: "Total task budget", commitmentBudget: "Financial commitment limit",
    dialogue_driver_required: "Diagnostics-only mode is selected. Choose a built-in LLM or external agent for a conversational simulation.",
    int_parsing: "Enter a whole number.", int_type: "Enter a whole number.", greater_than_equal: "Value is below the allowed minimum.", string_too_short: "Complete this field.", invalid_money: "Enter a finite, non-negative amount.",
    scenario: "Scenario JSON", save: "Save revision", validate: "Validate", preflight: "Preflight review",
    syntheticOnly: "This review applies only to text simulation. Profile data and facts are replaced with synthetic values.",
    details: "Authority, limits and settings", confirmText: "I reviewed this revision and authorize simulation with the test driver and synthetic values.",
    start: "Start text simulation", simulation: "Text simulation", pause: "Pause", resume: "Resume", stop: "Stop now",
    approval: "Your decision is needed", approve: "Allow once", deny: "Deny", coaching: "Human coaching", sendCoach: "Add coaching",
    coachingHelp: "Coaching is stored separately and never changes permissions. The test driver does not interpret it as an LLM would.",
    callee: "Callee message (use fictional data)", testDecision: "Next test-driver decision",
    testHelp: "Choose a branch to exercise. This driver does not understand natural language; callee text cannot change policy.",
    decision: "Branch", continue: "Continue discussion", off_topic: "Off-topic", offTopicApproval: "Return to the objective", disclose: "Disclose a field", action: "Perform an action", finish: "Finish simulation",
    field: "Field", amount: "Amount to check against limit", currency: "Currency", sendTurn: "Submit message and check decision",
    result: "Simulation result", resultHelp: "This reports tested branches, not success in a real call. Each important value has its own status and links to evidence when collected.",
    backTasks: "Back to scenarios", open: "Open", noTasks: "No scenarios yet.", taskRevision: "revision", taskConfirmed: "Ready to call", taskDraft: "Draft", taskNoTarget: "No recipient yet", noRuns: "No calls or simulations yet.",
    realCallTranscript: "Call transcript", transcriptCallee: "Callee", transcriptAgent: "AidoVox", keypadPressed: "Pressed keys", keypad: "Phone keypad", agentNote: "Assistant note", transcriptOperator: "You (operator)", microphone_denied: "The browser denied microphone access.", microphone_unavailable: "No microphone is available in this browser.", microphone_not_connected: "The live call connection dropped. Try again.", microphone_busy: "Another operator is already speaking in this call.", dtmf_failed: "Not all keys reached the line.", lineIvr: "automated menu", lineHold: "on hold", lineSurvey: "satisfaction survey",
    callResult: "Call result", callOutcome: "Outcome", endReason: "Ended by", callLength: "Duration",
    outcome_resolved: "Resolved", outcome_partially_resolved: "Partly resolved", outcome_not_resolved: "Not resolved",
    outcome_callback_promised: "Callback promised", outcome_channel_required: "Another channel required",
    outcome_holder_required: "Account holder required", outcome_ai_refused: "Refused to talk to AI",
    outcome_voicemail: "Voicemail or answering machine", outcome_closed: "Closed now",
    outcome_ivr_failed: "Phone menu dead end", outcome_wrong_number: "Wrong number",
    outcome_hold_limit: "Hold took too long", outcome_time_limit: "Call length limit", outcome_service_failure: "Voice service failure",
    outcome_stopped: "Stopped by the operator", outcome_ended: "Ended without a result",
    outcome_hung_up: "The other side hung up", outcome_silent: "Nobody answered",
    outcome_dropped: "The line dropped on hold", outcome_no_connection: "No connection",
    retryCall: "↻ Call again", retryAfter: "call again from", retrySoon: "you can call again now",
    retryLeft: "attempts left:",
    end_assistant: "assistant", end_operator: "operator", end_hangup: "other side",
    end_hold_limit: "hold limit", end_time_limit: "length limit", end_service_failure: "service failure",
    result_case_number: "Case number", result_staff_name: "Staff member", result_next_step: "Next step",
    result_deadline: "Deadline", result_offers: "Offers", result_survey: "Satisfaction survey", result_hours: "Business hours", callAlerts: "Alerts",
    alert_code: "They ask for a code, password or PIN", alert_holder: "They want the account holder",
    alert_ai_refused: "They refuse to talk to AI", alert_question: "A question only you can answer", alert_service: "Voice service failure", holdAlert: "A long hold — check the call.",
    deleteTranscript: "Delete transcript", confirmDeleteTranscript: "Delete this call transcript?",
    saved: "Revision saved. Validate it again.", valid: "Scenario validated. Preflight review is available.", invalid: "Fix the listed fields.",
    unsaved: "There are unsaved changes. Save them first.", error: "Action failed", lost: "Connection lost. Retrying state refresh…",
    allowed: "Allowed", requires_approval: "Requires approval", forbidden: "Forbidden",
    "active.agent": "Agent active", "active.awaiting_approval": "Awaiting approval", "active.paused": "Paused",
    completed: "Simulation completed", failed: "Simulation interrupted", cancelled: "Stopped by user", remaining: "Remaining", seconds: "s",
    target: "Callee", caller: "Test agent", state_changed: "State",
    ready: "Ready", dialing: "Dialing", ringing: "Ringing", completing: "Completing",
    simulation_started: "Simulation started", approval_requested: "Approval requested", approval_resolved: "Human decision", off_topic_redirect: "Return to objective", return_to_goal: "Let us return to the objective.",
    disclosure: "Disclosure", decision_blocked: "Decision blocked", playback_stopped: "Playback stopped", hangup: "Disconnected", exception_template: "Exception template",
    resultStatus: "Status", resultReason: "Reason", resultCost: "Cost", resultDisclosures: "Disclosures", resultActions: "Actions", resultBlocked: "Blocked", resultOutput: "Expected output", resultWrittenFollowup: "Written follow-up", resultTechnical: "Detailed JSON report",
    not_evaluated: "Not evaluated", not_checked: "Not checked", disabled: "Disabled", preferred: "Preferred", required: "Required",
    resultEvents: "Text simulation log",
    verificationTitle: "Important value verification", verificationHelp: "Manual annotation of a fictional conversation. Send a message first, then select it and an exact quote. Use the Repeat captured value branch for the agent response. Callee confirmation must be a separate, complete Yes. or Да. message. This does not automatically verify conversation meaning.",
    evidenceOperation: "What the message demonstrates", evidenceEvent: "Message from the log", evidenceQuote: "Exact value or confirmation quote", saveEvidence: "Validate and save annotation", selectEvent: "Select a message",
    resetEvidence: "Reset annotation",
    capture: "Value captured", repeat: "Other party repeated", confirm: "Repetition confirmed", conflict: "Conflict or correction",
    captured: "Captured, unverified", repeated: "Repeated, awaiting confirmation", confirmed: "Confirmed in the test", conflicting: "Conflicting", unavailable: "No evidence",
    repeat_value: "Repeat captured value", confirm_value: "Confirm callee repetition", verification_updated: "Value verification",
    verification_invalid_evidence: "Check the quote, speakers and message order. Changed evidence needs a new annotation.", verification_field_not_declared: "Field is not declared for verification in this scenario.", verification_not_available: "Annotation is unavailable in this state.",
    simulation_finished: "Test driver finished the run", emergency_stop: "Stopped by a human", off_topic_limit: "Off-topic redirect limit reached", off_topic_declined: "Human declined continuing the off-topic branch", approval_timeout: "Approval timed out", duration_limit: "Duration limit reached", server_restart: "Server restarted", server_shutdown: "Server stopped", account_disabled: "Account disabled",
    simulation_opening: "Test conversation started. Let's address the scenario objective.", continue_toward_goal: "Let's continue within the scenario's objective.",
    polite_refusal: "That action or disclosure is not permitted.", synthetic_disclosure: "Synthetic value supplied", action_simulated: "Action checked in simulation",
    preflight_confirmation_required: "Confirm preflight first.", stale_revision_or_preflight: "The revision changed. Validate and review preflight again.",
    instance_busy: "Another simulation is already active.", approval_not_pending: "This approval has already been resolved or expired.", idempotency_conflict: "Request ID was already used for another operation.",
    turn_not_available: "The agent cannot accept a turn in this state.", human_session_required: "A human web session is required.", invalid_request: "Check the required fields and format.",
    task_validation_failed: "Scenario is not ready. Fix validation issues.", dialogue_engine_missing: "Dialogue is disabled in this scenario.",
    field_expired: "This value has expired. Update it in the library.", field_review_due: "Confirm this value's accuracy in the library.",
    factsTitle:"Scenario facts", factsHelp:"Facts are stored in the scenario. Use the library for protected values. A new fact is forbidden to disclose until you explicitly select a mode.",
    factAdd:"Add fact", factEdit:"Edit fact", factDelete:"Delete fact", factApply:"Apply to draft", factCancel:"Cancel",
    factKey:"Fact key", factType:"Value type", factValue:"Fact value", factType_string:"Text", factType_number:"Number", factType_boolean:"Yes / no", factType_null:"No value (null)", factTrue:"Yes (true)", factFalse:"No (false)",
    factDefaultDeny:"Not added — disclosure forbidden", factOutput:"Expected output", factFollowup:"Written follow-up recipients",
    factRenameHelp:"Start with a Latin letter; use letters, digits, _ and -. Renaming moves disclosure, verification and follow-up references with their existing settings.",
    factKeyInvalid:"Use Latin letters, digits, _ and -, starting with a letter.", factKeyUsed:"Another fact already uses this key.", factNumberInvalid:"Enter a finite number with a decimal point. Store long identifiers as text to preserve precision.",
    factDeleteHelp:"Deleting removes this fact and its linked rules from the draft. Review written follow-up settings. Affected references:", factDeleteConfirm:"Delete fact and linked rules", factApplyFirst:"Apply or cancel the fact edit first.",
    verificationSelectHelp:"Select values for read-back and confirmation by the other party. This grants no disclosure permission and creates no verification evidence; evidence comes from the conversation log.",
    draftSession:"Session expired. Your draft remains in this tab. Sign in to the same account in another tab and retry saving.", accountChanged:"Another account is signed in. Draft was not submitted. Sign in to the original account and retry saving.",
    models: "Models", status: "Status",
    statusTitle: "Status and latency", statusContextLabel: "Context",
    statusContext_synthetic_test: "Synthetic test", statusContext_current_call: "Current call", statusContext_recent_5m: "Last 5 minutes", statusContext_recent_1h: "Last hour",
    statusPause: "Pause", statusResume: "Resume",
    statusPipeline: "Latency chain", statusPipelineLegend: "current / p95 / target; marker is target, colour shows over-target.",
    component_stt: "Speech recognition (STT)", component_llm: "Dialogue (LLM)", component_tts: "Speech synthesis (TTS)",
    voiceStateLabel: "State", voiceState_missing: "Not configured", voiceState_saved_untested: "Saved, not tested", voiceState_testing: "Testing", voiceState_tested: "Tested", voiceState_failed: "Failed", voiceState_active: "Active",
    voiceHealthLabel: "Check", voiceHealth_ok: "Working", voiceHealth_not_configured: "Not configured", voiceHealth_unsupported_source: "Unsupported source", voiceHealth_dns: "DNS failure", voiceHealth_connect: "Connection failed", voiceHealth_tls: "TLS failure", voiceHealth_auth: "Authentication failed", voiceHealth_protocol: "Protocol failure", voiceHealth_model: "Model unavailable", voiceHealth_capability: "Capability missing", voiceHealth_timeout: "Timed out",
    metric_stt_final: "STT final", metric_llm_first_token: "LLM first token", metric_llm_total: "LLM total", metric_tts_first_audio: "TTS first audio", metric_tts_total: "TTS total", metric_turn: "End-to-end turn",
    latencyCurrent: "current", latencyP95: "p95", latencyTarget: "target", latencyUnit: "ms", latencyEmpty: "No data",
    modelsTitle: "Models", modelsHelp: "Separate STT, LLM and TTS profiles. The token is write-only and is never shown after saving. Test and activation are separate steps.",
    modelConfigured: "Configured", modelNotConfigured: "Not configured", modelEdit: "Edit",
    sourceLabel: "Source", source_local_worker: "Local worker", source_local_endpoint: "Local endpoint", source_external_endpoint: "External endpoint",
    adapterLabel: "Adapter", modelIdLabel: "Model", baseUrlLabel: "Base URL", timeoutLabel: "Timeout, s", voiceLabel: "Voice (TTS)", tokenLabel: "API token (write-only)", tokenConfigured: "Token saved", tokenNotConfigured: "No token",
    saveProfile: "Save", testProfile: "Test", activateProfile: "Activate", voiceProfileSaved: "Profile saved and not tested.", voiceProfileActivated: "Profile activated.", voiceProfileNotTested: "Test the profile successfully first.", voiceNotConfigured: "Configure the profile first.",
    local_worker_must_not_have_url: "A local worker does not use a URL.", base_url_required: "Enter a Base URL.", invalid_base_url: "Enter a valid Base URL.", local_endpoint_must_be_loopback_http: "A local endpoint must be loopback http.", secret_header_not_allowed: "Secret headers are not allowed — use the token field.", invalid_header_value: "Invalid header value.", credential_required_for_external_endpoint: "An external endpoint requires an API token.", profile_not_configured: "Configure the profile first.", profile_not_tested: "Test the profile successfully first.",
    voicesTitle: "Voices", voicesHelp: "Voice profiles: create a profile, add a sample (file or recording), verify recognition and activate. Source recordings and derived data stay local.",
    voiceName: "Name", voiceConsent: "I confirm the right to use this voice", voiceCreate: "Create profile",
    voiceAddReference: "Add sample", voiceRecord: "Record", voiceStopRecording: "Stop recording", voiceVerify: "Verify", voicePlay: "Play", voiceActivate: "Activate", voiceDelete: "Delete",
    voiceActive: "Active", voiceInactive: "Inactive", voiceNoReferences: "No samples", voiceQualityIssues: "Issues: ",
    voiceReferenceStatus_draft: "Draft", voiceReferenceStatus_verified: "Verified", voiceReferenceStatus_failed: "Failed",
    voiceNameRequired: "Enter a profile name.", voiceReferenceRequired: "Choose or record a sample.",
    language: "Language", voiceCreateTitle: "New voice profile", voiceLocale: "Language", voiceFile: "WAV/WebM file", voiceTranscript: "Sample transcript",
    voiceTranscriptHint: "What did you read?", voiceRecordHint: "Press Record and read aloud for 1–30 seconds. For example: “Hello, this is a test message for checking my voice.” Provide the transcript you read so it can be verified.",
    voiceRecording: "Recording", voiceFakeSttWarning: "A test STT (stub) is active: sample verification compares the recording against a dummy text and always fails. Configure a real STT under Models.",
    voicePromptLanguage: "Recording language",
    voiceStepRecord: "Recording", voiceStepSamples: "Samples", voiceStepActivate: "Activation", voiceUpload: "or upload a file",
    callMetricsTitle: "Call metrics", callMetricsEmpty: "Waiting for the first reply",
    callMetricsOffline: "Dashboard connection lost", callMetricsLive: "Updates every second",
    callMetricSession: "Call / turn", callMetricTime: "Time", callMetricFirst: "To first PCM",
    callMetricBuffer: "Synthesis and buffer", callMetricInput: "Input", callMetricOutput: "Reply",
    callMetricEnd: "Final", callMetricProfiles: "Profiles", callMetricListening: "Listening",
    callMetricStt: "Transcribing", callMetricLlm: "Generating a reply", callMetricTts: "Synthesizing",
    callMetricPlayback: "Playing audio", callMetricPaused: "Paused", callMetricFinished: "Finished",
    telephonyTitle: "Telephony", telephonyHelp: "SIP profile and registration. The password is write-only.", telephonyFormTitle: "SIP profile", telephonyCheck: "Check registration", telephonyRegistration: "Registration",
    nameLabel: "Name", hostLabel: "Host", portLabel: "Port", usernameLabel: "Username", callerIdLabel: "Caller ID", transportLabel: "Transport",
    registration_registered: "registered", registration_unregistered: "not registered", registration_not_configured: "not configured", registration_unreachable: "Asterisk unreachable", registration_unknown: "unknown",
    telnyxCallerId: "Caller ID", telnyxOutboundProfile: "Outbound profile", telnyxRefreshPlan: "Update plan",
    telnyxTitle: "Telnyx integration", telnyxHelp: "Paste the Telnyx API key: the system checks balance, numbers and Caller ID, outbound voice profile, SIP connection and regulatory requirements (KYC).", telnyxToken: "Telnyx API key", telnyxTokenStored: "Token stored — paste a new one to replace", telnyxSave: "Save token", telnyxCheck: "Check integration", telnyxNotConfigured: "Not configured", telnyxReady: "Ready", telnyxNotReady: "Not ready", telnyxTokenRequired: "Paste the Telnyx API key.", telnyxChecking: "Checking…", telnyxBalance: "Balance",
    integrationAdd: "Add integration", integrationChoose: "Which integration to add?", integrationSip: "SIP (login and password)", integrationTelnyx: "Telnyx", integrationEmpty: "No integrations configured. Add the first one.", integrationSipName: "SIP connection", integrationCancel: "Cancel", integrationRemove: "Remove integration", integrationAddHint: "Ready integrations: a SIP provider with login/password or Telnyx with an API key.",
    supervisionTitle: "Call supervision", supervisionRefresh: "Refresh", supervisionEmpty: "No active calls.", supervisionLive: "live", supervisionPaused: "paused", supervisionTurns: "turns", supervisionPause: "Pause", supervisionResume: "Resume", supervisionStop: "Stop",
    supervisionScenario: "Call scenario (preflight)", supervisionLatest: "Latest confirmed", supervisionApply: "Apply", supervisionNoSnapshots: "No confirmed preflight", supervisionCurrent: "Current", supervisionStale: "stale", supervisionExplicit: "selected",
    telnyxProvision: "Set up SIP from Telnyx", telnyxPlanTitle: "Proposed changes", telnyxApply: "Apply", telnyxBlockers: "Missing:",
    voiceActivateNeedsVerified: "Add and verify a sample first.",
    verified_reference_required: "A verified voice sample is required.", consent_required: "Consent is required.",
    reference_transcript_required: "Provide the sample transcript for verification.", invalid_audio: "Could not read the audio.",
    unsupported_audio_format: "Only WAV/WebM PCM is supported.", voice_profile_not_found: "Voice profile not found.",
    voice_reference_not_found: "Voice sample not found.",
    voiceIssue_too_short: "too short", voiceIssue_too_long: "too long", voiceIssue_clipping: "clipping",
    voiceIssue_too_quiet: "too quiet", voiceIssue_mostly_silence: "mostly silence",
    voiceMatch: "match with the read text", voiceFailReason: "Reason", voiceFailUnknown: "speech was not recognized", voiceRecognized: "Recognized",
    loopbackTitle: "Audio loopback (diagnostic)", loopbackHelp: "Upload a WAV utterance: STT → LLM → TTS with the active profiles. No telephony.",
    loopbackRun: "Run loopback", loopbackRecord: "Record and run", loopbackTranscript: "Transcript", loopbackReply: "Reply", loopbackLatency: "Total",
    stt_not_active: "Activate an STT profile first.", llm_not_active: "Activate an LLM profile first.", tts_not_active: "Activate a TTS profile first.", stt_failed: "STT failed.", llm_failed: "LLM failed.", tts_failed: "TTS failed.",
    readinessTitle: "Readiness", readiness_can_create_tasks: "can create tasks", readiness_can_run_dry_run: "can run dry-run", readiness_can_call: "can call", configure: "Configure",
    readinessHint: "STT/LLM/TTS/dialogue are in Models, voice in Voices, telephony in Telephony; exception templates and retention are configured inside a scenario.",
    readiness_core: "Core", readiness_stt: "STT", readiness_tts: "TTS", readiness_llm: "LLM", readiness_dialogue: "Dialogue", readiness_voice: "Voice", readiness_telephony: "Telephony", readiness_exception_templates: "Exception templates", readiness_privacy_defaults: "Privacy defaults",
    readinessState_ready: "ready", readinessState_missing: "not configured", readinessState_active: "active", readinessState_needs_choice: "needs choice", readinessState_saved_untested: "saved, not tested", readinessState_tested: "tested", readinessState_failed: "failed",
    readinessState_placeholder: "placeholder", readinessState_unregistered: "not registered", readinessState_unreachable: "unreachable", readinessState_unknown: "unknown", readinessState_configured: "configured",
    modelPlaceholder: "placeholder — not counted as configured", componentPlaceholder: "Test placeholder: not counted as configured.",
    remote_llm_data_boundary: "The LLM is an external endpoint: callee speech is sent to a remote service until inbound redaction is implemented.",
  }
};
const $ = id => document.getElementById(id);
let language = localStorage.getItem("aidovox_ui_language") === "en" ? "en" : "ru";
const t = key => messages[language][key] || messages.en[key] || key;
let csrf = null, setup = false, task = null, snapshot = null, call = null, dirty = false;
let confirmedSnapshotId = null, discoverySnapshotId = null, nextDiscoveryAt = 0, discoveryUntil = 0;
const DISCOVERY_INTERVAL_MS = 2000, DISCOVERY_WINDOW_MS = 10 * 60 * 1000;
let startKey = null, turnRequest = null, lastEvent = 0, polling = false, activeId = null;
let administrator=false;
let sessionEpoch = 0, currentAccount = null, currentUsername = null;
let evidenceDraft = null, evidenceRequest = null;
let editVersion = 0, validated = false, editorIssues = [], advancedEditor = false;
let catalog = null, participantAnchor = null, participantReset = false;
let factDraft = null, deletingFact = null;
let outputDraft = null, deletingOutput = null, inheritRetention = false;
const busyButtons = new Set();
const terminal = c => c && ["completed", "failed", "cancelled"].includes(c.state);
const note = key => { $("message").dataset.i18n = key; $("message").textContent = t(key); };
const clearMessage = () => { delete $("message").dataset.i18n; $("message").textContent = ""; };

function translate() {
  document.documentElement.lang = language;
  document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
  $("language-code").textContent = language.toUpperCase();
  window.Workspace?.translate();
  $("auth-title").textContent = t(setup ? "setup" : "login");
  $("auth-submit").textContent = t(setup ? "setup" : "login");
  Library.translate();
  if (call) { drawOptions(); drawCall(true); }
  if (task) { drawEditor(); showIssues(editorIssues); if (snapshot) drawPreflight(); }
}

async function api(path, body, method = body === undefined ? "GET" : "POST") {
  const epoch = sessionEpoch;
  const response = await fetch(path, { method, credentials: "same-origin", headers: {
    ...(body !== undefined ? {"Content-Type": "application/json"} : {}),
    ...(csrf ? {"X-CSRF-Token": csrf} : {})
  }, ...(body !== undefined ? {body: JSON.stringify(body)} : {}) });
  const data = response.status === 204 ? null : await response.json();
  if (epoch !== sessionEpoch) throw new Error("stale_session");
  if (!response.ok) {
    const detail = data?.detail;
    const error = new Error(typeof detail === "object" ? detail?.code || "invalid_request" : detail || `HTTP ${response.status}`);
    error.status = response.status;
    if (detail?.fields && typeof detail.fields === "object") error.fields = detail.fields;
    error.issues = detail?.issues?.map(issue => ({...issue, path:issue.path.replace(/^body\.(?:document\.)?/, "")}));
    throw error;
  }
  return data;
}

async function run(fn, button) {
  if (button && busyButtons.has(button)) return;
  if (button) { busyButtons.add(button); button.disabled = true; }
  updateButtons();
  clearMessage();
  try { await fn(); }
  catch (error) {
    if (error.message === "stale_session") return;
    $("message").textContent = `${t("error")}: ${t(error.message)}`;
    if (error.issues) showIssues(error.issues);
    if (error.status === 401) { if (task && dirty) note("draftSession"); else await showLogin(); }
  } finally { if (button) { busyButtons.delete(button); button.disabled = false; } updateButtons(); }
}

async function refreshSession() {
  const me=await api("/auth/me");
  if(me.account.id !== currentAccount) throw new Error("accountChanged");
  csrf=me.csrf_token;
}

const ROUTE_FOR_VIEW = {
  "task-list": "tasks", editor: "tasks", "preflight-panel": "tasks", "call-panel": "tasks",
  "result-panel": "tasks", "history-panel": "history", "library-panel": "library",
  "models-panel": "models", "status-panel": "status", "voices-panel": "voices", "telephony-panel": "telephony",
};

function setActiveRoute(view) {
  const route = ROUTE_FOR_VIEW[view];
  document.querySelectorAll("nav [data-route]").forEach(button => {
    if (button.dataset.route === route) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
}

// The address keeps the current screen so a page refresh reopens it (see restoreRoute).
const HASH_FOR_VIEW = {
  "task-list": "tasks", "result-panel": "tasks", "history-panel": "history", "models-panel": "models",
  "status-panel": "status", "telephony-panel": "telephony", "voices-panel": "voices",
};
function routeHash(view) {
  if (view === "library-panel") return null;
  if (view === "editor") return task?.id ? "#task-" + task.id : "#tasks";
  if (view === "preflight-panel") return snapshot?.id ? "#preflight-" + snapshot.id : null;
  if (view === "call-panel") return call?.id ? "#run-" + call.id : null;
  const route = window.Workspace?.routeName?.(view) || HASH_FOR_VIEW[view];
  return route ? "#" + route : null;
}
function rememberRoute(view) {
  const hash = routeHash(view);
  if (hash && window.location && window.history?.replaceState && window.location.hash !== hash)
    window.history.replaceState(null, "", hash);
}
async function restoreRoute(hash) {
  const [, name, id] = hash.match(/^#([a-z]+)(?:-([\w-]+))?$/) || [];
  if (!name) return false;
  const admin = ["wizard", "assistant", "agents", "storage", "monitor", "balances"];
  if (admin.includes(name) && !administrator) return false;
  if (name === "library" && ["fields", "groups", "people"].includes(id)) { await Library.open(id); return true; }
  if (name === "preflight" && id) { await openPreflight(id); return true; }
  if (name === "task" && id) { task = await api(`/api/tasks/${encodeURIComponent(id)}`); editTask(); return true; }
  if (name === "run" && id) { await openCall(id); return true; }
  if (id) return false;
  if (name === "calls") { await window.Workspace?.home(); return true; }
  if (name === "tasks") { await loadTasks(); return true; }
  if (name === "history") { await loadHistory(); return true; }
  if (name === "models") { await loadModels(); return true; }
  if (name === "status") { await loadStatus(); return true; }
  if (name === "telephony") { await loadTelephony(); return true; }
  if (name === "voices") { await loadVoices(); return true; }
  return Boolean(await window.Workspace?.route(name));
}

function show(view) {
  if (view !== "library-panel" && Library.hasChanges()) { note("unsaved"); return; }
  const from = window.location?.hash || "";
  if (view !== "library-panel") {
    Library.reset();
    if (window.location?.hash.startsWith("#library-")) window.history.replaceState(null, "", window.location.pathname);
  }
  setActiveRoute(view);
  window.Workspace?.view(view, from);
  for (const id of ["task-list", "editor", "preflight-panel", "call-panel", "result-panel", "history-panel", "library-panel", "models-panel", "status-panel", "telephony-panel", "voices-panel"]) $(id).hidden = id !== view;
  $("active-strip").hidden = !activeId || view === "call-panel";
  rememberRoute(view);
}

async function showLogin() {
  administrator=false;
  sessionEpoch += 1;
  window.Workspace?.reset();
  Library.reset();
  csrf = null; currentAccount = null; call = null; activeId = null; lastEvent = 0;
  task = null; snapshot = null; confirmedSnapshotId = null; dirty = false; startKey = null; turnRequest = null;
  discoverySnapshotId = null; nextDiscoveryAt = 0; discoveryUntil = 0;
  editVersion += 1; validated = false; editorIssues = []; advancedEditor = false;
  catalog = null; participantAnchor = null; participantReset = false;
  factDraft = null; deletingFact = null; outputDraft = null; deletingOutput = null; inheritRetention = false;
  for (const id of ["scenario-form", "draft-summary", "draft-status", "preflight-summary", "preflight-actions"]) $(id).replaceChildren();
  evidenceDraft = null; evidenceRequest = null; $("evidence-quote").value = "";
  for (const id of ["verification-list", "result-verification", "evidence-field", "evidence-event"]) $(id).replaceChildren();
  for (const id of ["document", "coaching", "callee", "amount"]) $(id).value = "";
  for (const id of ["tasks", "history", "call-transcript", "preflight-fields", "preflight-details", "approval-text", "task-title", "transcript", "result", "result-summary", "result-events", "issues", "field-ref", "action-ref"]) $(id).replaceChildren();
  $("auth-form").reset(); $("confirm-check").checked = false;
  $("workspace").hidden = true; $("logout").hidden = $("account-menu").hidden = true; $("account-menu").open = false; $("username").textContent = "";
  const status = await api("/auth/bootstrap/status");
  setup = status.required;
  $("setup-label").hidden = !setup;
  $("setup-help").hidden = !setup;
  $("setup-confirm-label").hidden = !setup;
  const fields = $("auth-form").elements;
  fields.setup_token.required = setup;
  fields.confirm_password.required = setup;
  fields.password.autocomplete = setup ? "new-password" : "current-password";
  $("auth-panel").hidden = false;
  translate();
}

async function signedIn(me) {
  administrator=me.account.role==="administrator";
  csrf = me.csrf_token; currentAccount = me.account.id; currentUsername = me.account.username;
  $("username").textContent = me.account.username;
  $("user-role").dataset.i18n = administrator ? "roleAdministrator" : "roleUser";
  $("user-role").textContent = t($("user-role").dataset.i18n);
  $("auth-panel").hidden = true; $("workspace").hidden = false; $("logout").hidden = $("account-menu").hidden = false;
  try { catalog = await api("/api/identity-catalog"); }
  catch (error) { if (error.status === 401 || error.message === "stale_session") throw error; }
  const hash = window.location?.hash || "";
  if (hash && window.Workspace) await window.Workspace.lines();
  let restored = false;
  try { restored = await restoreRoute(hash); }
  catch (error) { if (error.status === 401 || error.message === "stale_session") throw error; }
  if (!restored) { if (window.Workspace) await window.Workspace.home(); else await loadTasks(); }
  const history = await api("/api/simulations");
  activeId = history.find(item => !["completed", "failed", "cancelled"].includes(item.state))?.id || null;
  $("active-strip").hidden = !activeId;
}

async function openPreflight(id) {
  if (dirty || Library.hasChanges()) { note("unsaved"); return; }
  const version = ++editVersion;
  const result = await api(`/api/preflights/${encodeURIComponent(id)}`);
  if (version !== editVersion || dirty || Library.hasChanges()) return;
  task = result.task; editTask(); snapshot = result.snapshot;
  startKey = crypto.randomUUID(); drawPreflight(); show("preflight-panel"); updateButtons();
}

function card(parent, label, open) {
  const row = document.createElement("div"); row.className = "card";
  const text = document.createElement("div"); text.textContent = label;
  const button = document.createElement("button"); button.textContent = t("open"); button.dataset.i18n = "open";
  button.addEventListener("click", () => run(open, button));
  row.append(text, button); parent.append(row);
}

function taskCard(parent, item, open) {
  const row = document.createElement("button"); row.type = "button"; row.className = "card task-card";
  const text = document.createElement("div"), title = document.createElement("strong"), digest = document.createElement("small");
  title.textContent = item.title;
  digest.textContent = [item.recipient || t("taskNoTarget"), item.phone, `${t("taskRevision")} ${item.current_revision}`].filter(Boolean).join(" · ");
  text.append(title, digest);
  const pill = document.createElement("span");
  pill.className = "pill " + (item.confirmed ? "ok" : "idle"); pill.textContent = t(item.confirmed ? "taskConfirmed" : "taskDraft");
  const chevron = document.createElement("span"); chevron.className = "chevron"; chevron.setAttribute("aria-hidden", "true"); chevron.textContent = "›";
  row.append(text, pill, chevron);
  row.addEventListener("click", () => run(open, row));
  parent.append(row);
}

async function loadTasks() {
  const version = editVersion;
  const tasks = await api("/api/tasks");
  if (version !== editVersion) return;
  $("tasks").replaceChildren();
  if (!tasks.length) $("tasks").textContent = t("noTasks");
  tasks.forEach(item => taskCard($("tasks"), item, async () => {
    if (dirty || Library.hasChanges()) { note("unsaved"); return; }
    const version = editVersion, next = await api(`/api/tasks/${item.id}`);
    if (version !== editVersion) return;
    task = next; editTask();
  }));
  loadReadiness().catch(() => {});
  show("task-list");
}

const READINESS_ROUTE = {
  stt: "models", llm: "models", tts: "models", dialogue: "models", voice: "voices",
  telephony: "telephony", exception_templates: "tasks", privacy_defaults: "tasks",
};

async function openRoute(route) {
  if (route === "models") await loadModels();
  else if (route === "voices") await loadVoices();
  else if (route === "status") await loadStatus();
  else if (route === "telephony") await loadTelephony();
  else if (route === "tasks") await openFirstScenario();
}

async function openFirstScenario() {
  const tasks = await api("/api/tasks");
  if (!tasks.length) { await loadTasks(); return; }
  const version = editVersion, next = await api(`/api/tasks/${tasks[0].id}`);
  if (version !== editVersion) return;
  task = next; editTask(); show("editor");
}

function renderReadiness(report) {
  const parent = $("readiness"); parent.replaceChildren();
  const capabilities = ["can_create_tasks", "can_run_dry_run", "can_call"]
    .filter(key => report[key])
    .map(key => t("readiness_" + key));
  const heading = document.createElement("p");
  heading.textContent = `${t("readinessTitle")}: ${capabilities.join(", ")}`;
  parent.append(heading);
  const list = document.createElement("div"); list.className = "readiness-list";
  for (const item of report.components) {
    const row = document.createElement("div"); row.className = "readiness-row";
    const name = document.createElement("span"); name.textContent = t("readiness_" + item.component);
    const route = READINESS_ROUTE[item.component];
    const actionable = Boolean(route) && item.state !== "ready" && item.state !== "active";
    const state = document.createElement(actionable ? "button" : "span");
    state.className = "badge " + (item.state === "ready" || item.state === "active" ? "ok" : item.state === "missing" ? "" : "warn") + (actionable ? " badge-link" : "");
    state.textContent = t("readinessState_" + item.state);
    if (actionable) {
      state.title = `${t("configure")}: ${t("readiness_" + item.component)}`;
      state.onclick = () => run(() => openRoute(route), state);
    }
    row.append(name, state);
    list.append(row);
  }
  parent.append(list);
  const hint = document.createElement("p"); hint.className = "muted"; hint.textContent = t("readinessHint");
  parent.append(hint);
  for (const warning of report.warnings || []) {
    const line = document.createElement("p");
    line.className = "badge warn";
    line.textContent = t(warning);
    parent.append(line);
  }
}

async function loadReadiness() {
  const report = await api("/api/readiness");
  if (!report || !Array.isArray(report.components)) return;
  renderReadiness(report);
}

function editTask() {
  factDraft = null; deletingFact = null; outputDraft = null; deletingOutput = null; inheritRetention = false;
  editVersion += 1; validated = false; editorIssues = [];
  snapshot = null; startKey = null; dirty = false; $("confirm-check").checked = false;
  $("task-title").textContent = `${task.title} · ${task.revision}`;
  $("document").value = JSON.stringify(task.document, null, 2);
  participantAnchor = participantIds(task.document); participantReset = false;
  $("issues").replaceChildren(); $("preflight").disabled = true; drawEditor(); show("editor"); updateButtons();
}

function showIssues(issues) {
  editorIssues = issues;
  $("issues").replaceChildren();
  let doc=task?.document;
  try { doc=documentDraft(); } catch { /* Invalid JSON keeps the saved labels. */ }
  issues.forEach(issue => {
    const li = document.createElement("li"), link = document.createElement("button");
    const field = doc && TaskEditor.fields(doc).filter(item => issue.path === item.path || issue.path.startsWith(item.path + ".")).sort((a,b) => b.path.length - a.path.length)[0];
    const identityField = task && issue.path.startsWith("disclosure.participants.") && disclosureItem(task.document, "fields", issue.path.slice("disclosure.".length));
    link.type = "button"; link.className = "issue-link";
    link.textContent = `${identityField ? `${identityField.label} · ${catalog.people.find(p=>p.id===identityField.person_id)?.display_name || issue.path}` : field?.[language] || issue.path}: ${t(issue.code) === issue.code ? issue.message || issue.code : t(issue.code)}`;
    link.onclick = () => {
      show("editor");
      if (field || /^(retention|output|written_followup)(\.|$)/.test(issue.path)) {
        try {
          openFormEditor();
          const path=field?.path || (issue.path.startsWith("retention")?"retention.mode":issue.path.startsWith("output")?"output.fields":"written_followup.channels");
          const control = Array.from($("scenario-form").querySelectorAll("*")).find(item => item.dataset?.path === path);
          if (control) { revealControl(control); control.focus(); return; }
        } catch { /* Invalid imports remain available in the full JSON editor. */ }
      }
      advancedEditor = true; setEditorMode(); $("document").focus();
    };
    li.append(link); $("issues").append(li);
  });
  drawSectionStatus();
}

function documentDraft() {
  try {
    const value = JSON.parse($("document").value);
    if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error();
    return value;
  }
  catch { throw new Error("invalidJson"); }
}

function invalidateDraft() {
  for (const fold of document.querySelectorAll(".prompt-preview[open]"))fold.open=false;
  clearMessage();
  editVersion += 1; dirty = true; validated = false; editorIssues = [];
  snapshot = null; startKey = null; $("confirm-check").checked = false;
  $("preflight").disabled = true; $("issues").replaceChildren();
  $("draft-status").textContent = t("draftDirty"); drawSectionStatus(); updateButtons();
}

function setEditorMode() {
  $("scenario-form").hidden = advancedEditor; $("json-editor").hidden = !advancedEditor;
  $("editor-mode").textContent = t(advancedEditor ? "formEditor" : "advancedEditor");
  $("editor-mode").dataset.i18n = advancedEditor ? "formEditor" : "advancedEditor";
}

function openFormEditor() {
  reconcileParticipants(); advancedEditor = false;
  try { drawEditor(); }
  catch (error) { advancedEditor = true; setEditorMode(); throw error; }
}

function participantIds(doc) {
  return Object.fromEntries(["caller", "represented_party"].map(role => [role, doc.participants?.[role]?.person_profile_id ?? null]));
}

// Compare against the last applied draft, not just the last saved revision.
// Reselecting grants after an acknowledged change must not clear them again.
function reconcileParticipants() {
  let doc = documentDraft();
  const next = participantIds(doc), previous = participantAnchor || participantIds(task.document);
  const changed = Object.keys(next).filter(role => next[role] !== previous[role]);
  for (const role of changed) doc = TaskEditor.resetParticipant(doc, role, next[role]);
  participantAnchor = next;
  if (!changed.length) return false;
  $("document").value = JSON.stringify(doc, null, 2);
  invalidateDraft(); participantReset = true; note("participantReset");
  return true;
}

function applyDraft(doc) {
  $("document").value = JSON.stringify(doc, null, 2);
  invalidateDraft(); drawEditor();
}

// In-app confirmation dialog instead of the browser's native confirm().
function askConfirm(message, { title, ok, danger = false } = {}) {
  return new Promise(resolve => {
    const ru = language === "ru", previous = document.activeElement;
    const backdrop = document.createElement("div"); backdrop.className = "modal-backdrop confirm-backdrop";
    const dialog = document.createElement("div"); dialog.className = "modal confirm-modal";
    dialog.setAttribute("role", "alertdialog"); dialog.setAttribute("aria-modal", "true");
    const heading = document.createElement("h2"); heading.id = "confirm-title"; heading.textContent = title || (ru ? "Подтвердите действие" : "Please confirm");
    const body = document.createElement("p"); body.className = "modal-body"; body.id = "confirm-text"; body.textContent = message;
    dialog.setAttribute("aria-labelledby", heading.id); dialog.setAttribute("aria-describedby", body.id);
    const actions = document.createElement("div"); actions.className = "actions";
    const cancel = document.createElement("button"); cancel.type = "button"; cancel.textContent = ru ? "Отмена" : "Cancel";
    const accept = document.createElement("button"); accept.type = "button"; accept.className = danger ? "danger" : "primary";
    accept.textContent = ok || (ru ? "Подтвердить" : "Confirm");
    actions.append(cancel, accept); dialog.append(heading, body, actions); backdrop.append(dialog);
    const onKey = event => {
      if (event.key === "Escape") { event.preventDefault(); done(false); }
      else if (event.key === "Tab") { event.preventDefault(); (document.activeElement === accept ? cancel : accept).focus(); }
    };
    function done(value) {
      document.removeEventListener("keydown", onKey, true); backdrop.remove();
      if (previous && previous.focus) previous.focus();
      resolve(value);
    }
    cancel.onclick = () => done(false); accept.onclick = () => done(true);
    backdrop.addEventListener("click", event => { if (event.target === backdrop) done(false); });
    document.addEventListener("keydown", onKey, true);
    document.body.append(backdrop); accept.focus();
  });
}

function pickerControl(parent, id, labelText, tag = "select") {
  const label = document.createElement("label"), caption = document.createElement("span"), control = document.createElement(tag);
  caption.textContent = labelText; control.id = id; label.append(caption, control); parent.append(label);
  return control;
}

function pickerOption(select, value, text, disabled = false) {
  const option = document.createElement("option"); option.value = value; option.textContent = text; option.disabled = disabled; select.append(option);
}

function drawParticipants(parent, doc) {
  const owner = catalog?.people.find(p => p.id === doc.participants?.caller?.person_profile_id);
  summaryLine(parent, t("callerPerson"), owner?.display_name || doc.participants?.caller?.person_profile_id || "—");
  if (participantReset) { const warning = document.createElement("p"); warning.className = "notice"; warning.textContent = t("participantReset"); parent.append(warning); }
  const refresh = document.createElement("button"); refresh.type = "button"; refresh.textContent = t("catalogLoad");
  refresh.onclick = () => run(async () => { catalog = await api("/api/identity-catalog"); if (task) drawEditor(); }, refresh);
  parent.append(refresh);
  if (!catalog) { summaryLine(parent, t("participantsLabel"), t("catalogUnavailable")); return; }
  const select = pickerControl(parent, "participant-represented", t("representedPerson"));
  select.dataset.path = "participants.represented_party.person_profile_id";
  pickerOption(select, "", t("selfOnly"));
  for (const person of catalog.people.filter(p => p.kind === "represented")) pickerOption(select, person.id, person.display_name);
  const current = doc.participants?.represented_party?.person_profile_id || "";
  if (current && !catalog.people.some(p => p.id === current && p.kind === "represented")) pickerOption(select, current, `${t("missingPerson")}: ${current}`, true);
  select.value = current;
  const help = document.createElement("p"); help.textContent = t("participantChangeHelp"); parent.append(help);
  const apply = document.createElement("button"); apply.type = "button"; apply.textContent = t("changePerson"); apply.disabled = true;
  select.onchange = () => { apply.disabled = select.value === current; };
  apply.onclick = () => {
    if (select.value === current) return;
    const draft = documentDraft(); draft.participants.represented_party.person_profile_id = select.value || null;
    $("document").value = JSON.stringify(draft, null, 2);
    reconcileParticipants(); drawEditor();
  };
  parent.append(apply);
}

function drawDataPicker(parent, doc, role) {
  const personId = doc.participants?.[role]?.person_profile_id;
  if (!personId) return;
  const group = document.createElement("fieldset"), legend = document.createElement("legend");
  legend.textContent = `${t(role === "caller" ? "callerPerson" : "representedPerson")}: ${catalog.people.find(p => p.id === personId)?.display_name || t("missingPerson")}`;
  group.append(legend); parent.append(group);
  const items = ["fields", "groups"].flatMap(type => catalog[type].filter(item => item.person_id === personId).map(item => ({...item, type})));
  if (!items.length) { const empty = document.createElement("p"); empty.textContent = t("catalogEmpty"); group.append(empty); return; }
  const search = pickerControl(group, `data-search-${role}`, t("dataSearch"), "input"); search.type = "search";
  const select = pickerControl(group, `data-item-${role}`, t("dataItem"));
  const preview = document.createElement("p"); preview.id = `data-preview-${role}`; preview.setAttribute("aria-live", "polite"); group.append(preview);
  const mode = pickerControl(group, `data-mode-${role}`, t("dataMode"));
  pickerOption(mode, "", t("chooseMode"));
  for (const value of ["allowed", "requires_approval", "forbidden"]) pickerOption(mode, value, t(value));
  const add = document.createElement("button"); add.id = `data-add-${role}`; add.type = "button"; add.textContent = t("addData"); add.disabled = true; group.append(add);
  const selected = () => items.find(item => `${item.type}:${item.id}` === select.value);
  const update = () => {
    const item = selected();
    preview.textContent = !item ? t("metadataOnly") : item.type === "groups" ? `${t("groupMembers")}: ${item.field_ids.map(id => catalog.fields.find(f => f.id === id && f.person_id === personId)?.label || t("missingData")).join(" · ") || t("emptyGroup")}` : `${item.label} · ${item.field_type}${item.expires_at ? ` · ${item.expires_at}` : ""}`;
    add.disabled = !item || !mode.value || (item.type === "groups" && !item.field_ids.length);
  };
  const filter = () => {
    select.replaceChildren(); pickerOption(select, "", t("chooseItem"));
    const query = search.value.trim().toLocaleLowerCase();
    const matches = items.filter(item => [item.label, item.name, item.field_type, item.reference_key, ...(item.search_tags || [])].filter(Boolean).join(" ").toLocaleLowerCase().includes(query));
    for (const item of matches) pickerOption(select, `${item.type}:${item.id}`, `${t(item.type === "groups" ? "groupLabel" : "fieldLabel")}: ${item.name || item.label} · ${item.reference_key}${item.type === "groups" && !item.field_ids.length ? ` · ${t("emptyGroup")}` : ""}`, item.type === "groups" && !item.field_ids.length);
    select.value = ""; update(); if (!matches.length) preview.textContent = t("noMatches");
  };
  search.oninput = filter; select.onchange = update; mode.onchange = update;
  add.onclick = () => { const item = selected(); if (!add.disabled && item) applyDraft(TaskEditor.selectDisclosure(documentDraft(), catalog, role, item.type, item.id, mode.value)); };
  filter();
}

function dataButton(parent, id, key, action, disabled = false) {
  const button=document.createElement("button"); button.id=id; button.type="button";
  button.textContent=t(key); button.onclick=action; button.disabled=disabled; parent.append(button); return button;
}

function drawFacts(parent, doc) {
  const panel=document.createElement("fieldset"), legend=document.createElement("legend");
  legend.textContent=t("factsTitle"); panel.append(legend); parent.append(panel);
  const help=document.createElement("p"); help.textContent=t("factsHelp"); panel.append(help);
  const entries=Object.entries(doc.context?.facts || {});
  if(!entries.length) summaryLine(panel,t("factsTitle"),t("noEntries"));
  for(const [index,[key,value]] of entries.entries()) {
    const row=document.createElement("div"); row.className="card"; panel.append(row);
    summaryLine(row,key,JSON.stringify(value));
    const mode=pickerControl(row,`fact-mode-${index}`,t("dataMode"));
    pickerOption(mode,"",t("factDefaultDeny"));
    for(const item of ["allowed","requires_approval","forbidden"]) pickerOption(mode,item,t(item));
    mode.value=doc.disclosure?.fields?.find(item=>item?.ref===`context.facts.${key}`)?.mode || "";
    mode.disabled=!!factDraft;
    mode.onchange=()=>run(()=>applyDraft(TaskEditor.setFactDisclosure(documentDraft(),key,mode.value)));
    dataButton(row,`fact-edit-${index}`,"factEdit",()=>{
      factDraft={oldKey:key,key,type:value===null?"null":typeof value,value:value===null?"":String(value)};
      deletingFact=null; invalidateDraft(); drawEditor();
    },!!factDraft);
    dataButton(row,`fact-delete-${index}`,"factDelete",()=>{deletingFact=key;drawEditor();},!!factDraft);
  }
  dataButton(panel,"fact-add","factAdd",()=>{
    factDraft={oldKey:null,key:"",type:"string",value:""}; deletingFact=null; invalidateDraft(); drawEditor();
  },!!factDraft);
  if(deletingFact !== null && Object.hasOwn(doc.context?.facts || {},deletingFact)) {
    const counts=TaskEditor.factUsage(doc,deletingFact), preview=document.createElement("p"); preview.id="fact-delete-impact";
    preview.textContent=`${t("factDeleteHelp")} ${deletingFact}: ${t("disclosureReview")} ${counts.disclosure} · ${t("verificationFields")} ${counts.verification} · ${t("factFollowup")} ${counts.followup}`; panel.append(preview);
    dataButton(panel,"fact-delete-confirm","factDeleteConfirm",()=>{const next=TaskEditor.removeFact(documentDraft(),deletingFact);deletingFact=null;applyDraft(next);});
    dataButton(panel,"fact-delete-cancel","factCancel",()=>{deletingFact=null;drawEditor();});
  }
  if(!factDraft) return;
  const edit=document.createElement("fieldset"), title=document.createElement("legend"); title.textContent=t("factEdit"); edit.append(title); panel.append(edit);
  const key=pickerControl(edit,"fact-key",t("factKey"),"input"); key.value=factDraft.key;
  key.oninput=()=>{factDraft.key=key.value;invalidateDraft();};
  const hint=document.createElement("p");hint.textContent=t("factRenameHelp");edit.append(hint);
  const type=pickerControl(edit,"fact-type",t("factType"));
  for(const name of ["string","number","boolean","null"]) pickerOption(type,name,t(`factType_${name}`)); type.value=factDraft.type;
  type.onchange=()=>{factDraft.type=type.value;if(type.value==="boolean" && !["true","false"].includes(factDraft.value)) factDraft.value="false";invalidateDraft();drawEditor();};
  const value=pickerControl(edit,"fact-value",t("factValue"),factDraft.type==="boolean"?"select":"textarea");
  if(factDraft.type==="boolean") {pickerOption(value,"false",t("factFalse"));pickerOption(value,"true",t("factTrue"));}
  value.value=factDraft.value; value.disabled=factDraft.type==="null";
  value.oninput=()=>{factDraft.value=value.value;invalidateDraft();}; value.onchange=value.oninput;
  const apply=dataButton(edit,"fact-apply","factApply",()=>run(()=>{
    const next=TaskEditor.changeFact(documentDraft(),factDraft.oldKey,factDraft.key,factDraft.type,factDraft.value);
    factDraft=null;applyDraft(next);
  },apply));
  dataButton(edit,"fact-cancel","factCancel",()=>{factDraft=null;drawEditor();updateButtons();});
}

function drawOutputFields(parent, doc) {
  const panel=document.createElement("fieldset"), legend=document.createElement("legend");
  panel.dataset.path="output.fields";panel.tabIndex=-1;
  legend.textContent=t("factOutput"); panel.append(legend); parent.append(panel);
  const help=document.createElement("p");help.textContent=t("outputHelp");panel.append(help);
  for(const [index,[key,type]] of Object.entries(doc.output?.fields || {}).entries()) {
    const row=document.createElement("div");row.className="review-row";summaryLine(row,key,type);panel.append(row);
    dataButton(row,`output-edit-${index}`,"outputEdit",()=>{outputDraft={oldKey:key,key,type};deletingOutput=null;invalidateDraft();drawEditor();},!!outputDraft);
    dataButton(row,`output-delete-${index}`,"outputDelete",()=>{deletingOutput=key;drawEditor();},!!outputDraft);
  }
  dataButton(panel,"output-add","outputAdd",()=>{outputDraft={oldKey:null,key:"",type:"string"};deletingOutput=null;invalidateDraft();drawEditor();},!!outputDraft);
  if(deletingOutput !== null) {
    const help=document.createElement("p");help.id="output-delete-impact";
    help.textContent=`${t("outputDeleteHelp")} ${deletingOutput}: ${TaskEditor.outputUsage(doc,deletingOutput)}`;panel.append(help);
    dataButton(panel,"output-delete-confirm","outputDeleteConfirm",()=>{const next=TaskEditor.removeOutput(documentDraft(),deletingOutput);deletingOutput=null;applyDraft(next);});
    dataButton(panel,"output-delete-cancel","factCancel",()=>{deletingOutput=null;drawEditor();});
  }
  if(!outputDraft) return;
  const edit=document.createElement("fieldset"), title=document.createElement("legend");title.textContent=t("outputEdit");edit.append(title);panel.append(edit);
  const key=pickerControl(edit,"output-key",t("outputKey"),"input");key.value=outputDraft.key;
  key.oninput=()=>{outputDraft.key=key.value;invalidateDraft();};
  const type=pickerControl(edit,"output-type",t("outputType"),"input");type.value=outputDraft.type;
  type.oninput=()=>{outputDraft.type=type.value;invalidateDraft();};
  dataButton(edit,"output-apply","factApply",()=>run(()=>{const next=TaskEditor.changeOutput(documentDraft(),outputDraft.oldKey,outputDraft.key,outputDraft.type);outputDraft=null;applyDraft(next);}));
  dataButton(edit,"output-cancel","factCancel",()=>{outputDraft=null;drawEditor();updateButtons();});
}

function drawFollowupPicker(parent,doc) {
  if(!doc.written_followup || !Array.isArray(doc.written_followup.channels)) return;
  const panel=document.createElement("fieldset"), legend=document.createElement("legend");legend.textContent=t("factFollowup");panel.append(legend);parent.append(panel);
  panel.dataset.path="written_followup.channels";panel.tabIndex=-1;
  const help=document.createElement("p");help.textContent=t("followupHelp");panel.append(help);
  const options=TaskEditor.followupOptions(doc,catalog), selected=doc.written_followup.channels;
  for(const item of selected) if(item?.recipient_ref && !options.some(option=>option.ref===item.recipient_ref)) options.push({ref:item.recipient_ref,label:item.recipient_ref,missing:true});
  for(const [index,item] of options.entries()) {
    const label=document.createElement("label"), check=document.createElement("input"), text=document.createElement("span");label.className="check";
    check.type="checkbox";check.id=`followup-ref-${index}`;check.checked=selected.some(entry=>entry?.recipient_ref===item.ref);check.disabled=!!factDraft;
    text.textContent=`${item.missing?t("missingData"):item.label} · ${item.ref}`;
    check.onchange=()=>run(()=>applyDraft(TaskEditor.setFollowup(documentDraft(),item.ref,check.checked,catalog)));
    label.append(check,text);panel.append(label);
  }
  if(!options.length) summaryLine(panel,t("factFollowup"),t("noEntries"));
}

function drawRetentionMode(parent,doc) {
  if(!doc.retention) return;
  const mode=pickerControl(parent,"retention-mode",t("retentionMode"));mode.dataset.path="retention.mode";
  pickerOption(mode,"inherit",t("retentionInherit"));pickerOption(mode,"explicit",t("retentionExplicit"));mode.value=doc.retention.mode;
  mode.onchange=()=>{
    if(mode.value === "inherit" && documentDraft().retention.explicit) {inheritRetention=true;drawEditor();}
    else {inheritRetention=false;applyDraft(TaskEditor.setRetentionMode(documentDraft(),mode.value));}
  };
  if(doc.retention.mode === "inherit") {const help=document.createElement("p");help.textContent=t("retentionDefaultsHelp");parent.append(help);}
  if(inheritRetention) {
    const help=document.createElement("p");help.textContent=t("retentionInheritHelp");parent.append(help);
    dataButton(parent,"retention-inherit-confirm","retentionInheritConfirm",()=>{inheritRetention=false;applyDraft(TaskEditor.setRetentionMode(documentDraft(),"inherit"));});
    dataButton(parent,"retention-inherit-cancel","factCancel",()=>{inheritRetention=false;drawEditor();});
  }
}

function drawVerificationPicker(parent, doc) {
  const group=document.createElement("fieldset"), legend=document.createElement("legend"); legend.textContent=t("verificationFields"); group.append(legend);parent.append(group);
  const help=document.createElement("p");help.textContent=t("verificationSelectHelp");group.append(help);
  const options=TaskEditor.verificationOptions(doc,catalog), selected=doc.verification?.fields || [];
  for(const item of selected) if(item?.ref && !options.some(option=>option.ref===item.ref)) options.push({ref:item.ref,label:item.ref,section:"missingData",missing:true});
  for(const [index,item] of options.entries()) {
    const label=document.createElement("label"), check=document.createElement("input"), text=document.createElement("span"); label.className="check";
    check.id=`verify-ref-${index}`; check.type="checkbox";check.checked=selected.some(entry=>entry?.ref===item.ref);
    check.disabled=!!factDraft || (item.missing && !check.checked);
    text.textContent=`${t({facts:"factsTitle",output:"factOutput",caller:"callerPerson",represented_party:"representedPerson"}[item.section] || item.section)}: ${item.label}`;
    check.onchange=()=>run(()=>applyDraft(TaskEditor.setVerification(documentDraft(),item.ref,check.checked,catalog)));
    label.append(check,text);group.append(label);
  }
  if(!options.length) summaryLine(group,t("verificationFields"),t("noEntries"));
}

function disclosureItem(doc, type, ref) {
  if (!catalog) return null;
  for (const role of ["caller", "represented_party"]) {
    const prefix = `participants.${role}.${type === "groups" ? "data_groups." : ""}`;
    if (ref.startsWith(prefix)) return catalog[type].find(item => item.person_id === doc.participants?.[role]?.person_profile_id && item.reference_key === ref.slice(prefix.length));
  }
  return null;
}

// A transcript turn as text; key presses and the assistant's note follow what was said.
function turnText(turn) {
  return [turn.text, turn.dtmf && `${t("keypadPressed")} ${turn.dtmf}`, turn.note && `${t("agentNote")}: ${turn.note}`]
    .filter(Boolean).join(" · ") || "—";
}

// Who spoke; the other side may be a menu or a hold queue rather than a person.
function speakerLabel(turn) {
  if (turn.role === "agent") return t("transcriptAgent");
  if (turn.role === "operator") return t("transcriptOperator");
  const kind = {ivr: "lineIvr", hold: "lineHold", survey: "lineSurvey"}[turn.line];
  return kind ? `${t("transcriptCallee")} · ${t(kind)}` : t("transcriptCallee");
}

// A conversation as a messenger: the other side on the left, our side on the right,
// key presses and notes in the middle.
function chatView(turns, { translation = "", partial = "" } = {}) {
  const log = document.createElement("div");
  log.className = "chat";
  const add = (cls, ...parts) => {
    const item = document.createElement("div");
    item.className = cls;
    for (const [tag, partCls, text] of parts) {
      const part = document.createElement(tag);
      if (partCls) part.className = partCls;
      part.textContent = text;
      item.append(part);
    }
    log.append(item);
  };
  for (const turn of turns) {
    if (turn.text) {
      const side = {user: "them", operator: "operator"}[turn.role] || "us";
      const kind = ["ivr", "hold", "survey"].includes(turn.line) ? ` chat-${turn.line}` : "";
      const parts = [["small", "chat-who", speakerLabel(turn)], ["div", null, turn.text]];
      const version = turn.translation;
      if (translation && version?.language === translation && version.text !== turn.text) parts.push(["div", "chat-translation", version.text]);
      add(`chat-bubble ${side}${kind}`, ...parts);
    }
    if (turn.dtmf) add("chat-event", ["span", null, `⌨ ${t("keypadPressed")} ${turn.dtmf}`]);
    if (turn.note) add("chat-event", ["span", null, `📝 ${t("agentNote")}: ${turn.note}`]);
    if (turn.alert) add("chat-event chat-alert", ["span", null, `⚠ ${alertText(turn.alert)}`]);
    if (turn.outcome) add("chat-event chat-outcome", ["span", null, `🏁 ${t("callOutcome")}: ${outcomeText(turn.outcome)}`]);
  }
  if (partial) add("chat-bubble them chat-partial", ["small", "chat-who", t("transcriptCallee")], ["div", null, `${partial}…`]);
  return log;
}

// Outcome codes come from the server; an unknown one is shown as is.
function outcomeText(code) {
  const key = `outcome_${code}`;
  const text = t(key);
  return text === key ? String(code) : text;
}

// Moments when the assistant asks the person behind the call to step in.
function alertText(code) {
  const key = `alert_${code}`;
  const text = t(key);
  return text === key ? String(code) : text;
}

const OUTCOME_TONES = {
  resolved: "ok", partially_resolved: "warn", callback_promised: "warn", channel_required: "warn",
  holder_required: "warn", closed: "warn", not_resolved: "bad", ai_refused: "bad", voicemail: "bad",
  ivr_failed: "bad", wrong_number: "bad", hold_limit: "bad", hung_up: "bad", silent: "bad",
  dropped: "bad", no_connection: "bad", service_failure: "bad",
};

// What a finished call achieved: outcome, how it ended and the values it reported.
function resultView(summary) {
  const box = document.createElement("section");
  box.className = "call-result";
  const heading = document.createElement("h3");
  heading.textContent = t("callResult");
  const badge = document.createElement("span");
  badge.className = `badge ${OUTCOME_TONES[summary.outcome] || ""}`.trim();
  badge.textContent = outcomeText(summary.outcome);
  heading.append(badge);
  box.append(heading);
  const reason = t(`end_${summary.end_reason}`);
  if (summary.end_reason) summaryLine(box, t("endReason"), reason === `end_${summary.end_reason}` ? summary.end_reason : reason);
  if (summary.seconds) summaryLine(box, t("callLength"), `${Math.floor(summary.seconds / 60)}:${String(summary.seconds % 60).padStart(2, "0")}`);
  if (summary.alerts?.length) summaryLine(box, t("callAlerts"), [...new Set(summary.alerts)].map(alertText));
  for (const [key, value] of Object.entries(summary.result || {})) {
    const label = t(`result_${key}`);
    summaryLine(box, label === `result_${key}` ? key : label, typeof value === "boolean" ? (value ? "✓" : "✗") : value);
  }
  return box;
}

// A repeat is a new review of the task; the user still places the call.
function retryText(advice, now = Date.now()) {
  const when = new Date(advice.after);
  const at = when <= now ? t("retrySoon") : `${t("retryAfter")} ${when.toLocaleString(language === "ru" ? "ru-RU" : "en-GB", {weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"})}`;
  return `${outcomeText(advice.reason)} · ${at} · ${t("retryLeft")} ${advice.left}`;
}

function retryView(advice) {
  const box = document.createElement("div"), text = document.createElement("span"), button = document.createElement("button");
  box.className = "retry-offer";
  text.textContent = retryText(advice);
  button.className = "primary";
  button.textContent = t("retryCall");
  button.onclick = () => run(async () => {
    const result = await api(`/api/tasks/${encodeURIComponent(advice.task_id)}/preflight`, {});
    await openPreflight(result.snapshot.id);
  }, button);
  box.append(text, button);
  return box;
}

function summaryLine(parent, label, value) {
  const line = document.createElement("p"), strong = document.createElement("strong"), content = document.createElement("span");
  strong.textContent = `${label}: `;
  content.textContent = Array.isArray(value) ? value.join(" · ") : String(value ?? "—");
  line.append(strong, content); parent.append(line);
}

function drawDraftSummary() {
  $("draft-summary").replaceChildren();
  let doc;
  try { doc = documentDraft(); } catch { $("draft-summary").textContent = t("invalidJson"); return; }
  for (const path of ["target.organization", "target.phone_number", "objective.primary", "authority.requires_approval", "safety.max_call_duration_seconds", "runtime.dialogue_driver"]) {
    const field = TaskEditor.fields(doc).find(item => item.path === path);
    summaryLine($("draft-summary"), field[language], field.options?.find(o => o[0] === TaskEditor.get(doc, path))?.[language === "ru" ? 1 : 2] ?? TaskEditor.get(doc, path));
  }
  for (const [key, label] of [["max_call_cost", "callBudget"], ["max_task_total_cost", "taskBudget"]]) {
    const money = doc.safety?.[key]; if (money) summaryLine($("draft-summary"), t(label), `${money.amount} ${money.currency}`);
  }
}

const WEEK_DAYS = [["mon","Пн","Mon"],["tue","Вт","Tue"],["wed","Ср","Wed"],["thu","Чт","Thu"],["fri","Пт","Fri"],["sat","Сб","Sat"],["sun","Вс","Sun"]];
const HALF_KINDS = new Set(["string", "nullable", "tel", "time", "integer", "money", "select", "boolean"]);

function revealControl(control) {
  for (let el = control.closest("details"); el; el = el.parentElement?.closest("details")) el.open = true;
}

function fieldOptionLabel(doc, path) {
  const field = TaskEditor.fields(doc).find(item => item.path === path), value = TaskEditor.get(doc, path);
  const option = field?.options?.find(item => item[0] === String(value));
  return option ? option[language === "ru" ? 1 : 2] : value ?? "";
}

function durationText(seconds) {
  if (!Number.isFinite(seconds)) return "";
  return seconds % 60 ? `${seconds} ${language === "ru" ? "с" : "s"}` : `${seconds / 60} ${language === "ru" ? "мин" : "min"}`;
}

function localeName(code) {
  try { const name = new Intl.DisplayNames([language], {type:"language"}).of(code); return name.charAt(0).toUpperCase() + name.slice(1); } catch { return code || ""; }
}

function sectionDigest(id, doc) {
  const ru = language === "ru", get = path => TaskEditor.get(doc, path), count = path => (get(path) || []).length;
  const money = path => { const amount = get(`${path}.amount`); return amount === undefined || amount === "" ? "" : `${amount} ${get(`${path}.currency`) || ""}`.trim(); };
  const parts = {
    target: () => [get("target.organization"), get("target.phone_number")],
    data: () => {
      const notes = [get("context.private_notes"), get("context.shareable_notes")].filter(Boolean).length;
      const facts = Object.keys(get("context.facts") || {}).length, rules = count("disclosure.groups") + count("disclosure.fields");
      const items = [notes && (ru ? "заметок: " : "notes: ") + notes, facts && (ru ? "фактов: " : "facts: ") + facts, rules && (ru ? "правил раскрытия: " : "disclosure rules: ") + rules];
      return items.some(Boolean) ? items : [ru ? "пока пусто" : "empty"];
    },
    identity: () => [
      get("participants.represented_party.person_profile_id") ? (ru ? "От имени другого человека" : "On behalf of someone") : (ru ? "От своего имени" : "As myself"),
      "AI · " + fieldOptionLabel(doc, "identity.ai_disclosure.mode"),
    ],
    conversation: () => [
      localeName(get("conversation.language.primary_locale")),
      get("conversation.opening") ? (ru ? "своя первая фраза" : "custom opening") : "",
      count("conversation.required_questions") ? (ru ? "обязательных вопросов: " : "required questions: ") + count("conversation.required_questions") : "",
    ],
    authority: () => [
      (ru ? "разрешено " : "allowed ") + count("authority.allowed_actions"),
      (ru ? "по подтверждению " : "approval ") + count("authority.requires_approval"),
      (ru ? "запрещено " : "forbidden ") + count("authority.forbidden_actions"),
      money("authority.monetary_limit") && (ru ? "лимит " : "limit ") + money("authority.monetary_limit"),
    ],
    schedule: () => {
      const days = get("schedule.allowed_window.days") || [];
      const names = WEEK_DAYS.filter(([code]) => days.includes(code)).map(day => day[ru ? 1 : 2]).join(" ");
      const start = get("schedule.allowed_window.start_local"), end = get("schedule.allowed_window.end_local");
      return [names, start && end ? `${start}–${end}` : "", get("schedule.timezone"),
        get("conversation.retry.enabled") ? (ru ? "повторов: " : "retries: ") + (get("conversation.retry.max_additional_attempts") ?? 0) : (ru ? "без повторов" : "no retries")];
    },
    limits: () => [
      (ru ? "до " : "up to ") + durationText(get("safety.max_call_duration_seconds")),
      money("safety.max_call_cost") && (ru ? "звонок " : "call ") + money("safety.max_call_cost"),
      fieldOptionLabel(doc, "human_control.supervision"),
    ],
    result: () => [get("written_followup.mode") !== "disabled" && (ru ? "письменный ответ: " : "written follow-up: ") + fieldOptionLabel(doc, "written_followup.mode").toLowerCase(),
      fieldOptionLabel(doc, "runtime.dialogue_driver")],
  }[id];
  try { return (parts?.() || []).filter(item => item && !/^undefined/.test(item)).join(" · "); } catch { return ""; }
}

function drawField(body, doc, field) {
  const label = document.createElement("label"), caption = document.createElement("span");
  const minutes = TaskEditor.minutes.has(field.path);
  caption.textContent = minutes ? field[language].replace(/, (с|seconds)$/, language === "ru" ? ", мин" : ", minutes") : field[language];
  const rulePath = field.path.match(/^disclosure\.(groups|fields)\.(\d+)\.mode$/);
  const rule = rulePath && doc.disclosure[rulePath[1]][Number(rulePath[2])];
  const item = rule && disclosureItem(doc, rulePath[1], rule.ref);
  if (item) caption.textContent = `${t(rulePath[1] === "groups" ? "groupLabel" : "fieldLabel")}: ${item.name || item.label} · ${rule.ref}`;
  caption.id = `label-${field.path}`;
  const value = TaskEditor.get(doc, field.path);
  const commit = raw => {
    $("document").value = JSON.stringify(TaskEditor.patch(documentDraft(), field.path, raw), null, 2);
    invalidateDraft(); drawDraftSummary();
  };
  if (field.path === "schedule.allowed_window.days") {
    const chips = document.createElement("div"); chips.className = "chips"; chips.id = `field-${field.path}`;
    chips.dataset.path = field.path; chips.setAttribute("role", "group"); chips.setAttribute("aria-labelledby", caption.id); chips.tabIndex = -1;
    const days = Array.isArray(value) ? value : [];
    for (const [code, ru, en] of WEEK_DAYS) {
      const chip = document.createElement("button"); chip.type = "button"; chip.className = "chip"; chip.textContent = language === "ru" ? ru : en;
      chip.setAttribute("aria-pressed", String(days.includes(code)));
      chip.onclick = () => {
        const next = days.includes(code) ? days.filter(day => day !== code) : WEEK_DAYS.map(day => day[0]).filter(day => day === code || days.includes(day));
        commit(next.join("\n")); drawEditor();
      };
      chips.append(chip);
    }
    label.className = "full"; label.append(caption, chips); body.append(label); return;
  }
  const control = document.createElement(["lines", "text"].includes(field.kind) ? "textarea" : ["select", "boolean"].includes(field.kind) ? "select" : "input");
  control.dataset.path = field.path; control.id = `field-${field.path}`;
  control.setAttribute("aria-labelledby", caption.id);
  if (field.kind === "boolean" || field.options) {
    const options = field.options || [["false","Выключены","Disabled"],["true","Разрешены сценарием","Authorized by scenario"]];
    for (const [optionValue, ru, en] of options) { const option = document.createElement("option"); option.value = optionValue; option.textContent = language === "ru" ? ru : en; control.append(option); }
  }
  if (["integer", "money"].includes(field.kind)) control.inputMode = field.kind === "integer" && !minutes ? "numeric" : "decimal";
  if (["tel", "time"].includes(field.kind)) control.type = field.kind;
  if (["lines", "text"].includes(field.kind)) { control.rows = field.kind === "text" ? 2 : 1; if (field.kind === "lines") control.placeholder = t("listHelp"); }
  if (minutes && Number.isFinite(value)) control.value = String(Math.round(value / 6) / 10);
  else control.value = field.kind === "lines" && Array.isArray(value) ? value.join("\n") : String(value ?? "");
  control.oninput = () => {
    let raw = control.value;
    if (minutes && /^\d+([.,]\d+)?$/.test(raw.trim())) raw = String(Math.round(Number(raw.trim().replace(",", ".")) * 60));
    commit(raw);
    if (field.path.endsWith(".policy") || field.options || field.kind === "boolean") drawEditor();
  };
  if (HALF_KINDS.has(field.kind) || field.kind === "lines") label.className = "half";
  label.append(caption, control); body.append(label);
  if (rule) {
    if (rule.ref.startsWith("participants.")) {
      const help = document.createElement("p"); help.className = "full";
      help.textContent = !item ? t("missingData") : rulePath[1] === "groups" ? `${t("groupMembers")}: ${item.field_ids.map(id => catalog.fields.find(f => f.id === id)?.label || t("missingData")).join(" · ") || t("emptyGroup")}` : t("metadataOnly"); body.append(help);
    }
    const remove = document.createElement("button"); remove.type = "button"; remove.className = "full"; remove.textContent = `${t("removeRule")}: ${item?.name || item?.label || rule.ref}`;
    remove.onclick = () => { const draft = documentDraft(); draft.disclosure[rulePath[1]].splice(Number(rulePath[2]), 1); applyDraft(draft); }; body.append(remove);
  }
}

function drawEditor() {
  setEditorMode();
  $("draft-status").textContent = t(dirty ? "draftDirty" : validated ? "draftValid" : "draftSaved");
  drawDraftSummary();
  if (advancedEditor) return;
  const doc = documentDraft(), container = $("scenario-form");
  const open = new Set([...container.querySelectorAll("details[open]")].map(el => el.id));
  const hadSections = container.children.length > 0;
  container.replaceChildren();
  TaskEditor.sections.forEach((section, index) => {
    const group = document.createElement("details"), summary = document.createElement("summary");
    group.id = `section-${section.id}`; group.className = "form-section"; group.open = open.has(group.id) || (!hadSections && section.id === "target");
    const number = document.createElement("span"), heading = document.createElement("span"), digest = document.createElement("small"), status = document.createElement("small");
    number.className = "section-number"; number.textContent = String(index + 1); number.setAttribute("aria-hidden", "true");
    heading.className = "section-title"; heading.textContent = section[language];
    digest.className = "section-digest"; digest.textContent = sectionDigest(section.id, doc);
    status.id = `section-status-${section.id}`; status.className = "pill";
    heading.append(digest); summary.append(number, heading, status); group.append(summary);
    const body = document.createElement("div"); body.className = "section-fields";
    const more = document.createElement("details"), moreSummary = document.createElement("summary"), moreBody = document.createElement("div");
    more.id = `more-${section.id}`; more.className = "more"; more.open = open.has(more.id);
    moreSummary.textContent = t("moreFields"); moreBody.className = "section-fields"; more.append(moreSummary, moreBody);
    if (["identity", "conversation", "schedule", "result"].includes(section.id)) {
      const help = document.createElement("p");
      help.textContent = t({identity:"identityHelp",conversation:"conversationPolicyWarning",schedule:"schedulePolicyWarning",result:"resultSettingsHelp"}[section.id]);
      help.className = ["conversation", "schedule"].includes(section.id) ? "notice full" : "muted full";
      body.append(help);
    }
    if (section.id !== "target") window.Workspace?.editor(section.id,body,doc);
    if (section.id === "identity") drawParticipants(body, doc);
    if (section.id === "result") {
      drawRetentionMode(body,doc);
      drawOutputFields(body, doc);
      if(doc.written_followup?.mode!=="disabled") drawFollowupPicker(body, doc);
    }
    for (const field of TaskEditor.fields(doc).filter(item => item.section === section.id && TaskEditor.get(doc, item.path) !== undefined)) {
      if (field.kind === "fixed" || window.Workspace?.hidden(field.path,doc)) continue;
      if (field.path.startsWith("participants.represented_party.") && !doc.participants?.represented_party?.person_profile_id) continue;
      const rulePath = field.path.match(/^disclosure\.(groups|fields)\.(\d+)\.mode$/);
      const rule = rulePath && doc.disclosure[rulePath[1]][Number(rulePath[2])];
      const factKey = rulePath?.[1] === "fields" && rule?.ref?.match(/^context\.facts\.([A-Za-z][A-Za-z0-9_-]*)$/)?.[1];
      if(factKey && Object.hasOwn(doc.context?.facts || {},factKey)) continue;
      if (rulePath) continue;
      drawField(TaskEditor.advanced.has(field.path) ? moreBody : body, doc, field);
    }
    if (section.id === "target") {
      const extras = document.createElement("div"); window.Workspace?.editor(section.id, extras, doc);
      const source = extras.querySelector("#template-source")?.closest("label");
      if (source) body.prepend(source);
      const phone = body.querySelector('[data-path="target.phone_number"]')?.closest("label");
      const line = extras.querySelector("#line-choice")?.closest("label");
      const hint = line?.nextElementSibling?.tagName === "P" ? line.nextElementSibling : null;
      if (phone && line) { phone.after(line); if (hint) line.after(hint); }
      body.append(...Array.from(extras.children || []));
    }
    if (section.id === "conversation") {
      const primary = body.querySelector("#primary-language")?.closest("label");
      const switching = body.querySelector('[data-path="conversation.language.when_other_language"]')?.closest("label");
      if (primary && switching) primary.after(switching);
    }
    if (section.id === "data") {
      const help = document.createElement("p"); help.className = "muted full"; help.textContent = t("dataHelp"); body.append(help);
      if (catalog) for (const role of ["caller", "represented_party"]) drawDataPicker(body, doc, role);
      for (const field of TaskEditor.fields(doc).filter(item => item.section === "data" && /^disclosure\./.test(item.path))) {
        const rulePath = field.path.match(/^disclosure\.(groups|fields)\.(\d+)\.mode$/);
        const rule = doc.disclosure[rulePath[1]][Number(rulePath[2])];
        const factKey = rulePath[1] === "fields" && rule?.ref?.match(/^context\.facts\.([A-Za-z][A-Za-z0-9_-]*)$/)?.[1];
        if (!(factKey && Object.hasOwn(doc.context?.facts || {}, factKey))) drawField(body, doc, field);
      }
      drawFacts(body,doc); drawVerificationPicker(body,doc);
    }
    if (section.id === "result") { const warning = document.createElement("p"); warning.className = "notice full"; warning.textContent = t("runtimeWarning"); body.append(warning); }
    if (moreBody.children.length) body.append(more);
    group.append(body); container.append(group);
  });
  drawSectionStatus();
}

function drawSectionStatus() {
  for (const section of TaskEditor.sections) {
    const paths = section.fields.map(item => item[0]);
    if (section.id === "data") paths.push("disclosure", "context.facts", "verification");
    if (section.id === "identity") paths.push("participants", "identity");
    if (section.id === "result") paths.push("retention", "output", "written_followup", "runtime");
    const count = editorIssues.filter(issue => paths.some(path => issue.path === path || issue.path.startsWith(path + ".") || path.startsWith(issue.path + "."))).length;
    const status = $(`section-status-${section.id}`);
    if (!status) continue;
    status.textContent = count ? `${t("sectionIssues")} · ${count}` : t(validated ? "sectionChecked" : "notChecked");
    status.className = `pill ${count ? "warn" : validated ? "ok" : "idle"}`;
  }
}

function drawPreflight() {
  const parent = $("preflight-summary"); parent.replaceChildren();
  summaryLine(parent, t("revisionLabel"), `${task.title} · ${task.revision}`);
  window.Workspace?.review(parent,task.document);
  summaryLine(parent, t("target"), `${task.document.target.organization} · ${task.document.target.phone_number}`);
  summaryLine(parent, language === "ru" ? "Цель" : "Objective", task.document.objective.primary);
  summaryLine(parent, t("participantsLabel"), snapshot.participants.map(p => `${p.role}: ${p.display_name}`));
  summaryLine(parent, language === "ru" ? "Длительность, с" : "Duration, seconds", snapshot.safety_limits.max_call_duration_seconds);
  for (const [label, money] of [["callBudget", snapshot.safety_limits.max_call_cost], ["taskBudget", snapshot.safety_limits.max_task_total_cost], ["commitmentBudget", snapshot.monetary_limit]]) summaryLine(parent, t(label), `${money.amount} ${money.currency}`);
  const retentionDoc={retention:snapshot.retention};
  summaryLine(parent,t("retentionLabel"),t(snapshot.retention?.mode==="explicit"?"retentionExplicit":"retentionInherit"));
  for(const field of TaskEditor.fields(retentionDoc).filter(item=>item.path.startsWith("retention.explicit."))) {
    const value=TaskEditor.get(retentionDoc,field.path);
    summaryLine(parent,field[language],field.options?.find(option=>option[0]===String(value ?? ""))?.[language==="ru"?1:2] ?? value);
  }
  for(const [key,type] of Object.entries(task.document.output?.fields || {})) summaryLine(parent,`${t("factOutput")} · ${key}`,type);
  const followup=task.document.written_followup;
  if(followup) {
    const mode=TaskEditor.fields(task.document).find(field=>field.path==="written_followup.mode");
    summaryLine(parent,mode[language],mode.options.find(option=>option[0]===followup.mode)?.[language==="ru"?1:2] || followup.mode);
    if(followup.mode!=="disabled") {
      summaryLine(parent,t("factFollowup"),followup.channels.map(item=>item.recipient_ref));
      for(const path of ["written_followup.request","written_followup.capture_promised_timeframe"]) {
        const field=TaskEditor.fields(task.document).find(item=>item.path===path), value=TaskEditor.get(task.document,path);
        summaryLine(parent,field[language],typeof value==="boolean"?t(value?"factTrue":"factFalse"):value);
      }
    }
  }
  $("preflight-fields").replaceChildren(); $("preflight-actions").replaceChildren();
  for (const [id, items] of [["preflight-fields", snapshot.disclosures], ["preflight-actions", snapshot.actions]]) {
    if (!items.length) $(id).textContent = t("noEntries");
    for (const item of items) {
      const div = document.createElement("div"); div.className = "review-row";
      summaryLine(div, t(item.mode), item.action || `${item.label} · ${item.ref}`); $(id).append(div);
    }
  }
  $("preflight-details").textContent = JSON.stringify(snapshot, null, 2);
}

function updateButtons() {
  $("logout").disabled = Library.isBusy();
  const external = snapshot?.dialogue_boundary === "external_agent";
  $("start").hidden = external;
  $("confirm-external").hidden = !external;
  $("confirm-check").disabled = external && confirmedSnapshotId === snapshot?.id;
  $("start").disabled = external || !snapshot || !$("confirm-check").checked || dirty;
  $("confirm-external").disabled = !external || !snapshot || !$("confirm-check").checked || dirty || confirmedSnapshotId === snapshot?.id;
  $("use-scenario").hidden=!administrator||external||snapshot?.dialogue_boundary==="none";
  $("use-scenario").disabled = external || !snapshot || !$("confirm-check").checked || dirty;
  $("dial-now").hidden = !administrator || snapshot?.dialogue_boundary !== "builtin_llm";
  $("dial-now").disabled = dirty || !snapshot || !$("confirm-check").checked || busyButtons.has($("dial-now")) || busyButtons.has($("use-scenario"));
  if(busyButtons.has($("dial-now"))) $("use-scenario").disabled=true;
  const writing = busyButtons.has($("save"));
  $("discard").disabled = !dirty || writing;
  $("save").disabled = !dirty || writing || !!factDraft || !!outputDraft;
  $("editor-mode").disabled = !!factDraft || !!outputDraft;
  $("validate").disabled = dirty || writing;
  $("preflight").disabled = !validated || dirty || writing;
  const active = call?.state === "active.agent", paused = call?.state === "active.paused";
  $("pause").disabled = !active && !paused; $("pause").textContent = t(paused ? "resume" : "pause");
  $("stop").disabled = !call || terminal(call);
  $("turn-form").querySelectorAll("button,textarea,select,input").forEach(el => { el.disabled = !active || !!call?.awaiting_external_turn; });
  $("coach-form").querySelectorAll("button,textarea").forEach(el => { el.disabled = !call || terminal(call); });
  $("evidence-form").querySelectorAll("button,input,select").forEach(el => { el.disabled = (!active && !paused) || busyButtons.has($("evidence-save")); });
  $("test-decision-fields").hidden = call?.driver === "external_agent";
  $("external-turn-status").hidden = !call?.awaiting_external_turn;
  const resolving = busyButtons.has($("approve")) || busyButtons.has($("deny"));
  $("approve").disabled = $("deny").disabled = !call?.pending || resolving;
  for (const button of busyButtons) button.disabled = true;
}

function refreshCall(next) {
  if (next.id !== call?.id) return;
  if ((next.events.at(-1)?.sequence || 0) < (call.events.at(-1)?.sequence || 0)) return;
  call = next; drawCall();
}

function refreshActive(next) {
  if (next.id !== activeId) return;
  if (call?.id === next.id) refreshCall(next);
  else {
    if (terminal(next)) activeId = null;
    $("active-strip").hidden = !activeId || !$("call-panel").hidden;
  }
}

function eventLabel(event) {
  const p = event.payload;
  if (event.kind === "verification_updated") return `${p.ref}: ${t(p.record.status)}`;
  if (p.text) return p.text;
  if (p.message) return `${t(p.message)}${p.synthetic_values ? " " + Object.values(p.synthetic_values).join(" ") : ""}`;
  if (event.kind === "state_changed") return `${t(p.from)} → ${t(p.to)}`;
  return JSON.stringify(p);
}

function drawCall(reset = false) {
  if (!call) return;
  const log = $("transcript"), follow = reset || log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  $("call-state").textContent = t(call.state);
  if (reset) { $("transcript").replaceChildren(); lastEvent = 0; }
  for (const event of call.events) {
    if (event.sequence <= lastEvent) continue;
    const li = document.createElement("li"), tag = document.createElement("small"), content = document.createElement("span");
    li.id = `event-${event.id}`;
    tag.textContent = `${new Intl.DateTimeFormat(language, {timeStyle: "medium"}).format(new Date(event.created_at * 1000))} · ${t(event.kind)}`;
    content.textContent = eventLabel(event); li.append(tag, content); $("transcript").append(li); lastEvent = event.sequence;
  }
  if (follow) log.scrollTop = log.scrollHeight;
  $("approval").hidden = !call.pending;
  if (call.pending) {
    const decision = call.pending.decision;
    const subject = decision.kind === "off_topic" ? t("offTopicApproval") : decision.ref || decision.action;
    $("approval-text").textContent = `${t(decision.kind)}: ${subject}${decision.amount !== null ? ` · ${decision.amount} ${decision.currency || ""}` : ""}`;
  }
  if (!terminal(call)) activeId = call.id;
  else if (activeId === call.id) activeId = null;
  $("active-strip").hidden = !activeId || !$("call-panel").hidden;
  if (terminal(call)) {
    $("result").textContent = JSON.stringify(call.result, null, 2);
    $("result-summary").replaceChildren();
    $("result-events").replaceChildren();
    for (const event of call.events) {
      const item = document.createElement("li"); item.id = `result-event-${event.id}`; item.textContent = `${event.sequence} · ${t(event.kind)}: ${eventLabel(event)}`; $("result-events").append(item);
    }
    for (const [label, value] of [["resultStatus", t(call.state)], ["resultReason", t(call.result.reason)], ["resultCost", "0"], ["resultDisclosures", call.result.disclosures.length], ["resultActions", call.result.actions.length], ["resultBlocked", call.result.blocked_decisions]]) {
      const line = document.createElement("p"); line.textContent = `${t(label)}: ${value}`; $("result-summary").append(line);
    }
    for (const [name, field] of Object.entries(call.result.output?.fields || {}))
      summaryLine($("result-summary"), `${t("resultOutput")} · ${name}`, `${field.expected_type} · ${t(field.status)}`);
    const followup = call.result.written_followup;
    if (followup) summaryLine($("result-summary"), t("resultWrittenFollowup"), `${t(followup.mode)} · ${t(followup.agreement)} · ${t(followup.delivery)}`);
    if (!$("call-panel").hidden) show("result-panel");
  }
  drawVerification(); drawOptions(); updateButtons(); updateClock();
}

function drawVerification() {
  const records = call.verification || [];
  for (const target of ["verification-list", "result-verification"]) {
    $(target).replaceChildren();
    for (const value of records) {
      const li = document.createElement("li"); li.textContent = `${value.ref} · ${t(value.status)} `;
      for (const key of ["source_event_id", "repeat_event_id", "confirmation_event_id", "conflict_event_id"]) {
        const id = value.record?.[key], event = call.events.find(item => item.id === id);
        if (!event) continue;
        const link = document.createElement("a"); link.href = `#${target === "result-verification" ? "result-event" : "event"}-${id}`;
        link.textContent = `#${event.sequence} `;
        link.onclick = () => { if (target === "result-verification") $("result-log").open = true; };
        li.append(link);
      }
      $(target).append(li);
    }
  }
  for (const [id, items] of [
    ["evidence-field", records.map(v => ({id:v.ref, label:`${v.ref} · ${t(v.status)}`}))],
    ["evidence-event", [{id:"", label:t("selectEvent")}, ...call.events.filter(e => ["caller", "target"].includes(e.kind)).map(e => ({id:e.id, label:`#${e.sequence} · ${t(e.kind)} · ${eventLabel(e).slice(0,100)}`}))]],
  ]) {
    const signature = JSON.stringify(items);
    if ($(id).dataset.optionsKey === signature) continue;
    $(id).dataset.optionsKey = signature;
    const previous = $(id).value;
    $(id).replaceChildren();
    for (const item of items) { const option = document.createElement("option"); option.value = item.id; option.textContent = item.label; $(id).append(option); }
    if (items.some(item => item.id === previous)) $(id).value = previous;
  }
}

function updateClock() {
  if (!call) return;
  const seconds = Math.max(0, Math.ceil(call.deadline - Date.now() / 1000));
  $("call-clock").textContent = `${t("remaining")}: ${seconds} ${t("seconds")} · 0`;
  if (call.pending) $("approval-clock").textContent = `${t("remaining")}: ${Math.max(0, Math.ceil(call.pending.expires_at - Date.now() / 1000))} ${t("seconds")}`;
}

function drawOptions() {
  const verifying = ["repeat_value", "confirm_value"].includes($("decision-kind").value);
  for (const [select, items, valueKey] of [["field-ref", verifying ? (call.verification || []) : call.fields, "ref"], ["action-ref", call.actions, "action"]]) {
    const signature = JSON.stringify([items, language]);
    if ($(select).dataset.optionsKey === signature) continue;
    $(select).dataset.optionsKey = signature;
    const selected = $(select).value;
    $(select).replaceChildren();
    items.forEach(item => { const option = document.createElement("option"); option.value = item[valueKey]; option.textContent = `${item.label || item[valueKey]} · ${t(item.mode || item.status)}`; $(select).append(option); });
    if (items.some(item => item[valueKey] === selected)) $(select).value = selected;
  }
}

async function openCall(id) {
  evidenceDraft = null; evidenceRequest = null; $("evidence-quote").value = "";
  for (const id of ["evidence-field", "evidence-event", "field-ref", "action-ref"]) $(id).dataset.optionsKey = "";
  const version = editVersion, next = await api(`/api/simulations/${id}`);
  if (version !== editVersion) return;
  call = next; lastEvent = 0; $("transcript").replaceChildren();
  drawOptions();
  show("call-panel"); drawCall();
}

function voiceMetricRow(metric) {
  const value = number => number === null || number === undefined ? "—" : number;
  const row = document.createElement("div"); row.className = "status-metric";
  const name = document.createElement("span"); name.textContent = t("metric_" + metric.name);
  const numbers = document.createElement("b");
  numbers.textContent = `${value(metric.current_ms)} / ${value(metric.p95_ms)} / ${value(metric.target_ms)} ${t("latencyUnit")}`;
  row.append(name, numbers);
  return row;
}

function statusLine(name, value) {
  const row = document.createElement("div"); row.className = "status-line";
  const key = document.createElement("span"); key.textContent = name;
  const text = document.createElement("b"); text.textContent = value;
  row.append(key, text);
  return row;
}

function renderStatusPipeline(report) {
  const parent = $("status-pipeline"); parent.replaceChildren();
  const title = document.createElement("h3"); title.textContent = t("statusPipeline"); parent.append(title);
  const stages = [];
  for (const item of report.components) {
    if (item.latency?.length) stages.push({ label: t("component_" + item.component), metric: item.latency[0], ok: item.health.ok });
  }
  if (report.end_to_end) stages.push({ label: t("metric_turn"), metric: report.end_to_end, ok: true });
  if (!stages.length) { const empty = document.createElement("p"); empty.className = "muted"; empty.textContent = t("latencyEmpty"); parent.append(empty); return; }
  const max = Math.max(...stages.map(stage => Math.max(stage.metric.p95_ms || 0, stage.metric.target_ms || 0, stage.metric.current_ms || 0)), 1);
  const flow = document.createElement("div"); flow.className = "pipeline";
  stages.forEach((stage, index) => {
    if (index) { const arrow = document.createElement("span"); arrow.className = "pipeline-arrow"; arrow.textContent = "→"; flow.append(arrow); }
    const node = document.createElement("div"); node.className = "pipeline-node";
    const name = document.createElement("span"); name.className = "pipeline-name"; name.textContent = stage.label;
    const bar = document.createElement("div"); bar.className = "pipeline-bar";
    const over = (stage.metric.current_ms || 0) > (stage.metric.target_ms || Infinity);
    const fill = document.createElement("span"); fill.className = "pipeline-fill " + (stage.ok ? (over ? "warn" : "ok") : "bad");
    fill.style.width = `${Math.max(2, Math.round(100 * (stage.metric.current_ms || 0) / max))}%`;
    bar.append(fill);
    if (stage.metric.target_ms) {
      const target = document.createElement("span"); target.className = "pipeline-target";
      target.style.left = `${Math.min(100, Math.round(100 * stage.metric.target_ms / max))}%`;
      bar.append(target);
    }
    const value = document.createElement("span"); value.className = "mono muted";
    value.textContent = `${stage.metric.current_ms ?? "—"} / ${stage.metric.p95_ms ?? "—"} / ${stage.metric.target_ms ?? "—"} ${t("latencyUnit")}`;
    node.append(name, bar, value); flow.append(node);
  });
  parent.append(flow);
  const legend = document.createElement("p"); legend.className = "muted";
  legend.textContent = t("statusPipelineLegend");
  parent.append(legend);
}

async function loadStatus() {
  const context = statusWindow;
  const report = await api(`/api/voice/status?context=${encodeURIComponent(context)}`);
  $("status-context").textContent = `${t("statusContextLabel")}: ${t("statusContext_" + report.context)}`;
  renderStatusPipeline(report);
  const parent = $("status-components"); parent.className = "status-grid"; parent.replaceChildren();
  for (const item of report.components) {
    const card = document.createElement("div"); card.className = "card status-card";
    const head = document.createElement("div"); head.className = "status-card-head";
    const name = document.createElement("strong"); name.textContent = t("component_" + item.component);
    const state = document.createElement("span");
    state.className = "badge " + (item.placeholder ? "warn" : item.health.ok ? "ok" : "bad");
    state.textContent = t(item.placeholder ? "readinessState_placeholder" : "voiceState_" + item.state);
    head.append(name, state); card.append(head);
    const health = document.createElement("p"); health.className = "muted"; health.textContent = `${t("voiceHealthLabel")}: ${t("voiceHealth_" + item.health.code)}`; card.append(health);
    if (item.placeholder) { const note = document.createElement("p"); note.className = "badge warn"; note.textContent = t("componentPlaceholder"); card.append(note); }
    for (const metric of item.latency) card.append(voiceMetricRow(metric));
    parent.append(card);
  }
  const telephonyCard = document.createElement("div"); telephonyCard.className = "card status-card";
  const telephonyHead = document.createElement("div"); telephonyHead.className = "status-card-head";
  const telephonyName = document.createElement("strong"); telephonyName.textContent = t("telephonyTitle");
  const telephonyBadge = document.createElement("span"); telephonyBadge.className = "badge"; telephonyBadge.textContent = "…";
  telephonyHead.append(telephonyName, telephonyBadge); telephonyCard.append(telephonyHead);
  const telephonyBody = document.createElement("div"); telephonyBody.className = "status-lines"; telephonyCard.append(telephonyBody);
  parent.append(telephonyCard);
  api("/api/telephony/status").then(summary => {
    const telnyx = Boolean(summary.telnyx?.configured);
    const sip = Boolean(summary.sip?.configured);
    const registered = sip && summary.sip.registration === "registered";
    telephonyBadge.className = "badge " + (registered ? "ok" : telnyx || sip ? "warn" : "");
    telephonyBadge.textContent = t(registered ? "readinessState_ready" : telnyx || sip ? "readinessState_configured" : "readinessState_missing");
    telephonyBody.append(statusLine(t("integrationTelnyx"), t(telnyx ? "readinessState_configured" : "readinessState_missing")));
    telephonyBody.append(statusLine(t("integrationSipName"), sip ? `${summary.sip.host} · ${t("registration_" + summary.sip.registration)}` : t("readinessState_missing")));
  }).catch(() => { telephonyBadge.textContent = t("readinessState_unknown"); });
  if (report.end_to_end) parent.append(voiceMetricRow(report.end_to_end));
  show("status-panel");
}

function voiceField(labelKey, control) {
  const label = document.createElement("label");
  const span = document.createElement("span"); span.textContent = t(labelKey);
  label.append(span, control);
  return label;
}

function voiceProfileCard(profile) {
  const card = document.createElement("details");
  const configured = Boolean(profile.state && profile.state !== "missing" && !profile.placeholder);
  const statusClass = !configured ? (profile.placeholder ? "info" : "missing") : profile.state === "active" ? "ok" : profile.state === "failed" ? "bad" : "info";
  card.className = `card model-card model-${statusClass}`;
  const head = document.createElement("summary"); head.className = "model-head";
  const badge = document.createElement("span");
  badge.className = "badge " + (profile.placeholder ? "warn" : statusClass === "ok" ? "ok" : statusClass === "bad" ? "bad" : statusClass === "info" ? "info" : "");
  badge.textContent = t(profile.placeholder ? "modelPlaceholder" : configured ? "modelConfigured" : "modelNotConfigured");
  const heading = document.createElement("h3"); heading.textContent = t("component_" + profile.component);
  head.append(badge, heading);

  const summary = document.createElement("div"); summary.className = "model-summary";
  const rows = [
    ["sourceLabel", profile.source_kind ? t("source_" + profile.source_kind) : "—"],
    ["modelIdLabel", profile.model_id || "—"],
    ["voiceStateLabel", t("voiceState_" + (profile.state || "missing"))],
  ];
  if (profile.voice) rows.push(["voiceLabel", profile.voice]);
  rows.push(["tokenLabel", profile.credential_configured ? t("tokenConfigured") : t("tokenNotConfigured")]);
  for (const [key, value] of rows) {
    const line = document.createElement("div"); line.className = "kv";
    const name = document.createElement("span"); name.textContent = t(key);
    const text = document.createElement("span"); text.textContent = value;
    line.append(name, text); summary.append(line);
  }
  const openHint = document.createElement("span"); openHint.className = "model-open"; openHint.textContent = t("modelEdit");
  head.append(summary, openHint);
  card.append(head);

  const body = document.createElement("div"); body.className = "model-body";
  const source = document.createElement("select");
  for (const kind of ["local_worker", "local_endpoint", "external_endpoint"]) {
    const option = document.createElement("option");
    option.value = kind; option.textContent = t("source_" + kind); source.append(option);
  }
  source.value = profile.source_kind || "local_worker";
  const adapter = document.createElement("input"); adapter.value = profile.adapter || "";
  const model = document.createElement("input"); model.value = profile.model_id || "";
  const baseUrl = document.createElement("input"); baseUrl.value = profile.base_url || "";
  const timeout = document.createElement("input"); timeout.type = "number"; timeout.value = profile.timeout_seconds ?? 30;
  const voice = document.createElement("input"); voice.value = profile.voice || "";
  const token = document.createElement("input"); token.type = "password"; token.autocomplete = "off";
  const tokenState = document.createElement("small");
  tokenState.textContent = profile.credential_configured ? t("tokenConfigured") : t("tokenNotConfigured");
  body.append(
    voiceField("sourceLabel", source), voiceField("adapterLabel", adapter),
    voiceField("modelIdLabel", model), voiceField("baseUrlLabel", baseUrl),
    voiceField("timeoutLabel", timeout), voiceField("voiceLabel", voice),
    voiceField("tokenLabel", token), tokenState,
  );
  function adaptSource(){
    const local=source.value==="local_worker";
    for(const input of [baseUrl,token]) if(input.parentElement) input.parentElement.hidden=local;
    tokenState.hidden=local;if(local)token.value="";
    if(voice.parentElement) voice.parentElement.hidden=profile.component!=="tts";
  }
  source.onchange=adaptSource;adaptSource();
  const actions = document.createElement("div"); actions.className = "actions";
  const save = document.createElement("button"); save.textContent = t("saveProfile");
  const test = document.createElement("button"); test.textContent = t("testProfile");
  const activate = document.createElement("button"); activate.textContent = t("activateProfile");
  actions.append(save, test, activate); body.append(actions);
  const result = document.createElement("p"); body.append(result);
  card.append(body);

  save.onclick = () => run(async () => {
    const payload = {
      source_kind: source.value, adapter: adapter.value, model_id: model.value,
      base_url: source.value==="local_worker"?null:baseUrl.value || null, timeout_seconds: Number(timeout.value) || 30,
      voice: profile.component==="tts"?voice.value || null:null, headers: {},
    };
    if (token.value) payload.token = token.value;
    await api(`/api/voice/profiles/${profile.component}`, payload, "PUT");
    token.value = ""; note("voiceProfileSaved"); await loadModels();
  }, save);
  test.onclick = () => run(async () => {
    const status = await api(`/api/voice/profiles/${profile.component}/test`, {});
    result.textContent = `${t("voiceState_" + status.state)} · ${t("voiceHealth_" + status.health.code)}`;
    await loadModels();
  }, test);
  activate.onclick = () => run(async () => {
    await api(`/api/voice/profiles/${profile.component}/activate`, {});
    note("voiceProfileActivated"); await loadModels();
  }, activate);
  return card;
}

let integrationAdd = null, openIntegration = null;

function integrationCard(kind, open) {
  const card = document.createElement("details");
  card.className = "card model-card";
  card.dataset.kind = kind;
  card.open = Boolean(open);
  card.ontoggle = () => {
    openIntegration = card.open ? kind : openIntegration === kind ? null : openIntegration;
  };
  return card;
}

function integrationHead(kind, badgeText, badgeClass, summaryRows) {
  const head = document.createElement("summary"); head.className = "model-head";
  const badge = document.createElement("span"); badge.className = "badge " + badgeClass; badge.textContent = badgeText;
  const heading = document.createElement("h3"); heading.textContent = t(kind);
  head.append(badge, heading);
  const summary = document.createElement("div"); summary.className = "model-summary";
  for (const [key, value] of summaryRows) {
    const line = document.createElement("div"); line.className = "kv";
    const name = document.createElement("span"); name.textContent = t(key);
    const text = document.createElement("span"); text.textContent = value;
    line.append(name, text); summary.append(line);
  }
  const openHint = document.createElement("span"); openHint.className = "model-open"; openHint.textContent = t("modelEdit");
  head.append(summary, openHint);
  return head;
}

function renderIntegrationChooser(parent) {
  const card = document.createElement("div"); card.className = "card";
  const heading = document.createElement("h3"); heading.textContent = t("integrationChoose"); card.append(heading);
  const hint = document.createElement("p"); hint.className = "muted"; hint.textContent = t("integrationAddHint"); card.append(hint);
  const actions = document.createElement("div"); actions.className = "actions";
  const sip = document.createElement("button"); sip.textContent = t("integrationSip");
  const telnyx = document.createElement("button"); telnyx.textContent = t("integrationTelnyx");
  const cancel = document.createElement("button"); cancel.textContent = t("integrationCancel");
  actions.append(sip, telnyx, cancel); card.append(actions);
  sip.onclick = () => { integrationAdd = "sip"; loadTelephony(); };
  telnyx.onclick = () => { integrationAdd = "telnyx"; loadTelephony(); };
  cancel.onclick = () => { integrationAdd = null; loadTelephony(); };
  parent.append(card);
}

function renderTelnyxPlan(box, plan, onApplied) {
  box.replaceChildren();
  const heading = document.createElement("strong"); heading.textContent = t("telnyxPlanTitle"); box.append(heading);
  if (!plan.ready) {
    const blockers = document.createElement("p"); blockers.className = "voice-fail";
    blockers.textContent = `${t("telnyxBlockers")} ${(plan.blockers || []).join("; ")}`;
    box.append(blockers);
    return;
  }
  const number = document.createElement("select");
  const profile = document.createElement("select");
  for (const [select, options, chosen] of [
    [number, (plan.numbers || []).map(value => [value, value]), plan.caller_id],
    [profile, Object.entries(plan.profiles || {}), plan.outbound_profile_id],
  ]) {
    for (const [value, label] of options) {
      const option = document.createElement("option");
      option.value = value; option.textContent = label;
      select.append(option);
    }
    select.value = chosen;
  }
  box.append(voiceField("telnyxCallerId", number), voiceField("telnyxOutboundProfile", profile));
  const selection = () => ({ caller_id: number.value, outbound_profile_id: profile.value });
  const list = document.createElement("ul");
  for (const action of plan.actions) { const item = document.createElement("li"); item.textContent = action; list.append(item); }
  box.append(list);
  const actions = document.createElement("div"); actions.className = "actions";
  const apply = document.createElement("button"); apply.className = "primary"; apply.textContent = t("telnyxApply");
  const cancel = document.createElement("button"); cancel.textContent = t("integrationCancel");
  const preview = document.createElement("button");
  preview.textContent = t("telnyxRefreshPlan");
  actions.append(preview, apply, cancel); box.append(actions);
  const markChanged = () => {
    apply.disabled = number.value !== plan.caller_id || profile.value !== plan.outbound_profile_id;
  };
  number.onchange = profile.onchange = markChanged;
  preview.onclick = event => { event.preventDefault(); run(async () => {
    renderTelnyxPlan(box, await api("/api/telephony/telnyx/provision/preview", selection()), onApplied);
  }, preview); };
  cancel.onclick = event => { event.preventDefault(); box.replaceChildren(); };
  apply.onclick = event => { event.preventDefault(); run(async () => {
    await api("/api/telephony/telnyx/provision", selection());
    if(onApplied) return onApplied();
    integrationAdd = null; openIntegration = "sip"; await loadTelephony();
  }, apply); };
}

function telnyxCard(report, open) {
  const statusClass = !report.configured ? "missing" : report.ready ? "ok" : "bad";
  const card = integrationCard("telnyx", open);
  card.classList.add("model-" + statusClass);
  card.append(integrationHead(
    "integrationTelnyx",
    t(!report.configured ? "telnyxNotConfigured" : report.ready ? "telnyxReady" : "telnyxNotReady"),
    statusClass === "ok" ? "ok" : statusClass === "bad" ? "bad" : "",
    report.account && report.account.balance !== undefined && report.account.balance !== null
      ? [["telnyxBalance", `${report.account.balance} ${report.account.currency || ""}`.trim()]]
      : [["tokenLabel", t(report.configured ? "tokenConfigured" : "tokenNotConfigured")]],
  ));

  const body = document.createElement("div"); body.className = "model-body";
  const help = document.createElement("p"); help.className = "muted"; help.textContent = t("telnyxHelp"); body.append(help);
  const token = document.createElement("input"); token.type = "password"; token.autocomplete = "off";
  token.placeholder = t(report.configured ? "telnyxTokenStored" : "telnyxToken");
  const save = document.createElement("button"); save.className = "primary"; save.textContent = t("telnyxSave");
  const check = document.createElement("button"); check.textContent = t("telnyxCheck");
  const actions = document.createElement("div"); actions.className = "actions"; actions.append(save, check);
  body.append(voiceField("telnyxToken", token), actions);

  const list = document.createElement("div"); list.className = "telnyx-checks";
  for (const item of report.checks) {
    const row = document.createElement("div"); row.className = "telnyx-check " + item.status;
    const icon = document.createElement("span"); icon.className = "telnyx-icon";
    icon.textContent = { ok: "✓", warn: "!", fail: "✕", unknown: "?" }[item.status] || "?";
    const info = document.createElement("div");
    const label = document.createElement("strong"); label.textContent = item.label;
    const detail = document.createElement("span"); detail.textContent = item.detail ? ` — ${item.detail}` : "";
    info.append(label, detail);
    row.append(icon, info);
    if (item.hint) { const hint = document.createElement("small"); hint.textContent = item.hint; row.append(hint); }
    list.append(row);
  }
  body.append(list);

  const provision = document.createElement("button"); provision.className = "primary"; provision.textContent = t("telnyxProvision");
  const planBox = document.createElement("div"); planBox.className = "telnyx-plan";
  const provisionRow = document.createElement("div"); provisionRow.className = "actions"; provisionRow.append(provision);
  body.append(provisionRow, planBox);
  provision.onclick = event => { event.preventDefault(); run(async () => {
    renderTelnyxPlan(planBox, await api("/api/telephony/telnyx/provision/preview", {}));
  }, provision); };

  if (report.configured) {
    const remove = document.createElement("button"); remove.className = "btn-compact danger"; remove.textContent = t("integrationRemove");
    const removeRow = document.createElement("div"); removeRow.className = "actions"; removeRow.append(remove); body.append(removeRow);
    remove.onclick = event => { event.preventDefault(); run(async () => {
      await api("/api/telephony/telnyx", null, "DELETE");
      integrationAdd = null; openIntegration = null; await loadTelephony();
    }, remove); };
  }

  save.onclick = event => { event.preventDefault(); run(async () => {
    if (!token.value.trim()) { note("telnyxTokenRequired"); return; }
    await api("/api/telephony/telnyx", { token: token.value.trim() }, "PUT");
    integrationAdd = null; openIntegration = "telnyx"; await loadTelephony();
  }, save); };
  check.onclick = event => { event.preventDefault(); run(async () => {
    openIntegration = "telnyx"; await loadTelephony();
  }, check); };
  card.append(body);
  return card;
}

function sipCard(profile, registration, open) {
  const configured = Boolean(profile.host);
  const registered = registration.state === "registered";
  const statusClass = !configured ? "missing" : registered ? "ok" : "bad";
  const card = integrationCard("sip", open);
  card.classList.add("model-" + statusClass);
  card.append(integrationHead(
    "integrationSipName",
    t(configured ? "registration_" + registration.state : "modelNotConfigured"),
    registered ? "ok" : statusClass === "bad" ? "bad" : "",
    [["hostLabel", profile.host || "—"], ["usernameLabel", profile.username || "—"], ["callerIdLabel", profile.caller_id || "—"]],
  ));

  const body = document.createElement("div"); body.className = "model-body";
  const name = document.createElement("input"); name.value = profile.name || "";
  const host = document.createElement("input"); host.value = profile.host || "";
  const port = document.createElement("input"); port.type = "number"; port.value = profile.port ?? 5060;
  const username = document.createElement("input"); username.value = profile.username || "";
  const callerId = document.createElement("input"); callerId.value = profile.caller_id || "";
  const transport = document.createElement("select");
  for (const value of ["udp", "tls"]) { const option = document.createElement("option"); option.value = value; option.textContent = value.toUpperCase(); transport.append(option); }
  transport.value = profile.transport || "udp";
  const password = document.createElement("input"); password.type = "password"; password.autocomplete = "off";
  body.append(
    voiceField("nameLabel", name), voiceField("hostLabel", host), voiceField("portLabel", port),
    voiceField("usernameLabel", username), voiceField("callerIdLabel", callerId),
    voiceField("transportLabel", transport), voiceField("tokenLabel", password),
  );
  const actions = document.createElement("div"); actions.className = "actions";
  const save = document.createElement("button"); save.className = "primary"; save.textContent = t("saveProfile");
  const check = document.createElement("button"); check.textContent = t("telephonyCheck");
  actions.append(save, check);
  if (configured) { const remove = document.createElement("button"); remove.className = "btn-compact danger"; remove.textContent = t("integrationRemove"); actions.append(remove);
    remove.onclick = event => { event.preventDefault(); run(async () => {
      await api("/api/telephony/profile", null, "DELETE");
      integrationAdd = null; openIntegration = null; await loadTelephony();
    }, remove); };
  }
  body.append(actions);
  save.onclick = event => { event.preventDefault(); run(async () => {
    const payload = {
      name: name.value, host: host.value, port: Number(port.value) || 5060, username: username.value,
      caller_id: callerId.value, transport: transport.value, codecs: ["alaw", "ulaw"],
    };
    if (password.value) payload.password = password.value;
    await api("/api/telephony/profile", payload, "PUT");
    password.value = ""; note("voiceProfileSaved");
    integrationAdd = null; openIntegration = "sip"; await loadTelephony();
  }, save); };
  check.onclick = event => { event.preventDefault(); run(async () => {
    openIntegration = "sip"; await loadTelephony();
  }, check); };
  card.append(body);
  return card;
}

function supervisionRow(call, reload) {
  const row = document.createElement("div"); row.className = "status-line";
  const state = call.paused ? t("supervisionPaused") : t("supervisionLive");
  const label = document.createElement("span");
  label.textContent = `${call.key.slice(0, 8)} · ${state} · ${t("supervisionTurns")}: ${call.turns}`;
  const actions = document.createElement("span"); actions.className = "actions";
  const pause = document.createElement("button"); pause.className = "btn-compact";
  pause.textContent = call.paused ? t("supervisionResume") : t("supervisionPause");
  const stop = document.createElement("button"); stop.className = "btn-compact danger"; stop.textContent = t("supervisionStop");
  actions.append(pause, stop);
  pause.onclick = () => run(async () => {
    await api(`/api/calls/runtime/${call.key}/control`, { action: call.paused ? "resume" : "pause" }, "POST");
    await reload();
  }, pause);
  stop.onclick = () => run(async () => {
    await api(`/api/calls/runtime/${call.key}/control`, { action: "stop" }, "POST");
    await reload();
  }, stop);
  row.append(label, actions);
  return row;
}

async function refreshSupervision(list) {
  list.replaceChildren();
  const data = await api("/api/calls/runtime");
  if (!data.calls.length) {
    const empty = document.createElement("p"); empty.className = "muted"; empty.textContent = t("supervisionEmpty");
    list.append(empty); return;
  }
  for (const call of data.calls) list.append(supervisionRow(call, () => refreshSupervision(list)));
}

async function refreshScenario(select, current) {
  const [data, state] = await Promise.all([
    api("/api/calls/runtime/snapshots"),
    api("/api/calls/runtime/snapshot"),
  ]);
  select.replaceChildren();
  if (!data.snapshots.length) {
    const option = document.createElement("option"); option.value = ""; option.textContent = t("supervisionNoSnapshots");
    select.append(option);
  } else {
    for (const snap of data.snapshots) {
      const option = document.createElement("option"); option.value = snap.id;
      const title = snap.title || snap.task_id.slice(0, 8);
      option.textContent = `${title} · ${snap.id.slice(0, 8)}${snap.invalidated ? " · " + t("supervisionStale") : ""}`;
      select.append(option);
    }
    if (state.snapshot_id) select.value = state.snapshot_id;
  }
  const mode = state.explicit ? t("supervisionExplicit") : t("supervisionLatest");
  current.textContent = `${t("supervisionCurrent")}: ${state.snapshot_id ? state.snapshot_id.slice(0, 8) : "—"} (${mode})`;
}

async function renderSupervision() {
  const card = $("telephony-supervision"); card.replaceChildren();
  const heading = document.createElement("h3"); heading.textContent = t("supervisionTitle"); card.append(heading);

  const scenario = document.createElement("div"); scenario.className = "status-lines"; card.append(scenario);
  const scenarioLabel = document.createElement("p"); scenarioLabel.className = "muted"; scenarioLabel.textContent = t("supervisionScenario");
  const select = document.createElement("select"); select.className = "supervision-select";
  const apply = document.createElement("button"); apply.className = "btn-compact"; apply.textContent = t("supervisionApply");
  const latest = document.createElement("button"); latest.className = "btn-compact"; latest.textContent = t("supervisionLatest");
  const current = document.createElement("p"); current.className = "muted";
  const actions = document.createElement("div"); actions.className = "actions"; actions.append(select, apply, latest);
  scenario.append(scenarioLabel, actions, current);

  const refresh = document.createElement("button"); refresh.className = "btn-compact"; refresh.textContent = t("supervisionRefresh");
  const refreshRow = document.createElement("div"); refreshRow.className = "actions"; refreshRow.append(refresh); card.append(refreshRow);
  const list = document.createElement("div"); list.className = "status-lines"; card.append(list);

  refresh.onclick = () => run(async () => {
    await refreshScenario(select, current);
    await refreshSupervision(list);
  }, refresh);
  apply.onclick = () => run(async () => {
    await window.Workspace.selectSnapshot(select.value||null);
    await refreshScenario(select, current);
  }, apply);
  latest.onclick = () => run(async () => {
    await window.Workspace.selectSnapshot(null);
    await refreshScenario(select, current);
  }, latest);

  await Promise.all([refreshScenario(select, current), refreshSupervision(list)]);
}

let telephonyTicket = 0;
// Switching to the tab is instant: cached cards stay while fresh data loads, and the slow
// Telnyx account report (remote API) fills in later without blocking navigation.
async function loadTelephony() {
  const ticket = ++telephonyTicket;
  const parent = $("telephony-integrations");
  show("telephony-panel");
  if (!parent.children.length) {
    const loading = document.createElement("p"); loading.className = "muted"; loading.textContent = t("loadingData");
    parent.append(loading);
  }
  parent.setAttribute("aria-busy", "true");
  const telnyxRequest = api("/api/telephony/telnyx").catch(() => ({ configured: false, ready: false, checks: [] }));
  const [profile, registration] = await Promise.all([
    api("/api/telephony/profile").catch(() => ({})),
    api("/api/telephony/registration").catch(() => ({ state: "unreachable" })),
  ]);
  if (ticket !== telephonyTicket) return;
  const draw = telnyx => {
    parent.replaceChildren();
    const cards = [];
    if (integrationAdd === "choose") renderIntegrationChooser(parent);
    if (telnyx && (telnyx.configured || integrationAdd === "telnyx")) {
      cards.push(telnyxCard(telnyx, integrationAdd === "telnyx" || openIntegration === "telnyx"));
    }
    if (profile.host || integrationAdd === "sip") {
      cards.push(sipCard(integrationAdd==="sip"?{}:profile, registration, integrationAdd === "sip" || openIntegration === "sip"));
    }
    if (!telnyx) {
      const pending = document.createElement("p"); pending.className = "muted"; pending.textContent = t("telnyxLoading");
      cards.unshift(pending);
    } else if (!cards.length) {
      const empty = document.createElement("p"); empty.className = "muted"; empty.textContent = t("integrationEmpty");
      parent.append(empty);
    }
    for (const card of cards) parent.append(card);
  };
  draw(null);
  window.Workspace?.lines();
  telnyxRequest.then(telnyx => {
    if (ticket !== telephonyTicket) return;
    draw(telnyx);
    parent.removeAttribute("aria-busy");
  });
}

$("telephony-add").onclick = () => { integrationAdd = "choose"; openIntegration = null; loadTelephony(); };


async function loadModels() {
  const profiles = await api("/api/voice/profiles");
  const parent = $("models-components"); parent.replaceChildren();
  for (const profile of profiles) parent.append(voiceProfileCard(profile));
  show("models-panel");
}

let statusPaused = false;
let statusWindow = "synthetic_test";
document.querySelectorAll("[data-status-window]").forEach(button => {
  button.classList.toggle("active", button.dataset.statusWindow === statusWindow);
  button.addEventListener("click", () => {
    statusWindow = button.dataset.statusWindow;
    document.querySelectorAll("[data-status-window]").forEach(other => other.classList.toggle("active", other === button));
    run(loadStatus, button);
  });
});
$("status-pause").onclick = () => {
  statusPaused = !statusPaused;
  $("status-pause").textContent = t(statusPaused ? "statusResume" : "statusPause");
};
setInterval(() => {
  if (csrf && !statusPaused && !$("status-panel").hidden) run(loadStatus, $("status-pause"));
}, 5000);

const callMetricStage = {
  listening: "callMetricListening", stt: "callMetricStt", llm: "callMetricLlm",
  tts: "callMetricTts", playback: "callMetricPlayback", paused: "callMetricPaused",
  finished: "callMetricFinished",
};
const callMetricColumns = [
  ["callMetricTime", row => new Date(row.timestamp * 1000).toLocaleTimeString()],
  ["callMetricSession", row => `${row.session.slice(0, 8)} / ${row.turn}`],
  ["STT", row => row.stt_ms],
  ["LLM", row => row.llm_ms],
  ["callMetricBuffer", row => row.tts_buffer_ms],
  ["callMetricFirst", row => row.segment_to_first_pcm_ms],
  ["VAD (ms / RMS)", row => `${row.vad_silence_target_ms} / ${row.vad_rms_threshold}`],
  ["callMetricInput", row => row.utterance_audio_ms],
  ["callMetricOutput", row => row.reply_audio_ms],
  ["Hz", row => String(row.output_rate_hz)],
  ["callMetricEnd", row => row.end_call ? "✓" : "—"],
];

function callMetricProfiles(profiles) {
  return Object.entries(profiles || {}).map(([kind, p]) =>
    `${kind.toUpperCase()} · ${p.model} · ${p.adapter}${p.voice ? ` · ${p.voice}` : ""} · ${p.timeout_s}s`
  ).join(" | ");
}

function renderCallMetricsHistory(turns, history) {
  const table = document.createElement("table");
  const headings = table.createTHead().insertRow();
  for (const [label] of callMetricColumns) {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = t(label);
    headings.append(cell);
  }
  const profilesHeading = document.createElement("th");
  profilesHeading.scope = "col";
  profilesHeading.textContent = t("callMetricProfiles");
  headings.append(profilesHeading);
  const body = table.createTBody();
  for (const turn of turns) {
    const row = body.insertRow();
    for (const [label, value] of callMetricColumns) {
      const field = value(turn);
      const cell = row.insertCell();
      cell.textContent = typeof field === "number" ? `${field} ms` : field;
      if (label === "callMetricFirst") {
        const bar = document.createElement("div");
        bar.className = "call-metrics-bar";
        bar.setAttribute("aria-hidden", "true");
        for (const [stage, duration] of [
          ["stt", turn.stt_ms], ["llm", turn.llm_ms], ["tts", turn.tts_buffer_ms],
        ]) {
          const segment = document.createElement("span");
          segment.dataset.stage = stage;
          segment.style.width = `${Math.min(100, 100 * duration / Math.max(1, field))}%`;
          bar.append(segment);
        }
        cell.append(bar);
      }
    }
    row.insertCell().textContent = callMetricProfiles(turn.profiles);
  }
  history.replaceChildren(table);
}

let callMetricsLoading = false;
let callMetricsHistoryKey = null;
async function refreshCallMetrics() {
  const panel = $("monitor-panel");
  if (window.Workspace?.frozen || !csrf || panel.hidden || document.hidden || callMetricsLoading) return;
  callMetricsLoading = true;
  const status = $("call-metrics-status");
  try {
    const {calls, turns} = await api("/api/calls/runtime/metrics");
    if (panel.hidden||window.Workspace?.frozen) return;
    window.Workspace?.trace(calls,turns);
    status.textContent = t("callMetricsLive");
    const live = $("call-metrics-live");
    live.replaceChildren();
    for (const call of calls) {
      const line = document.createElement("p");
      line.textContent = `${call.key.slice(0, 8)} · ${t(callMetricStage[call.stage])}`;
      const profiles = document.createElement("p");
      profiles.className = "muted";
      profiles.textContent = callMetricProfiles(call.profiles);
      live.append(line, profiles);
    }
    if (!calls.length) live.textContent = t("supervisionEmpty");
    const history = $("call-metrics-history");
    const key = JSON.stringify([t("callMetricTime"), turns.length, turns[0]?.timestamp]);
    if (key !== callMetricsHistoryKey) {
      if (turns.length) renderCallMetricsHistory(turns, history);
      else history.textContent = t("callMetricsEmpty");
      callMetricsHistoryKey = key;
    }
  } catch (error) {
    if (error.message !== "stale_session") status.textContent = t("callMetricsOffline");
  } finally {
    callMetricsLoading = false;
  }
}
setInterval(refreshCallMetrics, 1000);

function renderLoopback(result) {
  const parent = $("loopback-result"); parent.replaceChildren();
  const transcript = document.createElement("p");
  transcript.textContent = `${t("loopbackTranscript")}: ${result.transcript}`;
  const reply = document.createElement("p");
  reply.textContent = `${t("loopbackReply")}: ${result.reply}`;
  const latency = document.createElement("p");
  latency.textContent = `${t("loopbackLatency")}: ${result.total_ms} ${t("latencyUnit")}`;
  parent.append(transcript, reply, latency);
  if (result.audio_base64) {
    const audio = document.createElement("audio");
    audio.controls = true; audio.src = `data:audio/mpeg;base64,${result.audio_base64}`;
    parent.append(audio);
  }
}

$("loopback-run").onclick = () => run(async () => {
  const file = $("loopback-audio").files && $("loopback-audio").files[0];
  if (!file) { note("voiceReferenceRequired"); return; }
  renderLoopback(await api("/api/voice/loopback", { audio_base64: await readAudioBase64(file), format: "wav" }));
}, $("loopback-run"));
$("loopback-record").onclick = () => toggleRecording($("loopback-record"), data => run(async () => {
  renderLoopback(await api("/api/voice/loopback", { audio_base64: data, format: "wav" }));
}, $("loopback-record")));

function readAudioBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

async function encodeWavBase64(blob) {
  const context = new AudioContext();
  const buffer = await context.decodeAudioData(await blob.arrayBuffer());
  const samples = buffer.getChannelData(0);
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (offset, value) => { for (let i = 0; i < value.length; i++) view.setUint8(offset + i, value.charCodeAt(i)); };
  text(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVE");
  text(12, "fmt "); view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, buffer.sampleRate, true); view.setUint32(28, buffer.sampleRate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (const sample of samples) { view.setInt16(offset, Math.max(-1, Math.min(1, sample)) * 0x7fff, true); offset += 2; }
  const bytes = new Uint8Array(view.buffer); let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
}

let voiceRecorder = null, voiceChunks = [];
const VOICE_PROMPTS = [
  { code: "ru", label: "Русский", text: "Жёлтый цыплёнок щиплет сочную черёмуху у широкой реки. Мягкий пушистый котёнок звонко мяукает, а шесть смелых ежей бегут по узкой тропинке. Ясный сокол кружит над полем и зорко смотрит вниз." },
  { code: "en", label: "English", text: "The quick brown fox jumps over the lazy dog. She sells seashells by the seashore. How vexingly quick daft zebras jump! Six thick thistle sticks thrill three thrilled thieves." },
  { code: "de", label: "Deutsch", text: "Fischers Fritz fischt frische Fische, frische Fische fischt Fischers Fritz. Zwölf Boxkämpfer jagen Viktor quer über den großen Sylter Deich. Weiße Riesen reisen leise." },
  { code: "es", label: "Español", text: "El perro de San Roque no tiene rabo porque Ramón Ramírez se lo ha cortado. Tres tristes tigres tragaban trigo en un trigal. El cielo está enladrillado, ¿quién lo desenladrillará?" },
  { code: "fr", label: "Français", text: "Portez ce vieux whisky au juge blond qui fume. Les chaussettes de l'archiduchesse sont-elles sèches, archisèches ? Un chasseur sachant chasser doit savoir chasser sans son chien." },
  { code: "it", label: "Italiano", text: "Trentatré trentini entrarono a Trento, tutti e trentatré trotterellando. Sopra la panca la capra campa, sotto la panca la capra crepa. Apelle figlio di Apollo fece una palla di pelle di pollo." },
];

async function toggleRecording(button, done) {
  if (voiceRecorder) { voiceRecorder.stop(); return; }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const stopMeter = startVoiceMeter(button, stream);
  voiceChunks = []; voiceRecorder = new MediaRecorder(stream);
  voiceRecorder.ondataavailable = event => voiceChunks.push(event.data);
  voiceRecorder.onstop = async () => {
    stopMeter(); button.classList.remove("recording");
    stream.getTracks().forEach(track => track.stop()); voiceRecorder = null;
    button.textContent = t("voiceRecord");
    const blob = new Blob(voiceChunks, { type: "audio/webm" });
    done(await encodeWavBase64(blob), blob);
  };
  voiceRecorder.start(); button.textContent = t("voiceStopRecording"); button.classList.add("recording");
}

function startVoiceMeter(button, stream) {
  const meter = document.createElement("div"); meter.className = "voice-meter";
  const caption = document.createElement("span"); caption.className = "voice-meter-caption"; caption.textContent = t("voiceRecording");
  const timer = document.createElement("b"); timer.className = "voice-meter-timer"; timer.textContent = "0:00";
  const bars = document.createElement("span"); bars.className = "voice-meter-bars";
  const columns = [];
  for (let index = 0; index < 28; index++) { const bar = document.createElement("i"); bars.append(bar); columns.push(bar); }
  meter.append(caption, timer, bars);
  const host = button.closest(".actions") || button;
  host.after(meter);
  const started = Date.now();
  const tick = setInterval(() => {
    const seconds = Math.floor((Date.now() - started) / 1000);
    timer.textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  }, 500);
  let context = null, frame = 0;
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    context = new AudioContext();
    const analyser = context.createAnalyser(); analyser.fftSize = 256;
    context.createMediaStreamSource(stream).connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);
    const draw = () => {
      analyser.getByteFrequencyData(data);
      for (let index = 0; index < columns.length; index++) {
        const level = data[Math.floor(index * data.length / columns.length)] / 255;
        columns[index].style.height = `${8 + level * 20}px`;
      }
      frame = requestAnimationFrame(draw);
    };
    draw();
  } catch { /* A level meter is optional; recording still works without it. */ }
  return () => { clearInterval(tick); if (frame) cancelAnimationFrame(frame); if (context) context.close(); meter.remove(); };
}

function playIcon() {
  const namespace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(namespace, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(namespace, "path");
  path.setAttribute("d", "M8 5v14l11-7z"); svg.append(path);
  return svg;
}

function voiceReferenceRow(profile, reference) {
  const row = document.createElement("div"); row.className = "reference";
  const info = document.createElement("div"); info.className = "reference-info";
  const label = document.createElement("p");
  label.textContent = `${reference.locale} · ${t("voiceReferenceStatus_" + reference.status)} · ${reference.duration_ms} ms`;
  info.append(label);
  const issues = (reference.quality?.issues || []).map(code => t("voiceIssue_" + code)).join(", ");
  if (reference.status === "failed") {
    const reason = document.createElement("p"); reason.className = "voice-fail";
    const bits = [];
    if (issues) bits.push(`${t("voiceQualityIssues")} ${issues}`);
    if (typeof reference.match_ratio === "number") bits.push(`${t("voiceMatch")} ${Math.round(reference.match_ratio * 100)}%`);
    reason.textContent = `${t("voiceFailReason")}: ${bits.join(" · ") || t("voiceFailUnknown")}`;
    if (reference.recognized) reason.textContent += `. ${t("voiceRecognized")}: «${reference.recognized}»`;
    info.append(reason);
  }
  const actions = document.createElement("div"); actions.className = "actions";
  const play = document.createElement("button"); play.className = "btn-icon"; play.title = t("voicePlay"); play.setAttribute("aria-label", t("voicePlay")); play.append(playIcon());
  const verify = document.createElement("button"); verify.className = "btn-compact"; verify.textContent = t("voiceVerify");
  const remove = document.createElement("button"); remove.className = "btn-compact danger"; remove.textContent = t("voiceDelete");
  actions.append(play, verify, remove); row.append(info, actions);
  play.onclick = () => {
    row.querySelectorAll("audio").forEach(node => node.remove());
    const audio = document.createElement("audio"); audio.controls = true; audio.autoplay = true;
    audio.src = `/api/voice/voices/${profile.id}/references/${reference.id}/audio`;
    row.append(audio);
  };
  verify.onclick = () => run(async () => {
    await api(`/api/voice/voices/${profile.id}/references/${reference.id}/verify`, {});
    await loadVoices();
  }, verify);
  remove.onclick = () => run(async () => {
    await api(`/api/voice/voices/${profile.id}/references/${reference.id}`, null, "DELETE");
    await loadVoices();
  }, remove);
  return row;
}

function voiceStep(number, titleKey) {
  const section = document.createElement("section"); section.className = "voice-step";
  const title = document.createElement("h4"); title.textContent = `${number} · ${t(titleKey)}`;
  section.append(title);
  return section;
}

function voiceProfileBlock(profile) {
  const card = document.createElement("div"); card.className = "card voice-card";
  const heading = document.createElement("h3");
  const name = document.createElement("span"); name.textContent = profile.display_name;
  const badge = document.createElement("span");
  badge.className = "badge " + (profile.active ? "ok" : "");
  badge.textContent = t(profile.active ? "voiceActive" : "voiceInactive");
  heading.append(name, badge); card.append(heading);

  const locale = document.createElement("input"); locale.hidden = true;
  const transcript = document.createElement("input"); transcript.hidden = true;

  // Step 1 — choose a language, read the prepared text, record.
  const step1 = voiceStep("1", "voiceStepRecord");
  const promptLabel = document.createElement("label");
  const promptSpan = document.createElement("span"); promptSpan.textContent = t("voicePromptLanguage");
  const promptSelect = document.createElement("select");
  for (const prompt of VOICE_PROMPTS) {
    const option = document.createElement("option"); option.value = prompt.code; option.textContent = prompt.label; promptSelect.append(option);
  }
  promptLabel.append(promptSpan, promptSelect);
  const promptText = document.createElement("blockquote"); promptText.className = "voice-prompt-text";
  const setPrompt = () => {
    const prompt = VOICE_PROMPTS.find(item => item.code === promptSelect.value) || VOICE_PROMPTS[0];
    promptText.textContent = prompt.text;
    locale.value = prompt.code;
    transcript.value = prompt.text;
  };
  promptSelect.onchange = setPrompt;
  const hint = document.createElement("p"); hint.className = "voice-hint"; hint.textContent = t("voiceRecordHint");
  const recordButton = document.createElement("button"); recordButton.className = "primary"; recordButton.textContent = t("voiceRecord");
  const fileLabel = document.createElement("label"); fileLabel.className = "voice-upload";
  const fileSpan = document.createElement("span"); fileSpan.textContent = t("voiceUpload");
  const file = document.createElement("input"); file.type = "file"; file.accept = "audio/wav,audio/webm";
  fileLabel.append(fileSpan, file);
  const addButton = document.createElement("button"); addButton.textContent = t("voiceAddReference");
  const recordRow = document.createElement("div"); recordRow.className = "actions";
  recordRow.append(recordButton, fileLabel, addButton);
  const preview = document.createElement("div");
  step1.append(promptLabel, promptText, hint, recordRow, preview);
  card.append(step1);
  setPrompt();

  const showPreview = blob => {
    preview.replaceChildren();
    const audio = document.createElement("audio"); audio.controls = true;
    if (typeof URL !== "undefined" && URL.createObjectURL) audio.src = URL.createObjectURL(blob);
    preview.append(audio);
  };
  const submit = async data => {
    await api(`/api/voice/voices/${profile.id}/references`, {
      locale: locale.value || "ru", format: "wav", audio_base64: data, transcript: transcript.value || null,
    });
    await loadVoices();
  };
  addButton.onclick = () => run(async () => {
    const chosen = file.files && file.files[0];
    if (!chosen) { note("voiceReferenceRequired"); return; }
    showPreview(chosen);
    await submit(await readAudioBase64(chosen));
  }, addButton);
  recordButton.onclick = () => toggleRecording(recordButton, (data, blob) => {
    showPreview(blob);
    run(() => submit(data), recordButton);
  });

  // Step 2 — recorded samples.
  const step2 = voiceStep("2", "voiceStepSamples");
  if (!(profile.references || []).length) {
    const empty = document.createElement("p"); empty.className = "muted"; empty.textContent = t("voiceNoReferences");
    step2.append(empty);
  } else {
    for (const reference of profile.references) step2.append(voiceReferenceRow(profile, reference));
  }
  card.append(step2);

  // Step 3 — activation.
  const step3 = voiceStep("3", "voiceStepActivate");
  const verified = (profile.references || []).some(reference => reference.status === "verified");
  const activate = document.createElement("button"); activate.className = "primary"; activate.textContent = t("voiceActivate");
  activate.disabled = !verified;
  if (!verified) activate.title = t("voiceActivateNeedsVerified");
  const removeProfile = document.createElement("button"); removeProfile.className = "btn-compact danger"; removeProfile.textContent = t("voiceDelete");
  const profileActions = document.createElement("div"); profileActions.className = "actions profile-actions";
  profileActions.append(activate, removeProfile); step3.append(profileActions);
  if (!verified) { const need = document.createElement("p"); need.className = "muted"; need.textContent = t("voiceActivateNeedsVerified"); step3.append(need); }
  card.append(step3);
  activate.onclick = () => run(async () => {
    await api(`/api/voice/voices/${profile.id}/activate`, {});
    await loadVoices();
  }, activate);
  removeProfile.onclick = () => run(async () => {
    await api(`/api/voice/voices/${profile.id}`, null, "DELETE");
    await loadVoices();
  }, removeProfile);
  return card;
}

async function loadVoices() {
  const [profiles, components] = await Promise.all([
    api("/api/voice/voices"),
    api("/api/voice/profiles").catch(() => []),
  ]);
  const parent = $("voices-list"); parent.replaceChildren();
  const stt = (components || []).find(item => item.component === "stt" && item.active);
  if (stt && stt.placeholder) {
    const warning = document.createElement("p"); warning.className = "voice-warning"; warning.textContent = t("voiceFakeSttWarning");
    parent.append(warning);
  }
  for (const profile of profiles) parent.append(voiceProfileBlock(profile));
  show("voices-panel");
}

$("voice-create").onclick = () => run(async () => {
  const name = $("voice-name").value.trim();
  if (!name) { note("voiceNameRequired"); return; }
  await api("/api/voice/voices", { display_name: name, consent_confirmed: $("voice-consent").checked });
  $("voice-name").value = ""; $("voice-consent").checked = false;
  await loadVoices();
}, $("voice-create"));

document.querySelectorAll("[data-language]").forEach(button => button.addEventListener("click", () => {
  language = button.dataset.language; localStorage.setItem("aidovox_ui_language", language); $("language-menu").open = false; translate();
}));
const THEME_KEY = "aidovox_ui_theme";
let theme = localStorage.getItem(THEME_KEY) || "system";
function applyTheme() {
  const root = document.documentElement;
  if (root && root.dataset) {
    if (theme === "system") delete root.dataset.theme; else root.dataset.theme = theme;
  }
  document.querySelectorAll("[data-theme-value]").forEach(button => {
    button.setAttribute("aria-pressed", String(button.dataset.themeValue === theme));
  });
}
document.querySelectorAll("[data-theme-value]").forEach(button => button.addEventListener("click", () => {
  theme = button.dataset.themeValue; localStorage.setItem(THEME_KEY, theme); $("appearance-menu").open = false; applyTheme();
}));
applyTheme();
const PALETTE_KEY = "aidovox_ui_palette";
let palette = localStorage.getItem(PALETTE_KEY) || "warm";
function applyPalette() {
  const root = document.documentElement;
  if (root && root.dataset) {
    if (palette === "warm") delete root.dataset.palette; else root.dataset.palette = palette;
  }
  document.querySelectorAll("[data-palette-value]").forEach(button => {
    button.setAttribute("aria-pressed", String(button.dataset.paletteValue === palette));
  });
}
document.querySelectorAll("[data-palette-value]").forEach(button => button.addEventListener("click", () => {
  palette = button.dataset.paletteValue; localStorage.setItem(PALETTE_KEY, palette); $("appearance-menu").open = false; applyPalette();
}));
applyPalette();
if (typeof document.addEventListener === "function") {
  document.addEventListener("click", event => {
    document.querySelectorAll("details.menu[open]").forEach(menu => {
      if (!menu.contains(event.target)) menu.open = false;
    });
  });
}
async function openCallTranscript(id,item) {
  const account = currentAccount;
  const turns = !id ? [] : await api(`/api/calls/runtime/history/${encodeURIComponent(id)}`);
  if (account !== currentAccount || $("history-panel").hidden) return;
  const heading = document.createElement("h2");
  heading.textContent = t("realCallTranscript");
  const list = chatView(turns);
  const remove = document.createElement("button");
  remove.textContent = t("deleteTranscript");
  remove.onclick = () => run(async () => {
    if (!(await askConfirm(t("confirmDeleteTranscript"), { ok: t("deleteTranscript"), danger: true }))) return;
    await api(`/api/artifacts/${encodeURIComponent(id)}`, undefined, "DELETE");
    await loadHistory();
  }, remove);
  $("call-transcript").replaceChildren();
  if (item?.outcome) $("call-transcript").append(resultView(item.outcome));
  if (item?.retry) $("call-transcript").append(retryView(item.retry));
  window.Workspace?.audio(item);
  if(id) $("call-transcript").append(heading,list,remove);
  $("call-transcript").scrollIntoView?.({block:"start"});
}

async function loadHistory() {
  const version = editVersion;
  const account = currentAccount;
  const [simulations, calls] = await Promise.all([
    api("/api/simulations"), administrator?api("/api/calls/runtime/history"):[],
  ]);
  if (version !== editVersion || account !== currentAccount) return;
  const history = $("history");
  history.replaceChildren();
  $("call-transcript").replaceChildren();
  const items = [
    ...simulations.map(item => ({at: item.started_at, label: t(item.state), open: () => openCall(item.id)})),
    ...calls.map(item => ({at: item.created_at, label: [item.title,item.outcome&&outcomeText(item.outcome.outcome),item.audio?t("recorded"):item.transcript_id&&t("realCallTranscript")].filter(Boolean).join(" · "), open: () => openCallTranscript(item.transcript_id,item)})),
  ].sort((a, b) => b.at - a.at);
  for (const item of items) {
    card(history, `${item.label} · ${new Date(item.at * 1000).toLocaleString(language)}`, item.open);
  }
  if (!items.length) history.textContent = t("noRuns");
  show("history-panel");
}

document.querySelectorAll("[data-home]").forEach(logo => logo.addEventListener("click", () => {
  if (currentAccount) document.querySelector('#rail [data-route="home"]')?.click();
}));
document.querySelectorAll("[data-route]").forEach(button => button.addEventListener("click", () => run(async () => {
  if (Library.hasChanges()) {note("unsaved");return}
  if (dirty) {
    if (!(await askConfirm(language==="ru"?"Несохранённые изменения сценария будут потеряны.":"Unsaved scenario changes will be lost.", { title: language==="ru"?"Выйти без сохранения?":"Discard changes?", ok: language==="ru"?"Выйти":"Discard", danger: true }))) return;
    dirty=false;editVersion++;
  }
  if (await window.Workspace?.route(button.dataset.route)) return;
  if (button.dataset.route === "tasks") await loadTasks();
  else if (button.dataset.route === "library") await Library.open("people");
  else if (button.dataset.route === "models") await loadModels();
  else if (button.dataset.route === "status") await loadStatus();
  else if (button.dataset.route === "telephony") await loadTelephony();
  else if (button.dataset.route === "voices") await loadVoices();
  else await loadHistory();
}, button)));
$("auth-form").addEventListener("submit", event => { event.preventDefault(); run(async () => {
  const form = event.target, username = form.elements.username.value, password = form.elements.password.value;
  if (setup) {
    if (password !== form.elements.confirm_password.value) throw new Error("setupPasswordMismatch");
    await api("/auth/bootstrap", {username, password, setup_token: form.elements.setup_token.value});
  }
  const me = await api("/auth/login", {username, password}); form.reset(); const first = setup; setup=false; await signedIn(me); if(first && administrator) await window.Workspace?.wizard();
}, $("auth-submit")); });
$("logout").onclick = () => run(async () => { if (Library.hasChanges() || dirty) { note("unsaved"); return; } Library.reset(); await api("/auth/logout", {}); await showLogin(); });
$("demo").onclick = () => run(async () => { task = await api("/api/simulation-demo", {}); editTask(); }, $("demo"));
$("document").oninput = () => { invalidateDraft(); drawDraftSummary(); };
$("scenario-form").addEventListener("submit", event => event.preventDefault());
$("editor-mode").onclick = () => run(() => {
  if (factDraft || outputDraft) { note(factDraft ? "factApplyFirst" : "outputApplyFirst"); return; }
  if (advancedEditor) openFormEditor();
  else { advancedEditor = true; setEditorMode(); }
}, $("editor-mode"));
$("discard").onclick = () => { editTask(); note("draftSaved"); };
$("back-editor").onclick = () => { $("confirm-check").checked = false; show("editor"); updateButtons(); };
window.addEventListener("beforeunload", event => { if (dirty || Library.hasChanges()) { event.preventDefault(); event.returnValue = ""; } });
$("save").onclick = () => run(async () => {
  if (factDraft || outputDraft) { note(factDraft ? "factApplyFirst" : "outputApplyFirst"); return; }
  if (reconcileParticipants()) { drawEditor(); return; }
  const version = editVersion, id = task.id;
  const payload={document: documentDraft(), expected_revision: task.revision};
  if(!id) {
    for(const path of ["metadata.title","target.organization","target.phone_number","objective.primary"]){
      if(!TaskEditor.get(payload.document,path)?.trim()){
        const el=$("field-"+path);
        if(el){revealControl(el);el.focus()}
        $("message").textContent=language==="ru"?"Заполните обязательные поля адресата и цели.":"Fill in recipient and objective.";return
      }
    }
  }
  let saved;
  try { saved=id?await api(`/api/tasks/${id}`,payload,"PUT"):await api("/api/tasks",payload.document); }
  catch(error) {
    if(![401,403].includes(error.status)) throw error;
    await refreshSession();
    if(task?.id !== id) return;
    saved=id?await api(`/api/tasks/${id}`,payload,"PUT"):await api("/api/tasks",payload.document);
  }
  if (task?.id !== id) return;
  task = saved;
  if (version !== editVersion) { $("task-title").textContent = `${task.title} · ${task.revision}`; note("savedWithChanges"); }
  else { editTask(); note("saved"); }
}, $("save"));
$("validate").onclick = () => run(async () => {
  if (dirty || Library.hasChanges()) { note("unsaved"); return; }
  const version = editVersion, id = task.id;
  const result = await api(`/api/tasks/${id}/validate`, {});
  if (task?.id !== id || version !== editVersion) return;
  validated = result.valid; showIssues(result.issues);
  $("draft-status").textContent = t(validated ? "draftValid" : "invalid");
  note(result.valid ? "valid" : "invalid");
}, $("validate"));
$("preflight").onclick = () => run(async () => {
  if (dirty || !validated) { note("unsaved"); return; }
  const version = editVersion, id = task.id;
  const result = await api(`/api/tasks/${id}/preflight`, {});
  if (task?.id !== id || version !== editVersion) return;
  snapshot = result.snapshot; startKey = crypto.randomUUID();
  $("confirm-check").checked = false; drawPreflight(); show("preflight-panel");
}, $("preflight"));
$("confirm-check").onchange = updateButtons;
$("confirm-external").onclick = () => run(async () => {
  if (!snapshot || snapshot.dialogue_boundary !== "external_agent" || !$("confirm-check").checked || dirty) return;
  const id = snapshot.id;
  await api(`/api/preflights/${id}/confirm`, {});
  if (snapshot?.id !== id || dirty) return;
  confirmedSnapshotId = id; note("externalConfirmed");
  discoverySnapshotId = id; nextDiscoveryAt = 0; discoveryUntil = Date.now() + DISCOVERY_WINDOW_MS;
}, $("confirm-external"));
window.addEventListener("hashchange", () => {
  const id = window.location?.hash.match(/^#preflight-([a-f0-9-]{36})$/)?.[1];
  if (id && currentAccount) run(() => openPreflight(id));
});
$("start").onclick = () => run(async () => {
  await api(`/api/preflights/${snapshot.id}/confirm`, {});
  const started = await api("/api/simulations", {snapshot_id: snapshot.id, idempotency_key: startKey, test_driver_confirmed: true});
  await openCall(started.id);
}, $("start"));
$("return-call").onclick = () => run(() => { if (dirty || Library.hasChanges()) { note("unsaved"); return; } return openCall(activeId); });
$("active-stop").onclick = () => run(async () => {
  const id = activeId;
  if (!id) return;
  refreshActive(await api(`/api/simulations/${id}/control`, {operation:"stop"}));
}, $("active-stop"));
$("decision-kind").onchange = () => {
  const kind = $("decision-kind").value;
  $("ref-label").hidden = !["disclose", "repeat_value", "confirm_value"].includes(kind); $("action-label").hidden = kind !== "action"; $("money-fields").hidden = kind !== "action"; drawOptions();
};
$("turn-form").addEventListener("submit", event => { event.preventDefault(); run(async () => {
  const kind = call?.driver === "external_agent" ? "continue" : $("decision-kind").value, decision = {kind};
  if (["disclose", "repeat_value", "confirm_value"].includes(kind)) decision.ref = $("field-ref").value;
  if (["repeat_value", "confirm_value"].includes(kind)) decision.evidence_event_id = call.verification.find(v => v.ref === decision.ref)?.anchor_event_id;
  if (kind === "action") {
    decision.action = $("action-ref").value;
    if ($("amount").value) { decision.amount = $("amount").value; decision.currency = $("currency").value; }
  }
  const payload = {text: $("callee").value, decision}; const fingerprint = JSON.stringify(payload);
  if (turnRequest?.fingerprint !== fingerprint) turnRequest = {fingerprint, id: crypto.randomUUID()};
  refreshCall(await api(`/api/simulations/${call.id}/turns`, {...payload, request_id: turnRequest.id}));
  turnRequest = null; $("callee").value = "";
}, event.submitter); });
for (const [id, operation] of [["pause", null], ["stop", "stop"]]) $(id).onclick = () => run(async () => {
  refreshCall(await api(`/api/simulations/${call.id}/control`, {operation: operation || (call.state === "active.paused" ? "resume" : "pause")}));
}, $(id));
$("coach-form").addEventListener("submit", event => { event.preventDefault(); run(async () => {
  refreshCall(await api(`/api/simulations/${call.id}/control`, {operation: "coach", text: $("coaching").value})); $("coaching").value = "";
}, event.submitter); });
for (const [id, approved] of [["approve", true], ["deny", false]]) $(id).onclick = () => run(async () => {
  refreshCall(await api(`/api/simulations/${call.id}/approval`, {approval_id: call.pending.id, approved}));
}, $(id));
function pinEvidenceDraft() {
  if (evidenceDraft) return;
  const ref = $("evidence-field").value;
  evidenceDraft = {ref, anchor: call?.verification.find(v => v.ref === ref)?.anchor_event_id || null};
}
$("evidence-field").onchange = () => { evidenceDraft = null; pinEvidenceDraft(); };
$("evidence-event").onchange = pinEvidenceDraft;
$("evidence-quote").oninput = pinEvidenceDraft;
$("evidence-reset").onclick = () => {
  evidenceDraft = null; evidenceRequest = null; $("evidence-quote").value = ""; $("evidence-event").value = "";
};
$("evidence-form").addEventListener("submit", event => { event.preventDefault(); run(async () => {
  pinEvidenceDraft();
  const payload = {ref:evidenceDraft.ref, expected_event_id:evidenceDraft.anchor, operation:$("evidence-operation").value, event_id:$("evidence-event").value, quote:$("evidence-quote").value};
  const fingerprint = JSON.stringify(payload);
  if (evidenceRequest?.fingerprint !== fingerprint) evidenceRequest = {fingerprint, id:crypto.randomUUID()};
  refreshCall(await api(`/api/simulations/${call.id}/verification`, {...payload, request_id:evidenceRequest.id}));
  evidenceDraft = null; evidenceRequest = null; $("evidence-quote").value = "";
  drawOptions();
}, event.submitter); });
async function discoverActiveRun() {
  const id = discoverySnapshotId, epoch = sessionEpoch;
  if (!id) return;
  const history = await api("/api/simulations");
  if (epoch !== sessionEpoch || discoverySnapshotId !== id) return;
  const run = history.find(item => item.snapshot_id === id && !terminal(item));
  if (!run) return;
  discoverySnapshotId = null; activeId = run.id;
  $("active-strip").hidden = !$("call-panel").hidden;
  updateButtons();
}

async function pollState() {
  updateClock();
  if (!csrf || polling) return;
  polling = true;
  try {
    if (activeId) refreshActive(await api(`/api/simulations/${activeId}`));
    else if (discoverySnapshotId && Date.now() >= nextDiscoveryAt && Date.now() < discoveryUntil) {
      nextDiscoveryAt = Date.now() + DISCOVERY_INTERVAL_MS;
      await discoverActiveRun();
    }
  }
  catch (error) { if (error.status === 401) { if (Library.hasChanges()) Library.expire(); else if(task && dirty) note("draftSession"); else await showLogin(); } else if (error.message !== "stale_session") note("lost"); }
  finally { polling = false; }
}
setInterval(pollState, 1000);
translate();
window.addEventListener("DOMContentLoaded",()=>run(async () => { try { await signedIn(await api("/auth/me")); } catch (error) { if (error.status === 401) await showLogin(); else throw error; } }));
