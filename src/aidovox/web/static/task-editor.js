"use strict";

// Explicit bindings to the versioned scenario, not a second schema/validator.
const TaskEditor = (() => {
  const modes = [["allowed", "Разрешено", "Allowed"], ["requires_approval", "По подтверждению", "Requires approval"], ["forbidden", "Запрещено", "Forbidden"]];
  const sections = [
    {id:"target", ru:"Кому и зачем", en:"Recipient and goal", fields:[
      ["metadata.title", "Название сценария", "Scenario title"],
      ["target.organization", "Компания или адресат", "Company or recipient"],
      ["target.contact_name", "Контактное лицо (необязательно)", "Contact person (optional)", "nullable"],
      ["target.phone_number", "Номер в международном формате (+…)", "International phone number (+…)", "tel"],
      ["objective.primary", "Чего нужно добиться", "Primary objective", "text"],
      ["objective.success_criteria", "Критерии успеха", "Success criteria", "lines"],
      ["objective.acceptable_outcomes", "Допустимые альтернативные результаты", "Acceptable alternative outcomes", "lines"],
    ]},
    {id:"data", ru:"Что знает помощник", en:"What the assistant knows", fields:[
      ["context.private_notes","Учитывать, но не озвучивать","For decisions only, do not disclose","text"],
      ["context.shareable_notes","Можно сообщить собеседнику","May be shared with the other party","text"],
      ["context.assumptions", "Предположения — не подтверждённые факты", "Assumptions — not confirmed facts", "lines"],
      ["context.unknowns", "Что пока неизвестно", "What is still unknown", "lines"],
    ]},
    {id:"identity", ru:"От чьего имени", en:"On whose behalf", fields:[
      ["participants.represented_party.relationship_to_caller", "Кем приходится представляемый человек", "Relationship to represented person", "nullable"],
      ["participants.represented_party.authority.basis", "Основание представительства", "Basis of representation", "select", [["direct_request","Личная просьба","Direct request"],["legal_authority","Законное полномочие","Legal authority"],["other","Другое","Other"]]],
      ["participants.represented_party.authority.scope", "Что поручено сделать от его имени", "Scope of representation", "nullable"],
      ["participants.represented_party.authority.confirmed_by_user", "Подтверждаю полномочия для этого человека", "Confirm authority for this person", "boolean", [["false","Не подтверждено","Not confirmed"],["true","Подтверждаю","I confirm"]]],
      ["identity.target_relationship.participant", "Кто связан с адресатом", "Whose relationship to the recipient", "select", [["caller","Я","Caller"],["represented_party","Представляемый человек","Represented person"]]],
      ["identity.target_relationship.value", "Отношение к адресату (например, клиент)", "Relationship to recipient (e.g. customer)"],
      ["identity.representation_disclosure.mode", "Когда сообщать о представительстве", "When to disclose representation", "select", [["not_applicable","Не применимо","Not applicable"],["at_start","В начале","At the start"],["on_request","По запросу","On request"],["custom","Свой текст","Custom text"]]],
      ["identity.ai_disclosure.mode", "Как сообщать об AI", "AI disclosure", "select", [["announce_at_start","В начале","At the start"],["on_request","По запросу","On request"],["custom","Свой текст","Custom text"],["none","Не сообщать","Do not announce"]]],
      ["identity.ai_disclosure.text", "Текст представления AI", "AI disclosure wording", "nullable"],
      ["identity.representation_disclosure.text", "Текст о представительстве (если применимо)", "Representation wording (if applicable)", "nullable"],
    ]},
    {id:"conversation", ru:"Как говорить", en:"How to talk", fields:[
      ["conversation.language.primary_locale", "Начальный язык", "Primary conversation language (BCP 47)"],
      ["conversation.language.when_other_language", "Смена языка", "If the callee uses another language", "select", [["ask_and_switch","По явной просьбе","On explicit request"],["manual","Только вручную","Manually only"],["stay_on_primary","Остаться на основном","Stay on primary"],["end_call","Завершить звонок","End the call"]]],
      ["conversation.language.allowed_fallback_locales", "Разрешённые запасные языки", "Allowed fallback languages", "lines"],
      ["conversation.language.require_ready_voice_reference", "Требовать готовый голос для языка", "Require a ready voice for the language", "boolean"],
      ["conversation.opening", "Начало разговора", "Opening", "text"],
      ["conversation.strategy", "Как вести разговор", "Conversation strategy", "lines"],
      ["conversation.required_questions", "Обязательные вопросы", "Required questions", "lines"],
      ["conversation.off_topic.redirect_attempts", "Попытки вернуть разговор к цели", "Attempts to return to the objective", "integer"],
      ["conversation.off_topic.after_limit", "После исчерпания попыток", "After redirect attempts", "select", [["return_to_goal_or_end","Вернуться к цели или завершить","Return to objective or end"],["request_human","Запросить решение человека","Request human decision"],["end_call","Завершить звонок","End the call"]]],
      ["conversation.ivr.preferred_departments", "Предпочтительные отделы IVR", "Preferred IVR departments", "lines"],
      ["conversation.ivr.max_navigation_attempts", "Максимум попыток навигации IVR", "Maximum IVR navigation attempts", "integer"],
      ["conversation.hold.max_hold_seconds", "Максимальное ожидание на линии, с", "Maximum hold, seconds", "integer"],
      ["conversation.hold.announce_to_human_after_seconds", "Сообщить человеку об ожидании через, с", "Notify human about hold after, seconds", "integer"],
      ["conversation.voicemail.mode", "Голосовая почта", "Voicemail", "fixed", [["disabled","Не оставлять сообщение, завершить звонок","Leave no message, end the call"]]],
      ["conversation.survey.mode", "Просьба оценить разговор", "Request to rate the call", "select", [["decline","Отказаться и завершить","Decline and hang up"],["rate","Оценить честно по итогу","Rate honestly by the outcome"]]],
      ["conversation.exception_templates.external_agent_unavailable", "Шаблон: внешний агент недоступен", "Template: external agent unavailable"],
      ["conversation.exception_templates.protected_data_request", "Шаблон: запрос защищённых данных", "Template: protected data request"],
      ["conversation.exception_templates.emergency_end", "Шаблон: экстренное завершение", "Template: emergency end"],
    ]},
    {id:"authority", ru:"Что можно обещать", en:"What may be promised", fields:[
      ["authority.allowed_actions", "Разрешённые действия", "Allowed actions", "lines"],
      ["authority.requires_approval", "Действия по подтверждению", "Actions requiring approval", "lines"],
      ["authority.forbidden_actions", "Запрещённые действия", "Forbidden actions", "lines"],
      ["authority.monetary_limit.amount", "Максимальное финансовое обязательство", "Maximum financial commitment", "money"],
      ["authority.monetary_limit.currency", "Валюта обязательства", "Commitment currency"],
      ["authority.accept_within_limit", "Цена в пределах этой суммы", "A price within this amount", "boolean", [["false","Передать предложение мне","Pass the offer on to me"],["true","Помощник соглашается сам","The assistant agrees itself"]]],
    ]},
    {id:"schedule", ru:"Когда звонить", en:"When to call", fields:[
      ["schedule.allowed_window.days", "Дни звонков", "Call days", "lines"],
      ["schedule.allowed_window.start_local", "С (местное время)", "From (local time)", "time"],
      ["schedule.allowed_window.end_local", "До (местное время)", "Until (local time)", "time"],
      ["schedule.expires_at", "Срок действия (ISO 8601 с часовым поясом)", "Expires at (ISO 8601 with time zone)"],
      ["schedule.not_before", "Не раньше (ISO 8601 с часовым поясом, необязательно)", "Not before (ISO 8601 with time zone, optional)", "nullable"],
      ["schedule.timezone", "Часовой пояс расписания (IANA)", "Schedule time zone (IANA)"],
      ["schedule.when_missed", "Если разрешённое окно пропущено", "When the allowed window is missed", "select", [["next_allowed_window","Следующее разрешённое окно","Next allowed window"],["require_approval","Запросить подтверждение","Require approval"],["cancel","Отменить","Cancel"]]],
      ["conversation.retry.enabled", "Повторные попытки", "Retries", "boolean"],
      ["conversation.retry.max_additional_attempts", "Максимум дополнительных попыток", "Maximum additional attempts", "integer"],
      ["conversation.retry.interval_seconds", "Интервал между попытками, с", "Retry interval, seconds", "integer"],
      ["conversation.retry.retry_on", "Когда предлагать повтор (коды исхода: no_connection, dropped, closed, callback_promised, hung_up, silent, hold_limit, ivr_failed, voicemail, service_failure)", "When to offer a repeat (outcome codes: no_connection, dropped, closed, callback_promised, hung_up, silent, hold_limit, ivr_failed, voicemail, service_failure)", "lines"],
      ["conversation.retry.authorization", "Подтверждение повторных попыток", "Retry authorization", "select", [["preapproved_in_task","Заранее в сценарии","Preapproved in task"],["before_each_attempt","Перед каждой попыткой","Before each attempt"]]],
      ["conversation.retry.respect_schedule_window", "Соблюдать разрешённое окно", "Respect schedule window", "boolean"],
    ]},
    {id:"limits", ru:"Контроль и безопасность", en:"Control and safety", fields:[
      ["safety.max_call_duration_seconds", "Максимальная длительность звонка, с", "Maximum call duration, seconds", "integer"],
      ["safety.max_call_cost.amount", "Бюджет одного звонка", "Per-call budget", "money"],
      ["safety.max_call_cost.currency", "Валюта бюджета звонка", "Call budget currency"],
      ["safety.max_task_total_cost.amount", "Бюджет всей задачи", "Total task budget", "money"],
      ["safety.max_task_total_cost.currency", "Валюта бюджета задачи", "Task budget currency"],
      ["safety.hangup_when", "Когда завершать звонок", "When to hang up", "lines"],
      ["human_control.supervision", "Режим наблюдения человека", "Human supervision", "select", [["live","Во время разговора","Live"],["result_only","Только результат","Result only"]]],
      ["human_control.allow_text_coaching", "Разрешить текстовые подсказки", "Allow text coaching", "boolean"],
      ["human_control.allow_voice_takeover", "Перехват голосом", "Voice takeover", "fixed", [["false","Отключён · зафиксировано для MVP","Disabled · fixed in MVP"]]],
      ["human_control.approval_timeout_seconds", "Ожидание подтверждения человека, с", "Human approval timeout, seconds", "integer"],
      ["human_control.ephemeral_input.allow_one_time_code", "Разрешить одноразовый код", "Allow one-time code", "boolean"],
      ["human_control.ephemeral_input.ttl_seconds", "Срок одноразового ввода, с", "One-time input lifetime, seconds", "integer"],
      ["human_control.ephemeral_input.single_use", "Удалять после первого использования", "Single use", "boolean"],
      ["human_control.ephemeral_input.persist", "Сохранение одноразового ввода", "Persist one-time input", "fixed", [["false","Не сохраняется · зафиксировано для MVP","Never persisted · fixed in MVP"]]],
      ["human_control.intervene_when", "Когда нужно решение человека", "When to request human intervention", "lines"],
    ]},
    {id:"result", ru:"Результат и хранение", en:"Result and retention", fields:[
      ["output.summary_language", "Язык итогового отчёта", "Report language"],
      ["written_followup.mode", "Просить письменное подтверждение", "Request written follow-up", "select", [["disabled","Не просить","Disabled"],["preferred","Желательно","Preferred"],["required","Обязательно","Required"]]],
      ["written_followup.request", "Что попросить прислать", "What to request in writing", "lines"],
      ["written_followup.capture_promised_timeframe", "Запросить и записать обещанный срок", "Request and capture the promised timeframe", "boolean", [["false","Нет","No"],["true","Да","Yes"]]],
      ["runtime.dialogue_driver", "Кто ведёт диалог", "Dialogue engine", "select", [["builtin_llm","Встроенная LLM","Built-in LLM"],["external_agent","Внешний агент (MCP)","External agent (MCP)"],["none","Без мозга — только диагностика","No engine — diagnostics only"]]],
    ]},
  ];
  // Rarely changed fields render inside the section's collapsed "More" block.
  const advanced = new Set([
    "conversation.language.require_ready_voice_reference", "conversation.off_topic.redirect_attempts",
    "conversation.off_topic.after_limit", "conversation.ivr.preferred_departments", "conversation.ivr.max_navigation_attempts",
    "conversation.hold.max_hold_seconds", "conversation.hold.announce_to_human_after_seconds", "conversation.survey.mode",
    "conversation.exception_templates.external_agent_unavailable", "conversation.exception_templates.protected_data_request",
    "conversation.exception_templates.emergency_end", "schedule.when_missed",
    "conversation.retry.retry_on", "conversation.retry.authorization", "conversation.retry.respect_schedule_window",
    "safety.hangup_when", "human_control.approval_timeout_seconds", "human_control.ephemeral_input.allow_one_time_code",
    "human_control.ephemeral_input.ttl_seconds", "human_control.ephemeral_input.single_use",
    "human_control.intervene_when", "runtime.dialogue_driver",
  ]);
  // Durations stored in seconds but edited in minutes.
  const minutes = new Set(["safety.max_call_duration_seconds", "conversation.hold.max_hold_seconds",
    "conversation.hold.announce_to_human_after_seconds", "conversation.retry.interval_seconds"]);
  const get = (doc, path) => path.split(".").reduce((value, key) => value?.[key], doc);
  function fields(doc) {
    const result = sections.flatMap(section => section.fields.map(([path, ru, en, kind = "string", options]) => ({path, ru, en, kind, options, section:section.id})));
    if(doc.retention?.mode === "explicit" && doc.retention.explicit) {
      const policies=[["discard_after_call","Удалить после звонка","Discard after call"],["duration","Хранить указанный срок","Keep for a duration"],["until_deleted","До ручного удаления","Until manually deleted"]];
      for(const [name,ru,en] of [["audio","Аудио","Audio"],["transcript","Текст разговора","Transcript"],["result","Результат","Result"],["audit_log","Журнал аудита","Audit log"]]) {
        if(!doc.retention.explicit[name]) continue;
        const add=(key,labelRu,labelEn,kind,options)=>result.push({path:`retention.explicit.${name}.${key}`,ru:`${ru}: ${labelRu}`,en:`${en}: ${labelEn}`,kind,options,section:"result"});
        add("policy","Правило хранения","Retention policy","select",policies);
        if(doc.retention.explicit[name].policy === "duration") add("ttl","Срок ISO 8601 (например P7D)","ISO 8601 duration (e.g. P7D)","nullable");
        if(name === "audio") {
          add("capture","Записывать","Record","boolean",[["","Не задано","Unspecified"],["false","Нет","No"],["true","Да","Yes"]]);
          add("consent_policy","Правило согласия на запись","Recording consent policy","nullable");
        }
        if(["transcript","audit_log"].includes(name)) add("content","Содержимое","Content","select",[["","Не задано","Unspecified"],...(name==="audit_log"?[["metadata_only","Только метаданные","Metadata only"]]:[]),["redacted","Скрывать чувствительные значения","Redacted"],["full","Полный текст","Full"]]);
      }
    }
    for (const type of ["groups", "fields"]) {
      const entries = doc.disclosure?.[type];
      if (!Array.isArray(entries)) continue;
      for (const [index, item] of entries.entries()) {
        if (!item || typeof item.ref !== "string") continue;
        const label = `${type === "groups" ? "Группа" : "Поле"}: ${item.ref}`;
        result.push({path:`disclosure.${type}.${index}.mode`, ru:label, en:`${type === "groups" ? "Group" : "Field"}: ${item.ref}`, kind:"select", options:modes, section:"data"});
      }
    }
    return result;
  }
  function patch(doc, path, value) {
    const field = fields(doc).find(item => item.path === path);
    if (!field || field.kind === "fixed") throw new Error("invalid_request");
    if (field.kind === "select" && !field.options.some(option => option[0] === value)) throw new Error("invalid_request");
    if (field.kind === "lines") value = value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    if (field.kind === "integer" && /^\d+$/.test(value) && Number.isSafeInteger(Number(value))) value = Number(value);
    if (field.kind === "boolean") {
      if (!["true", "false"].includes(value) && !(value === "" && path === "retention.explicit.audio.capture")) throw new Error("invalid_request");
      value = value === "" ? null : value === "true";
    }
    if (path.startsWith("retention.explicit.") && path.endsWith(".content") && value === "") value = null;
    if (field.kind === "nullable" && value === "") value = null;
    const copy = JSON.parse(JSON.stringify(doc)), keys = path.split("."), last = keys.pop();
    // Sections added in later versions may be missing from older documents.
    keys.reduce((parent, key) => (parent[key] ??= {}), copy)[last] = value;
    if(path.startsWith("retention.explicit.") && last === "policy" && value !== "duration") copy.retention.explicit[keys[2]].ttl=null;
    return copy;
  }
  function resetParticipant(doc, role, personId) {
    if (!["caller", "represented_party"].includes(role)) throw new Error("invalid_request");
    const copy = JSON.parse(JSON.stringify(doc)), prefix = `participants.${role}.`;
    copy.participants[role].person_profile_id = personId;
    for (const type of ["groups", "fields"]) {
      if (Array.isArray(copy.disclosure?.[type])) copy.disclosure[type] = copy.disclosure[type].filter(item => !item?.ref?.startsWith(prefix));
    }
    if (Array.isArray(copy.verification?.fields)) copy.verification.fields = copy.verification.fields.filter(item => !item?.ref?.startsWith(prefix));
    if (Array.isArray(copy.written_followup?.channels)) copy.written_followup.channels = copy.written_followup.channels.filter(item => !item?.recipient_ref?.startsWith(prefix));
    const represented = copy.participants.represented_party;
    if (represented) represented.authority = {basis:null, scope:null, confirmed_by_user:false};
    if (role === "represented_party" && represented) represented.relationship_to_caller = null;
    if (copy.identity) {
      copy.identity.presentation = represented?.person_profile_id ? "caller_for_represented_party" : "caller_as_self";
      copy.identity.representation_disclosure = {mode:represented?.person_profile_id ? "on_request" : "not_applicable", text:null};
      if (copy.identity.target_relationship?.participant === role) copy.identity.target_relationship.value = "";
    }
    return copy;
  }
  function selectDisclosure(doc, catalog, role, type, id, mode) {
    if (!["caller", "represented_party"].includes(role) || !["fields", "groups"].includes(type) || (mode !== null && !modes.some(option => option[0] === mode))) throw new Error("invalid_request");
    const item = catalog[type].find(item => item.id === id && item.person_id === doc.participants?.[role]?.person_profile_id);
    if (!item || (type === "groups" && !item.field_ids.length)) throw new Error("invalid_request");
    const ref = `participants.${role}.${type === "groups" ? "data_groups." : ""}${item.reference_key}`;
    const copy = JSON.parse(JSON.stringify(doc));
    const existing = copy.disclosure[type].find(rule => rule.ref === ref);
    if (!mode) copy.disclosure[type] = copy.disclosure[type].filter(rule => rule.ref !== ref);
    else if (existing) existing.mode = mode;
    else copy.disclosure[type].push({ref, mode});
    return copy;
  }
  const factKey = /^[A-Za-z][A-Za-z0-9_-]*$/;
  const factLinks = [["disclosure","fields","ref","disclosure"],["verification","fields","ref","verification"],["written_followup","channels","recipient_ref","followup"]];
  function factUsage(doc, key) {
    const ref = `context.facts.${key}`;
    return Object.fromEntries(factLinks.map(([section,list,property,label]) => [label, Array.isArray(doc[section]?.[list]) ? doc[section][list].filter(item=>item?.[property]===ref).length : 0]));
  }
  function rewriteFactLinks(doc, oldKey, newKey) {
    const before=`context.facts.${oldKey}`, after=`context.facts.${newKey}`;
    for(const [section,list,property] of factLinks) if(Array.isArray(doc[section]?.[list]))
      doc[section][list]=doc[section][list].filter(item=>newKey !== null || item?.[property]!==before).map(item=>item?.[property]===before ? {...item,[property]:after} : item);
  }
  function changeFact(doc, oldKey, key, type, raw) {
    if(!factKey.test(key)) throw new Error("factKeyInvalid");
    if(oldKey !== key && Object.hasOwn(doc.context?.facts || {},key)) throw new Error("factKeyUsed");
    if(oldKey !== null && !Object.hasOwn(doc.context?.facts || {},oldKey)) throw new Error("invalid_request");
    let value=raw;
    if(type === "number") {
      if(!/^-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?$/.test(raw.trim())) throw new Error("factNumberInvalid");
      value=Number(raw);
      if(!Number.isFinite(value) || (Number.isInteger(value) && !Number.isSafeInteger(value))) throw new Error("factNumberInvalid");
    } else if(type === "boolean") {
      if(!["true","false"].includes(raw)) throw new Error("invalid_request");
      value=raw === "true";
    } else if(type === "null") value=null;
    else if(type !== "string") throw new Error("invalid_request");
    const copy=JSON.parse(JSON.stringify(doc));
    copy.context ??= {}; copy.context.facts ??= {};
    if(oldKey !== null && oldKey !== key) { delete copy.context.facts[oldKey]; rewriteFactLinks(copy,oldKey,key); }
    copy.context.facts[key]=value;
    return copy;
  }
  function removeFact(doc, key) {
    if(!Object.hasOwn(doc.context?.facts || {},key)) throw new Error("invalid_request");
    const copy=JSON.parse(JSON.stringify(doc));
    delete copy.context.facts[key]; rewriteFactLinks(copy,key,null); return copy;
  }
  function setFactDisclosure(doc, key, mode) {
    if(!Object.hasOwn(doc.context?.facts || {},key) || !factKey.test(key) || (mode && !modes.some(item=>item[0]===mode))) throw new Error("invalid_request");
    const copy=JSON.parse(JSON.stringify(doc)), ref=`context.facts.${key}`;
    copy.disclosure.fields=copy.disclosure.fields.filter(item=>item?.ref!==ref);
    if(mode) copy.disclosure.fields.push({ref,mode});
    return copy;
  }
  function verificationOptions(doc, catalog) {
    const options=[...Object.keys(doc.context?.facts || {}).filter(key=>factKey.test(key)).map(key=>({ref:`context.facts.${key}`,label:key,section:"facts"})),
      ...Object.keys(doc.output?.fields || {}).map(key=>({ref:`output.${key}`,label:key,section:"output"}))];
    for(const role of ["caller","represented_party"]) {
      const personId=doc.participants?.[role]?.person_profile_id;
      if(personId) for(const item of catalog?.fields || []) if(item.person_id===personId)
        options.push({ref:`participants.${role}.${item.reference_key}`,label:item.label,section:role});
    }
    return options;
  }
  function setVerification(doc, ref, enabled, catalog) {
    if(enabled && !verificationOptions(doc,catalog).some(item=>item.ref===ref)) throw new Error("invalid_request");
    const copy=JSON.parse(JSON.stringify(doc));
    copy.verification ??= {fields:[]};
    copy.verification.fields=copy.verification.fields.filter(item=>item?.ref!==ref);
    if(enabled) copy.verification.fields.push({ref,method:"read_back_and_confirm"});
    return copy;
  }
  function outputUsage(doc,key) { return (doc.verification?.fields || []).filter(item=>item?.ref===`output.${key}`).length; }
  function changeOutput(doc,oldKey,key,type) {
    if(!factKey.test(key)) throw new Error("factKeyInvalid");
    if(oldKey !== key && Object.hasOwn(doc.output?.fields || {},key)) throw new Error("outputKeyUsed");
    if(oldKey !== null && !Object.hasOwn(doc.output?.fields || {},oldKey)) throw new Error("invalid_request");
    if(typeof type !== "string" || !type.trim()) throw new Error("outputTypeRequired");
    const copy=JSON.parse(JSON.stringify(doc)); copy.output ??= {}; copy.output.fields ??= {};
    if(oldKey !== null && oldKey !== key) {
      delete copy.output.fields[oldKey];
      if(copy.verification?.fields) copy.verification.fields=copy.verification.fields.map(item=>item?.ref===`output.${oldKey}`?{...item,ref:`output.${key}`}:item);
    }
    copy.output.fields[key]=type; return copy;
  }
  function removeOutput(doc,key) {
    if(!Object.hasOwn(doc.output?.fields || {},key)) throw new Error("invalid_request");
    const copy=JSON.parse(JSON.stringify(doc)); delete copy.output.fields[key];
    if(copy.verification?.fields) copy.verification.fields=copy.verification.fields.filter(item=>item?.ref!==`output.${key}`);
    return copy;
  }
  function setRetentionMode(doc,mode) {
    if(!["inherit","explicit"].includes(mode)) throw new Error("invalid_request");
    const copy=JSON.parse(JSON.stringify(doc)); copy.retention ??= {};
    copy.retention.mode=mode;
    copy.retention.explicit=mode === "inherit" ? null : copy.retention.explicit || {
      audio:{capture:false,policy:"discard_after_call",ttl:null,consent_policy:null},
      transcript:{content:"redacted",policy:"duration",ttl:"P7D"},
      result:{policy:"until_deleted",ttl:null},audit_log:{content:"metadata_only",policy:"duration",ttl:"P30D"}
    };
    return copy;
  }
  function followupOptions(doc,catalog) {
    return verificationOptions(doc,catalog).filter(item=>item.section==="facts" ? typeof doc.context.facts[item.label] === "string" && doc.context.facts[item.label].trim() :
      ["caller","represented_party"].includes(item.section) && !item.ref.startsWith(`participants.${item.section}.data_groups.`) && (catalog?.fields || []).some(field=>field.person_id===doc.participants[item.section].person_profile_id && `participants.${item.section}.${field.reference_key}`===item.ref && field.field_type==="email"));
  }
  function setFollowup(doc,ref,enabled,catalog) {
    if(enabled && !followupOptions(doc,catalog).some(item=>item.ref===ref)) throw new Error("invalid_request");
    const copy=JSON.parse(JSON.stringify(doc));
    copy.written_followup.channels=copy.written_followup.channels.filter(item=>item?.recipient_ref!==ref);
    if(enabled) copy.written_followup.channels.push({type:"email",recipient_ref:ref,verify_recipient:"read_back_and_confirm"});
    return copy;
  }
  return {sections, advanced, minutes, fields, get, patch, resetParticipant, selectDisclosure, changeFact, removeFact, factUsage, setFactDisclosure, verificationOptions, setVerification, changeOutput, removeOutput, outputUsage, setRetentionMode, followupOptions, setFollowup};
})();
