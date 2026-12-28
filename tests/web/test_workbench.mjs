import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/workbench.js", import.meta.url), "utf8");

function workbench() {
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, {
      hidden: false, disabled: false, value: "", textContent: "", checked: false,
      dataset: {}, style: {}, children: [], elements: { setup_token: {}, password: {}, confirm_password: {} },
      replaceChildren(...children) { this.children = []; this.textContent = ""; this.append(...children); },
      append(...items) { const children = items.filter(item => typeof item !== "string"); children.forEach(child => { child.parent = this; }); this.children.push(...children); },
      addEventListener() {}, reset() {}, focus() {}, setAttribute() {},
      querySelector(selector) { return this.querySelectorAll(selector)[0] || null; },
      querySelectorAll(selector) {
        const all = this.children.flatMap(child => [child, ...child.querySelectorAll("*")]);
        if (selector === "*") return all;
        if (selector === "details[open]") return all.filter(child => child.tagName === "DETAILS" && child.open);
        const path = selector.match(/^\[data-path="(.*)"\]$/)?.[1];
        return path ? all.filter(child => child.dataset.path === path) : [];
      },
      closest(tag) { return this.tagName === tag.toUpperCase() ? this : this.parent?.closest(tag); },
      get parentElement() { return this.parent; },
    });
    return elements.get(id);
  };
  const createNode = tag => { const node=Object.assign(element(Symbol()), {tagName:tag.toUpperCase()}); if(tag === "select" || tag === "textarea") Object.defineProperty(node,"type",{get:()=>tag}); return node; };
  const context = vm.createContext({
    document: { getElementById: element, documentElement: {}, querySelectorAll: () => [], createElement: createNode, createElementNS: (_namespace, tag) => createNode(tag) },
    localStorage: { getItem: () => "en", setItem() {} },
    fetch: () => new Promise(() => {}), setInterval() {}, Intl, Date, console,
    window: { addEventListener() {}, Bridge: { own: () => false, leave() {}, start() {}, card: () => createNode("p") } },
  });
  vm.runInContext(readFileSync(new URL("../../src/aidovox/web/static/task-editor.js", import.meta.url), "utf8"), context);
  const libraryPath = new URL("../../src/aidovox/web/static/library.js", import.meta.url);
  vm.runInContext(readFileSync(libraryPath, "utf8"), context);
  vm.runInContext(readFileSync(new URL("../../src/aidovox/web/static/diagnostics.js", import.meta.url), "utf8"), context);
  vm.runInContext(readFileSync(new URL("../../src/aidovox/web/static/models.js", import.meta.url), "utf8"), context);
  vm.runInContext(source, context);
  return { element, context, execute: code => vm.runInContext(code, context) };
}

test("logout removes private DOM, draft state and pending request IDs", async () => {
  const ui = workbench();
  for (const id of ["tasks", "history", "preflight-fields", "preflight-details", "approval-text", "coaching", "callee"])
    Object.assign(ui.element(id), { value: "PRIVATE", textContent: "PRIVATE" });
  ui.execute("dirty = true; startKey = 'old'; turnRequest = {id:'old'}; api = async () => ({required:false});");
  await ui.execute("showLogin()");
  assert.equal(ui.execute("dirty"), false);
  assert.equal(ui.execute("startKey"), null);
  for (const id of ["tasks", "history", "preflight-fields", "preflight-details", "approval-text"])
    assert.equal(ui.element(id).textContent, "");
  assert.equal(ui.element("coaching").value, "");
  assert.equal(ui.element("callee").value, "");
});

test("editing invalidates both validation and human confirmation immediately", () => {
  const ui = workbench();
  ui.execute("snapshot = {id:'old'}; startKey = 'old'; $('confirm-check').checked = true;");
  ui.execute("note('saved')");
  ui.execute("$('document').oninput()");
  assert.equal(ui.execute("snapshot"), null);
  assert.equal(ui.execute("startKey"), null);
  assert.equal(ui.element("confirm-check").checked, false);
  assert.equal(ui.element("preflight").disabled, true);
  assert.equal(ui.element("message").textContent, "");
});

test("an in-flight save cannot discard edits made while waiting for the server", async () => {
  const ui = workbench();
  ui.execute("task = {id:'one',revision:1,document:{metadata:{title:'Saved'}}}; $('document').value = JSON.stringify(task.document);");
  let finish;
  ui.context.fetch = () => new Promise(resolve => { finish = resolve; });
  const saving = ui.execute("$('save').onclick()");
  ui.element("document").value = '{"metadata":{"title":"Newer edit"}}';
  ui.execute("$('document').oninput()");
  finish({status:200, ok:true, json:async () => ({id:'one',title:'Saved',revision:2,document:{metadata:{title:'Saved'}}})});
  await saving;
  assert.equal(JSON.parse(ui.element("document").value).metadata.title, "Newer edit");
  assert.equal(ui.execute("dirty"), true);
  assert.equal(ui.execute("task.revision"), 2);
});

test("discard cannot race a pending save", () => {
  const ui = workbench();
  ui.execute("dirty = true; busyButtons.add($('save')); updateButtons();");
  assert.equal(ui.element("discard").disabled, true);
});

test("late validation cannot authorize an edited draft", async () => {
  const ui = workbench();
  ui.execute("task = {id:'one'};");
  let finish;
  ui.context.fetch = () => new Promise(resolve => { finish = resolve; });
  const validating = ui.execute("$('validate').onclick()");
  ui.element("document").value = '{"metadata":{"title":"Edited"}}';
  ui.execute("$('document').oninput()");
  finish({status:200,ok:true,json:async () => ({valid:true,issues:[]})});
  await validating;
  assert.equal(ui.execute("validated"), false);
  assert.equal(ui.element("preflight").disabled, true);
});

test("following a JSON validation issue renders the current draft, not the old hidden form", () => {
  const ui = workbench();
  ui.execute("task = {id:'one',title:'Original',revision:1,document:{metadata:{title:'Original'},safety:{max_call_duration_seconds:60}}}; editTask(); advancedEditor = true; setEditorMode();");
  ui.element("document").value = '{"metadata":{"title":"New draft"},"safety":{"max_call_duration_seconds":""}}';
  ui.execute("$('document').oninput(); showIssues([{path:'safety.max_call_duration_seconds',code:'int_parsing'}]);");
  ui.element("issues").children[0].children[0].onclick();
  assert.equal(ui.element("scenario-form").querySelector('[data-path="metadata.title"]').value, "New draft");
  assert.equal(ui.element("scenario-form").querySelector('[data-path="safety.max_call_duration_seconds"]').value, "");
});

test("indexed policy issues open the nearest form control and fixed MVP settings stay out of the form", () => {
  const ui = factsEditor();
  ui.execute(`const doc=documentDraft();
    doc.conversation={language:{require_ready_voice_reference:true},off_topic:{redirect_attempts:1,after_limit:'request_human'},ivr:{preferred_departments:['returns'],max_navigation_attempts:2},voicemail:{mode:'disabled'},retry:{retry_on:['busy'],authorization:'before_each_attempt',respect_schedule_window:true},exception_templates:{external_agent_unavailable:'technical_end',protected_data_request:'polite_refusal',emergency_end:'emergency_end'}};
    doc.schedule={allowed_window:{days:['mon']},when_missed:'require_approval'};
    doc.human_control={supervision:'live',allow_text_coaching:true,allow_voice_takeover:false,ephemeral_input:{allow_one_time_code:true,ttl_seconds:120,single_use:true,persist:false}};
    $('document').value=JSON.stringify(doc); drawEditor();
    showIssues([{path:'conversation.retry.retry_on.0',code:'invalid_request'}]);`);
  ui.element("issues").children[0].children[0].onclick();
  assert.equal(ui.execute("advancedEditor"), false);
  assert.equal(ui.find("section-schedule").open, true);
  assert.equal(ui.find("more-schedule").open, true);
  assert.equal(ui.element("scenario-form").querySelector('[data-path="conversation.retry.retry_on"]').value, "busy");
  for (const path of ["human_control.allow_voice_takeover", "conversation.voicemail.mode", "human_control.ephemeral_input.persist"])
    assert.equal(ui.element("scenario-form").querySelector(`[data-path="${path}"]`), null, path);
});

test("a late task-list response cannot hide a draft edited while navigating", async () => {
  const ui = workbench();
  ui.execute("show('editor')");
  let finish;
  ui.context.fetch = () => new Promise(resolve => { finish = resolve; });
  const navigation = ui.execute("loadTasks()");
  ui.element("document").value = '{"metadata":{"title":"Unsaved"}}';
  ui.execute("$('document').oninput()");
  finish({status:200,ok:true,json:async () => []});
  await navigation;
  assert.equal(ui.element("editor").hidden, false);
  assert.equal(ui.element("task-list").hidden, true);
  assert.equal(ui.execute("dirty"), true);
});

test("server validation paths address form fields rather than HTTP body wrappers", async () => {
  const ui = workbench();
  ui.context.fetch = async () => ({status:422,ok:false,json:async () => ({detail:{code:"invalid_request",issues:[{path:"body.document.safety.max_call_duration_seconds",code:"int_parsing"}]}})});
  await assert.rejects(ui.execute("api('/api/tasks/one', {}, 'PUT')"), error => error.issues[0].path === "safety.max_call_duration_seconds");
});

test("freshness issues identify the person and field in both UI languages", () => {
  const ui=workbench();
  ui.execute(`task={document:{participants:{caller:{person_profile_id:'owner'}}}};
    catalog={people:[{id:'owner',display_name:'Synthetic Owner'}],fields:[{id:'field',person_id:'owner',reference_key:'reference',label:'Reference label'}],groups:[]};
    showIssues([{path:'disclosure.participants.caller.reference',code:'field_expired'}]);`);
  assert.match(ui.element("issues").children[0].children[0].textContent,/Reference label · Synthetic Owner: This value has expired/);
  ui.execute("language='ru'; showIssues([{path:'disclosure.participants.caller.reference',code:'field_review_due'}]);");
  assert.match(ui.element("issues").children[0].children[0].textContent,/Reference label · Synthetic Owner: Подтвердите актуальность/);
});

test("late state response cannot restore a finished or different call", () => {
  const ui = workbench();
  ui.execute("call = {id:'one',state:'completed',events:[{sequence:10}]};");
  ui.execute("refreshCall({id:'one',state:'active.agent',events:[{sequence:7}]})");
  assert.equal(ui.execute("call.state"), "completed");
  ui.execute("refreshCall({id:'another',state:'active.agent',events:[{sequence:20}]})");
  assert.equal(ui.execute("call.id"), "one");
});

test("state polling cannot re-enable an in-flight submit", () => {
  const ui = workbench();
  ui.execute("snapshot = {}; $('confirm-check').checked = true; busyButtons.add($('start')); updateButtons();");
  assert.equal(ui.element("start").disabled, true);
});

test("persistent emergency stop preserves a dirty task draft", async () => {
  const ui = workbench();
  ui.element("document").value = '{"metadata":{"title":"Unsaved"}}';
  let request, fail = true;
  ui.context.capture = (path, body) => { request = {path, body}; };
  ui.context.shouldFail = () => fail;
  ui.execute(`dirty=true; activeId='active-run'; call=null; api=async(path,body)=>{capture(path,body);if(shouldFail())throw Error('offline');return {id:'active-run',state:'cancelled',events:[],result:{}}};`);
  await ui.element("active-stop").onclick();
  assert.equal(ui.execute("activeId"), "active-run");
  fail = false;
  await ui.element("active-stop").onclick();
  assert.equal(request.path, "/api/simulations/active-run/control");
  assert.equal(request.body.operation, "stop");
  assert.equal(ui.element("document").value, '{"metadata":{"title":"Unsaved"}}');
  assert.equal(ui.execute("dirty"), true);
  assert.equal(ui.execute("activeId"), null);
});

test("opening completed history does not lose the separately tracked active run", async () => {
  const ui = workbench();
  ui.execute(`activeId='active-run'; api=async()=>({id:'old-run',state:'completed',events:[],pending:null,verification:[],fields:[],actions:[],deadline:0,
    result:{reason:'simulation_finished',disclosures:[],actions:[],blocked_decisions:0}});`);
  await ui.execute("openCall('old-run')");
  assert.equal(ui.execute("activeId"), "active-run");
  assert.equal(ui.element("active-strip").hidden, false);
});

test("off-topic approval and projected results are readable without exposing values", () => {
  const ui = workbench();
  ui.execute(`call={id:'run',state:'active.awaiting_approval',events:[],deadline:9999999999,fields:[],actions:[],verification:[],pending:{decision:{kind:'off_topic',ref:null,action:null,amount:null}},result:null};drawCall();`);
  assert.match(ui.element("approval-text").textContent, /return to the objective/i);
  assert.doesNotMatch(ui.element("approval-text").textContent, /undefined|null/);
  ui.execute(`call={id:'run',state:'completed',events:[],deadline:0,fields:[],actions:[],verification:[],pending:null,result:{reason:'simulation_finished',disclosures:[],actions:[],blocked_decisions:0,
    output:{summary_language:'en',fields:{case_number:{expected_type:'string',verification_ref:'output.case_number',status:'unavailable',value_storage:'redacted_or_reference'}}},
    written_followup:{mode:'required',recipients:['context.facts.email'],request:['Send reference'],capture_promised_timeframe:true,agreement:'not_evaluated',promised_timeframe:null,delivery:'not_checked'}}};drawCall();`);
  const text = ui.element("result-summary").querySelectorAll("*").map(node => node.textContent).join(" ");
  assert.match(text, /case_number.*string.*No evidence/);
  assert.match(text, /Written follow-up.*Required.*Not evaluated.*Not checked/);
  assert.doesNotMatch(text, /SYNTHETIC_SECRET/);
});

test("response from an earlier session is discarded", async () => {
  const ui = workbench();
  let respond;
  ui.context.fetch = () => new Promise(resolve => { respond = resolve; });
  const request = ui.execute("api('/api/tasks')");
  ui.execute("sessionEpoch += 1");
  respond({ status: 200, ok: true, json: async () => [{ title: "PRIVATE" }] });
  await assert.rejects(request, error => error.message === "stale_session");
});

test("evidence draft stays bound to the record the human selected", () => {
  const ui = workbench();
  ui.element("evidence-field").value = "output.case_number";
  ui.execute("call = {verification:[{ref:'output.case_number',anchor_event_id:'source-one'}]}; pinEvidenceDraft();");
  ui.execute("call.verification[0].anchor_event_id = 'corrected-source'; pinEvidenceDraft();");
  assert.equal(ui.execute("evidenceDraft.anchor"), "source-one");
  ui.execute("$('evidence-field').onchange()");
  assert.equal(ui.execute("evidenceDraft.anchor"), "corrected-source");
  ui.execute("$('evidence-reset').onclick()");
  assert.equal(ui.execute("evidenceDraft"), null);
});

test("unchanged poll does not rebuild a native evidence dropdown", () => {
  const ui = workbench();
  ui.execute("call = {verification:[{ref:'output.case_number',status:'unavailable'}],events:[]}; drawVerification();");
  const option = ui.element("evidence-field").children[0];
  ui.execute("drawVerification()");
  assert.equal(ui.element("evidence-field").children[0], option);
});

function participantEditor() {
  const ui = workbench();
  ui.execute(`
    task = {id:'one',title:'Synthetic',revision:1,document:{
      metadata:{title:'Synthetic'}, participants:{caller:{person_profile_id:'owner'},represented_party:{person_profile_id:'old',relationship_to_caller:'Friend',authority:{basis:'direct_request',scope:'Enquiry',confirmed_by_user:true}}},
      identity:{presentation:'caller_for_represented_party',representation_disclosure:{mode:'on_request',text:null},target_relationship:{participant:'represented_party',value:'Customer'}},
      disclosure:{groups:[],fields:[{ref:'participants.represented_party.email',mode:'allowed'}]},
      verification:{fields:[]},written_followup:{channels:[]}
    }};
    editTask();
  `);
  return ui;
}

function factsEditor() {
  const ui=participantEditor();
  ui.execute(`task.document.context={facts:{reference:'SYNTHETIC',zero:0,empty:null},assumptions:[],unknowns:[]};
    task.document.output={fields:{case_number:'string'}};
    task.document.disclosure.fields=[{ref:'context.facts.reference',mode:'requires_approval'}];
    task.document.verification.fields=[{ref:'context.facts.reference',method:'read_back_and_confirm'}];
    task.document.written_followup.channels=[{type:'email',recipient_ref:'context.facts.reference',verify_recipient:'read_back_and_confirm'}]; editTask();`);
  ui.find=id=>ui.element("scenario-form").querySelectorAll("*").find(e=>e.id===id);
  return ui;
}

test("fact form keeps invalid typed input through redraw and blocks saving an unapplied fact", async () => {
  const ui=factsEditor();
  assert.ok(ui.find("fact-add"));
  ui.find("fact-add").onclick();
  ui.find("fact-key").value="amount"; ui.find("fact-key").oninput();
  ui.find("fact-type").value="number"; ui.find("fact-type").onchange();
  ui.find("fact-value").value="not a number"; ui.find("fact-value").oninput();
  await ui.find("fact-apply").onclick();
  ui.execute("language='ru'; translate()");
  assert.equal(ui.find("fact-value").value,"not a number");
  assert.equal(ui.element("save").disabled,true);
  let writes=0; ui.context.capture=()=>writes++;
  ui.execute("api=async()=>{capture(); throw Error('must not submit');}");
  await ui.execute("$('save').onclick()");
  assert.equal(writes,0);
  ui.find("fact-value").value="12.5"; ui.find("fact-value").oninput();
  await ui.find("fact-apply").onclick();
  assert.equal(JSON.parse(ui.element("document").value).context.facts.amount,12.5);
  assert.equal(ui.find("fact-value"),undefined);
  assert.equal(ui.element("save").disabled,false);
});

test("fact delete previews dependent rules and only confirmation changes the draft", () => {
  const ui=factsEditor();
  assert.ok(ui.find("fact-delete-0"));
  const original=ui.element("document").value;
  ui.find("fact-delete-0").onclick();
  assert.equal(ui.element("document").value,original);
  assert.match(ui.find("fact-delete-impact").textContent,/1.*1.*1/);
  ui.find("fact-delete-cancel").onclick();
  assert.equal(ui.element("document").value,original);
  ui.find("fact-delete-0").onclick(); ui.find("fact-delete-confirm").onclick();
  const doc=JSON.parse(ui.element("document").value);
  assert.equal(Object.hasOwn(doc.context.facts,"reference"),false);
  assert.equal(doc.verification.fields.length,0);
  assert.equal(doc.written_followup.channels.length,0);
  assert.equal(ui.execute("dirty"),true);
});

test("each existing fact has one disclosure control showing the actual draft permission", async () => {
  const ui=factsEditor();
  const generic=ui.element("scenario-form").querySelector('[data-path="disclosure.fields.0.mode"]');
  assert.equal(!!generic,false);
  ui.find("fact-mode-0").value="allowed"; await ui.find("fact-mode-0").onchange();
  assert.equal(ui.find("fact-mode-0").value,"allowed");
  assert.equal(JSON.parse(ui.element("document").value).disclosure.fields[0].mode,"allowed");
});

test("a fact buffer opened during task save survives its late response and discard clears it", async () => {
  const ui=factsEditor();
  assert.ok(ui.find("fact-add"));
  ui.execute("invalidateDraft()");
  let finish; ui.context.pending=new Promise(resolve=>{finish=resolve;});
  ui.execute("api=async()=>pending");
  const saved=ui.execute("$('save').onclick()");
  ui.find("fact-add").onclick();
  ui.find("fact-key").value="new_fact"; ui.find("fact-key").oninput();
  const response=ui.execute("({...task,revision:2})"); finish(response); await saved;
  assert.equal(ui.find("fact-key").value,"new_fact");
  assert.equal(ui.execute("dirty"),true);
  ui.execute("$('discard').onclick()");
  assert.equal(ui.find("fact-key"),undefined);
});

test("task drafts survive expired sessions and retry CSRF only for the original account", async () => {
  const ui=factsEditor();
  ui.find("fact-edit-0").onclick();ui.find("fact-value").value="PRIVATE_DRAFT";ui.find("fact-value").oninput();await ui.find("fact-apply").onclick();
  ui.execute("currentAccount='original';csrf='old';api=async()=>{throw Object.assign(Error('expired'),{status:401});}");
  await ui.execute("$('save').onclick()");
  assert.equal(ui.execute("task?.id"),"one");
  assert.equal(JSON.parse(ui.element("document").value).context.facts.reference,"PRIVATE_DRAFT");
  ui.execute(`let writes=0;api=async(path,body)=>{
    if(path==='/auth/me') return {account:{id:'different'},csrf_token:'new'};
    if(body){writes++;throw Object.assign(Error('csrf'),{status:403});}
  };`);
  await ui.execute("$('save').onclick()");
  assert.equal(ui.execute("writes"),1); assert.equal(ui.execute("csrf"),"old");
  ui.execute(`api=async(path,body)=>{
    if(path==='/auth/me')return {account:{id:'original'},csrf_token:'fresh'};
    if(csrf==='old')throw Object.assign(Error('csrf'),{status:403});
    return {...task,revision:2,document:body.document};
  };`);
  await ui.execute("$('save').onclick()");
  assert.equal(ui.execute("task.revision"),2);
  assert.equal(ui.execute("dirty"),false);
  assert.equal(ui.execute("task.document.context.facts.reference"),"PRIVATE_DRAFT");
});

test("saving a raw JSON participant replacement first resets grants without submitting", async () => {
  const ui = participantEditor();
  let submitted = false;
  ui.context.fetch = async () => { submitted = true; throw Error("Unexpected request"); };
  ui.execute(`const changed = documentDraft(); changed.participants.represented_party.person_profile_id = 'new'; $('document').value = JSON.stringify(changed); $('document').oninput();`);
  await ui.execute("$('save').onclick()");
  assert.equal(submitted, false);
  const draft = JSON.parse(ui.element("document").value);
  assert.equal(draft.disclosure.fields.length, 0);
  assert.equal(draft.participants.represented_party.authority.confirmed_by_user, false);
  assert.equal(ui.execute("dirty"), true);
  assert.equal(ui.element("message").dataset.i18n, "participantReset");
});

test("returning from JSON resets once; explicitly reselected grants survive subsequent form renders", () => {
  const ui = participantEditor();
  ui.execute(`const changed = documentDraft(); changed.participants.represented_party.person_profile_id = 'new'; $('document').value = JSON.stringify(changed); $('document').oninput(); openFormEditor();`);
  assert.equal(JSON.parse(ui.element("document").value).disclosure.fields.length, 0);
  ui.execute(`const reselected = documentDraft(); reselected.disclosure.fields.push({ref:'participants.represented_party.email',mode:'requires_approval'}); $('document').value = JSON.stringify(reselected); openFormEditor();`);
  assert.equal(JSON.parse(ui.element("document").value).disclosure.fields[0].mode, "requires_approval");
});

test("a value in two sections shows the strictest choice, and a rule the list cannot show keeps its own control", () => {
  const ui = participantEditor();
  ui.execute(`catalog = {people:[{id:'owner',kind:'owner',display_name:'Owner'},{id:'old',kind:'represented',display_name:'Synthetic friend'}],
    fields:[{id:'phone',person_id:'old',reference_key:'phone',label:'Phone',field_type:'phone'}],
    groups:[{id:'contact',person_id:'old',reference_key:'contact',name:'Contacts',field_ids:['phone']},{id:'private',person_id:'old',reference_key:'private',name:'Private',field_ids:['phone']},{id:'empty',person_id:'old',reference_key:'empty',name:'Empty',field_ids:[]}],
    field_types:[]}; drawEditor();`);
  const nodes = () => ui.element("scenario-form").querySelectorAll("*");
  const find = id => nodes().find(e => e.id === `data-mode-represented_party-${id}`);
  const choose = (id, mode) => { find(id).value = mode; find(id).onchange(); };
  choose("contact", "allowed"); choose("private", "forbidden");
  assert.equal(find("phone").children[0].textContent, `Section “Private”: ${ui.execute("t('forbidden')")}`);
  choose("private", "");
  assert.equal(find("phone").children[0].textContent, "Same as the section");
  ui.execute(`const next = documentDraft(); next.disclosure.groups.push({ref:'participants.represented_party.data_groups.empty',mode:'allowed'}); applyDraft(next); drawEditor();`);
  const index = JSON.parse(ui.element("document").value).disclosure.groups.length - 1;
  assert.equal(nodes().filter(e => e.dataset?.path === `disclosure.groups.${index}.mode`).length, 1);
});

test("a scenario allows a whole section, single values in it, or values outside sections", () => {
  const ui = participantEditor();
  ui.execute(`catalog = {people:[{id:'owner',kind:'owner',display_name:'Owner'},{id:'old',kind:'represented',display_name:'Synthetic friend'}],
    fields:[{id:'email',person_id:'old',reference_key:'mail',label:'Email',field_type:'email'},{id:'phone',person_id:'old',reference_key:'phone',label:'Phone',field_type:'phone'},{id:'note',person_id:'old',reference_key:'note',label:'Note',field_type:'custom_text'}],
    groups:[{id:'contact',person_id:'old',reference_key:'contact',name:'Contacts',field_ids:['email','phone']}],
    field_types:[{key:'custom_text',category:'other',validator:'text'}]}; drawEditor();`);
  const find = id => ui.element("scenario-form").querySelectorAll("*").find(e => e.id === `data-mode-represented_party-${id}`);
  const rules = type => JSON.parse(ui.element("document").value).disclosure[type].filter(r => r.ref.startsWith("participants.represented_party.")).map(r => [r.ref.split(".").slice(2).join("."), r.mode]);
  const before = rules("fields").length;
  const choose = (id, mode) => { find(id).value = mode; find(id).onchange(); };
  choose("contact", "allowed");
  assert.deepEqual(rules("groups"), [["data_groups.contact", "allowed"]]);
  assert.equal(find("phone").children[0].textContent, "Same as the section");
  choose("phone", "forbidden");
  choose("Other", "requires_approval");
  assert.deepEqual(rules("fields").slice(before), [["phone", "forbidden"], ["note", "requires_approval"]]);
  choose("contact", ""); choose("phone", ""); choose("note", "");
  assert.deepEqual(rules("groups"), []);
  assert.equal(rules("fields").length, before);
});

const PEOPLE = {
  people: [{ id: "owner", kind: "owner", display_name: "Owner", version: 3 }, { id: "friend", kind: "represented", display_name: "Friend", version: 1 }],
  fields: [
    { id: "ref", person_id: "owner", field_type: "custom_text", label: "Reference", value: "OLD", version: 2, confirmed_at: "2026-01-01T00:00:00Z", expires_at: null },
    { id: "phone", person_id: "owner", field_type: "phone", label: "Phone", value: "+1" + "0000000001", version: 1, confirmed_at: null, expires_at: null },
    { id: "other", person_id: "friend", field_type: "custom_text", label: "Friend value", value: "FRIEND", version: 1, confirmed_at: null, expires_at: null },
  ],
  groups: [{ id: "g", person_id: "owner", name: "Contacts", field_ids: ["ref", "phone"], missing_fields: {}, version: 4 }],
  field_types: [
    { key: "custom_text", label_ru: "Текст", label_en: "Text", category: "other", validator: "text", builtin: true },
    { key: "phone", label_ru: "Телефон", label_en: "Phone", category: "contacts", validator: "phone", builtin: true },
    { key: "badge", label_ru: "Пропуск", label_en: "Badge", category: "ids", validator: "text", builtin: false },
  ],
};
async function library(answer = () => ({})) {
  const ui = workbench();
  ui.calls = [];
  ui.saved = PEOPLE;
  ui.answer = answer;
  ui.context.serve = async (path, body, method) => {
    if (path.startsWith("/api/identity-catalog")) return JSON.parse(JSON.stringify(ui.saved));
    ui.calls.push({ path, body: body && JSON.parse(JSON.stringify(body)), method });
    return ui.answer(path, body, method);
  };
  ui.execute("api = serve; askConfirm = async () => true;");
  ui.find = id => ui.element("library-panel").querySelectorAll("*").find(e => e.id === id);
  ui.type = (id, value) => { ui.find(id).value = value; ui.find(id).oninput(); };
  await ui.execute("Library.open('people')");
  return ui;
}
const fail = (message, status, fields) => { throw Object.assign(Error(message), { status, fields }); };

test("one save sends every change of a person together and nothing that was not changed", async () => {
  const ui = await library(path => path.endsWith("/usage") ? { tasks: [] } : { saved: true });
  assert.equal(ui.find("library-save").parent.hidden, true);
  assert.equal(ui.find("library-value-other"), undefined);
  ui.type("library-value-ref", " NEW ");
  assert.equal(ui.find("library-save").parent.hidden, false);
  ui.find("library-add-g-phone").onclick();
  ui.type("library-value-new-1", "+1 (000) 000-00-02");
  await ui.find("library-remove-phone").onclick();
  ui.execute("snapshot = {id: 'old'}; validated = true;");
  await ui.find("library-save").onclick();
  const saves = ui.calls.filter(c => c.method === "PUT");
  assert.deepEqual(saves.map(c => c.path), ["/api/library/people/owner/card"]);
  assert.deepEqual(saves[0].body, {
    expected_version: 3, display_name: "Owner",
    fields: [
      { key: "ref", label: "Reference", value: "NEW", expires_at: null, id: "ref", version: 2 },
      { key: "new-1", label: "Phone", value: "+1" + "0000000002", expires_at: null, field_type: "phone" },
    ],
    groups: [{ name: "Contacts", fields: ["ref", "new-1"], missing: [], id: "g", version: 4 }],
    removed_fields: [{ id: "phone", version: 1 }], removed_groups: [],
  });
  assert.equal(ui.execute("snapshot"), null);
  assert.equal(ui.execute("validated"), false);
  assert.equal(ui.execute("Library.hasChanges()"), false);
});

test("sections are the user's own: values without one get it by kind, move and survive its deletion", async () => {
  const ui = await library();
  ui.execute("Library.reset()");
  ui.saved = { ...PEOPLE, groups: [{ ...PEOPLE.groups[0], field_ids: ["phone"] }] };
  await ui.execute("Library.open('people')");
  const nodes = () => ui.element("library-panel").querySelectorAll("*");
  const sections = () => nodes().filter(e => /^library-section-/.test(String(e.id))).map(e => e.value);
  assert.deepEqual(sections(), ["Contacts", "Other"]);
  assert.equal(ui.execute("Library.hasChanges()"), false);
  const press = (id, key) => ui.find(`library-drag-${id}`).onkeydown({ key, preventDefault() {} });
  press("ref", "ArrowUp");
  press("ref", "ArrowUp");
  const other = nodes().find(e => /^library-remove-section-new-/.test(String(e.id)));
  await other.onclick();
  ui.type("library-section-g", "For booking");
  await ui.find("library-save").onclick();
  const { groups, fields, removed_groups } = ui.calls.at(-1).body;
  assert.deepEqual(groups.map(g => [g.id, g.name, [...g.fields]]), [["g", "For booking", ["ref", "phone"]]]);
  assert.deepEqual([fields, removed_groups], [[], []]);
});

test("saving a section keeps the deleted values it still remembers", async () => {
  const ui = await library();
  ui.execute("Library.reset()");
  ui.saved = { ...PEOPLE, groups: [{ ...PEOPLE.groups[0], field_ids: ["ref", "phone", "gone", "lost"], missing_fields: { gone: "Old email", lost: "Old email" } }] };
  await ui.execute("Library.open('people')");
  const chips = () => ui.element("library-panel").querySelectorAll("*").filter(e => /^Old email/.test(e.textContent) && e.onclick);
  assert.equal(chips().length, 2);
  chips()[0].onclick();
  assert.equal(chips().length, 1);
  ui.type("library-section-g", "For booking");
  await ui.find("library-save").onclick();
  assert.deepEqual(ui.calls.at(-1).body.groups[0].missing, ["lost"]);
});

test("a save whose new versions did not load locks the card until a retry but lets the page go", async () => {
  const ui = await library();
  const { serve } = ui.context;
  let offline = true;
  ui.context.serve = (path, ...rest) => (offline && path.startsWith("/api/identity-catalog") ? fail("offline", 503) : serve(path, ...rest));
  ui.execute("api = serve");
  ui.type("library-value-ref", "NEW");
  await ui.find("library-save").onclick();
  assert.equal(ui.find("library-value-ref").disabled, true);
  assert.equal(ui.find("library-refresh").disabled, false);
  assert.equal(ui.execute("Library.hasChanges()"), false);
  assert.equal(ui.execute("Library.isBusy()"), false);
  ui.execute("Library.translate()");
  offline = false;
  await ui.find("library-refresh").onclick();
  assert.equal(ui.find("library-value-ref").disabled, false);
});

test("an answer about one card does not act on another", async () => {
  const ui = await library();
  let finish;
  ui.answer = () => new Promise(resolve => { finish = resolve; });
  const removing = ui.find("library-remove-phone").onclick();
  await ui.find("library-person-friend").onclick();
  finish({ tasks: [] }); await removing;
  assert.equal(ui.execute("Library.hasChanges()"), false);
  assert.equal(ui.find("library-value-other").value, "FRIEND");
});

test("values keep the order they were given, and moving one back is not a change", async () => {
  const ui = await library();
  const order = () => ui.element("library-panel").querySelectorAll("*").map(e => String(e.id)).filter(id => id.startsWith("library-value-"));
  const press = (id, key) => ui.find(`library-drag-${id}`).onkeydown({ key, preventDefault() {} });
  const before = order();
  assert.equal(before.length, 2);
  press("ref", before[0].endsWith("ref") ? "ArrowDown" : "ArrowUp");
  assert.deepEqual(order(), [...before].reverse());
  assert.equal(ui.execute("Library.hasChanges()"), true);
  press("ref", before[0].endsWith("ref") ? "ArrowUp" : "ArrowDown");
  assert.deepEqual(order(), before);
  assert.equal(ui.execute("Library.hasChanges()"), false);
});

test("sections move with their values, and only the new order is sent", async () => {
  const ui = await library();
  ui.execute("Library.reset()");
  ui.saved = { ...PEOPLE, groups: [{ ...PEOPLE.groups[0], field_ids: ["phone"] }, { ...PEOPLE.groups[0], id: "h", name: "Documents", field_ids: ["ref"] }] };
  await ui.execute("Library.open('people')");
  const ids = prefix => ui.element("library-panel").querySelectorAll("*").map(e => String(e.id)).filter(id => id.startsWith(prefix));
  const press = (id, key) => ui.find(`library-drag-section-${id}`).onkeydown({ key, preventDefault() {} });
  press("g", "ArrowUp");
  assert.equal(ui.execute("Library.hasChanges()"), false);
  press("g", "ArrowDown");
  assert.deepEqual(ids("library-section-"), ["library-section-h", "library-section-g"]);
  assert.deepEqual(ids("library-value-"), ["library-value-ref", "library-value-phone"]);
  press("g", "ArrowUp");
  assert.equal(ui.execute("Library.hasChanges()"), false);
  press("h", "ArrowUp");
  await ui.find("library-save").onclick();
  const { groups, fields, group_order } = ui.calls.at(-1).body;
  assert.deepEqual([groups, fields, [...group_order]], [[], [], ["h", "g"]]);
});

test("a value in two sections stays where it was shown when they change places", async () => {
  const ui = await library();
  const groups = [{ ...PEOPLE.groups[0], field_ids: ["ref", "phone"], created_at: "2030-01-01" }, { ...PEOPLE.groups[0], id: "h", name: "Documents", field_ids: ["phone"], created_at: "2030-01-02" }];
  const chips = async order => {
    ui.execute("Library.reset()");
    ui.saved = { ...PEOPLE, groups: order };
    await ui.execute("Library.open('people')");
    return ui.element("library-panel").querySelectorAll("*").map(e => String(e.id)).filter(id => id.startsWith("library-also-"));
  };
  assert.deepEqual(await chips(groups), ["library-also-h-phone"]);
  assert.deepEqual(await chips([...groups].reverse()), ["library-also-h-phone"]);
  // The order inside the section stays too, even for sections made in the same second.
  for (const created_at of ["2030-01-01", "2030-01-02"]) {
    const both = [groups[0], { ...groups[1], created_at }];
    for (const order of [both, [...both].reverse()]) {
      assert.deepEqual(await chips(order), ["library-also-h-phone"]);
      const rows = ui.element("library-panel").querySelectorAll("*").map(e => String(e.id)).filter(id => id.startsWith("library-drag-"));
      assert.ok(rows.indexOf("library-drag-ref") >= 0 && rows.indexOf("library-drag-ref") < rows.indexOf("library-drag-phone"));
    }
  }
});

test("adding or deleting a section does not send an order the user did not touch", async () => {
  const ui = await library();
  ui.execute("Library.reset()");
  ui.saved = { ...PEOPLE, groups: [{ ...PEOPLE.groups[0] }, { ...PEOPLE.groups[0], id: "h", name: "Documents", field_ids: [] }] };
  await ui.execute("Library.open('people')");
  await ui.find("library-remove-section-h").onclick();
  ui.find("library-add-section").onclick();
  const key = ui.element("library-panel").querySelectorAll("*").map(e => String(e.id)).find(id => id.startsWith("library-section-new-")).slice("library-section-".length);
  ui.type(`library-section-${key}`, "Spare");
  await ui.find("library-save").onclick();
  assert.equal(ui.calls.at(-1).body.group_order, undefined);
  assert.equal(ui.calls.at(-1).body.groups.at(-1).key, key);
});

test("deleting a section moves its values to another one", async () => {
  const ui = await library();
  ui.find("library-add-section").onclick();
  const key = ui.element("library-panel").querySelectorAll("*").map(e => String(e.id)).find(id => id.startsWith("library-section-new-")).slice("library-section-".length);
  ui.type(`library-section-${key}`, "Spare");
  await ui.find("library-remove-section-g").onclick();
  assert.equal(ui.find("library-value-ref").value, "OLD");
  await ui.find("library-save").onclick();
  const body = ui.calls.at(-1).body;
  assert.deepEqual(body.groups.map(g => [g.name, [...g.fields].sort()]), [["Spare", ["phone", "ref"]]]);
  assert.deepEqual(body.removed_groups, [{ id: "g", version: 4 }]);
  assert.deepEqual(body.removed_fields, []);
});

test("typing the saved value back is not a change", async () => {
  const ui = await library();
  ui.type("library-value-ref", "DRAFT");
  assert.equal(ui.execute("Library.hasChanges()"), true);
  ui.type("library-value-ref", "OLD");
  assert.equal(ui.execute("Library.hasChanges()"), false);
  assert.equal(ui.find("library-save").parent.hidden, true);
});

test("a pending save blocks navigation, another save and logout", async () => {
  const ui = await library();
  ui.type("library-value-ref", "NEW");
  let finish;
  ui.answer = () => new Promise(resolve => { finish = resolve; });
  const saving = ui.find("library-save").onclick();
  await ui.find("library-save").onclick();
  await ui.execute("Library.open('people')");
  await ui.find("library-person-friend").onclick();
  assert.equal(ui.find("library-value-ref").value, "NEW");
  assert.equal(ui.find("library-value-ref").disabled, true);
  assert.equal(ui.element("logout").disabled, true);
  finish({}); await saving;
  assert.equal(ui.calls.length, 1);
  assert.equal(ui.element("logout").disabled, false);
});

test("signing out removes the values and a late reply cannot restore them", async () => {
  const ui = await library();
  let finish;
  ui.context.late = new Promise(resolve => { finish = resolve; });
  ui.execute("Library.reset(); api = () => late;");
  const opening = ui.execute("Library.open('people')");
  await ui.execute("Library.reset(); api = async () => ({required: false}); showLogin()");
  finish(PEOPLE); await opening;
  assert.equal(ui.element("library-panel").children.length, 0);
});

test("late navigation, a catalog refresh and a language switch keep the draft", async () => {
  const ui = await library();
  let finish, refreshed;
  ui.context.navigation = new Promise(resolve => { finish = resolve; });
  ui.context.late = new Promise(resolve => { refreshed = resolve; });
  ui.execute("api = () => navigation;");
  const leaving = ui.execute("loadTasks()");
  ui.execute("api = () => late;");
  const refreshing = ui.find("library-cancel").onclick();
  ui.type("library-value-ref", "DRAFT");
  finish([]); await leaving;
  refreshed(PEOPLE); await refreshing;
  await new Promise(resolve => setImmediate(resolve));
  ui.execute("Library.translate()");
  assert.equal(ui.element("library-panel").hidden, false);
  assert.equal(ui.find("library-value-ref").value, "DRAFT");
  assert.equal(ui.execute("Library.hasChanges()"), true);
});

test("a conflict or a rejected value keeps the draft and names the problem", async () => {
  const ui = await library(() => fail("library_conflict", 409));
  ui.type("library-value-ref", "NEW");
  await ui.find("library-save").onclick();
  assert.match(ui.find("library-status").textContent, /another tab/);
  assert.equal(ui.find("library-value-ref").value, "NEW");
  ui.answer = () => fail("invalid_values", 422, { ref: "email" });
  await ui.find("library-save").onclick();
  const row = ui.find("library-value-ref").parent;
  assert.ok(row.querySelectorAll("*").some(e => e.textContent === "Check the email address"));
  assert.equal(ui.execute("Library.hasChanges()"), true);
});

test("a wrong phone is explained before anything is sent", async () => {
  const ui = await library();
  ui.type("library-value-phone", "12");
  await ui.find("library-save").onclick();
  assert.equal(ui.calls.length, 0);
  assert.equal(ui.find("library-value-phone").value, "12");
  assert.equal(ui.find("library-save").disabled, false);
});

test("library recovers rotated session CSRF without submitting a draft to a different account", async () => {
  const ui = await library();
  ui.execute("currentAccount = 'account-one'; csrf = 'expired';");
  ui.type("library-value-ref", "NEW");
  let account = "account-one";
  ui.answer = path => path === "/auth/me" ? { account: { id: account }, csrf_token: "fresh" } : ui.execute("csrf") === "expired" ? fail("csrf", 403) : {};
  await ui.find("library-save").onclick();
  assert.equal(ui.execute("csrf"), "fresh");
  assert.equal(ui.execute("Library.hasChanges()"), false);
  ui.type("library-value-ref", "Still private");
  ui.execute("csrf = 'expired'"); account = "another-account"; ui.calls.length = 0;
  await ui.find("library-save").onclick();
  assert.equal(ui.calls.filter(c => c.method === "PUT").length, 1);
  assert.equal(ui.execute("csrf"), "expired");
  assert.equal(ui.find("library-value-ref").value, "Still private");
  assert.equal(ui.execute("Library.hasChanges()"), true);
});

test("deleting a value that scenarios use needs consent and happens only on save", async () => {
  const ui = await library(() => ({ tasks: [{ id: "t", title: "Repair" }] }));
  const asked = [];
  ui.context.ask = message => { asked.push(message); return false; };
  ui.execute("askConfirm = async message => ask(message)");
  await ui.find("library-remove-ref").onclick();
  assert.match(asked[0], /Repair/);
  assert.ok(ui.find("library-value-ref"));
  ui.execute("askConfirm = async () => true");
  await ui.find("library-remove-ref").onclick();
  assert.equal(ui.find("library-value-ref"), undefined);
  assert.ok(ui.calls.every(c => c.path.endsWith("/usage")));
  ui.find("library-cancel").onclick();
  assert.equal(ui.find("library-value-ref").value, "OLD");
});

test("switching to another person asks before dropping changes", async () => {
  const ui = await library();
  ui.type("library-value-ref", "DRAFT");
  ui.execute("askConfirm = async () => false");
  await ui.find("library-person-friend").onclick();
  assert.equal(ui.find("library-value-ref").value, "DRAFT");
  ui.execute("askConfirm = async () => true");
  await ui.find("library-person-friend").onclick();
  assert.equal(ui.find("library-value-ref"), undefined);
  assert.equal(ui.find("library-value-other").value, "FRIEND");
});

test("a new person whose values were rejected is not created twice", async () => {
  const ui = await library((path, body, method) => method === "PUT" ? fail("offline", 503) : { id: "guest", kind: "represented", display_name: "Guest", version: 1 });
  await ui.find("library-add-person").onclick();
  ui.type("library-name", "Guest");
  const id = prefix => ui.element("library-panel").querySelectorAll("*").map(e => String(e.id)).find(x => x.startsWith(prefix));
  ui.find(id("library-add-new-")).onclick();
  const value = id("library-value-new-");
  ui.type(value, "VALUE");
  await ui.find("library-save").onclick();
  assert.equal(ui.find(value).value, "VALUE");
  await ui.find("library-save").onclick();
  assert.deepEqual(ui.calls.map(c => c.path), ["/api/library/people", "/api/library/people/guest/card", "/api/library/people/guest/card"]);
});

test("deleting a person uses the reviewed version and a failure keeps the person", async () => {
  const ui = await library((path, body, method) => method === "DELETE" ? fail("changed", 409) : { tasks: [], version: 1, confirmation_token: "seen" });
  await ui.find("library-person-friend").onclick();
  await ui.find("library-delete-person").onclick();
  assert.deepEqual(ui.calls.at(-1), { path: "/api/library/people/friend", body: { expected_version: 1, confirmation_token: "seen" }, method: "DELETE" });
  assert.ok(ui.find("library-person-friend"));
  ui.answer = path => path.endsWith("/usage") ? { tasks: [], version: 1, confirmation_token: "seen" } : {};
  ui.saved = { ...PEOPLE, people: [PEOPLE.people[0]] };
  await ui.find("library-delete-person").onclick();
  assert.equal(ui.find("library-person-friend"), undefined);
  assert.equal(ui.find("library-value-ref").value, "OLD");
});

test("kinds of values are saved with one button and a kind in use stays", async () => {
  const ui = await library();
  await ui.find("library-open-types").onclick();
  ui.type("library-en-custom_text", "Note");
  ui.find("library-add-type").onclick();
  const key = ui.element("library-panel").querySelectorAll("*").map(e => String(e.id)).find(id => id.startsWith("library-ru-kind_")).slice("library-ru-".length);
  ui.type(`library-ru-${key}`, "Договор"); ui.type(`library-en-${key}`, "Contract");
  await ui.find("library-save").onclick();
  assert.deepEqual(ui.calls.map(c => [c.method, c.path]), [["PUT", "/api/library/field-types/custom_text"], [undefined, "/api/library/field-types"]]);
  assert.equal(ui.calls[1].body.key, key);
  ui.answer = () => fail("field_type_in_use", 409);
  ui.find("library-remove-type-badge").onclick();
  await ui.find("library-save").onclick();
  assert.ok(ui.find("library-en-badge").parent.querySelectorAll("*").some(e => /in use/.test(e.textContent)));
});

test("a retry does not repeat the kinds of values that were already saved", async () => {
  const ui = await library();
  await ui.find("library-open-types").onclick();
  ui.type("library-en-custom_text", "Note");
  ui.type("library-en-badge", "Pass");
  let failing = true;
  ui.answer = path => path.endsWith("/badge") && failing ? fail("offline", 503) : {};
  await ui.find("library-save").onclick();
  assert.equal(ui.execute("Library.hasChanges()"), true);
  failing = false; ui.calls = [];
  await ui.find("library-save").onclick();
  assert.deepEqual(ui.calls.map(c => c.path), ["/api/library/field-types/badge"]);
});

function resultEditor() {
  const ui=factsEditor();
  ui.execute(`task.document.retention={mode:'inherit',explicit:null};
    task.document.written_followup={mode:'preferred',channels:[],request:['Synthetic instructions'],capture_promised_timeframe:true};
    task.document.verification.fields=[{ref:'output.case_number',method:'read_back_and_confirm'}]; editTask();`);
  return ui;
}

test("output form keeps invalid buffer through language/redraw and late save; rename/delete rewrites verification", async () => {
  const ui=resultEditor();
  assert.ok(ui.find('output-edit-0'));
  ui.execute('invalidateDraft()');
  let finish; ui.context.pending=new Promise(resolve=>{finish=resolve;}); ui.execute('api=async()=>pending');
  const saving=ui.execute("$('save').onclick()");
  ui.find('output-edit-0').onclick();
  ui.find('output-key').value='ticket'; ui.find('output-key').oninput();
  ui.find('output-type').value=''; ui.find('output-type').oninput();
  await ui.find('output-apply').onclick();
  finish(ui.execute('({...task,revision:2})')); await saving;
  ui.execute("language='ru';translate()");
  assert.equal(ui.find('output-key').value,'ticket');
  assert.equal(ui.find('output-type').value,'');
  assert.equal(ui.element('save').disabled,true); assert.equal(ui.element('editor-mode').disabled,true);
  let writes=0;ui.context.write=()=>writes++;ui.execute('api=async()=>write()');
  await ui.execute("$('save').onclick()"); assert.equal(writes,0);
  ui.find('output-type').value='string|null'; ui.find('output-type').oninput();
  await ui.find('output-apply').onclick();
  assert.equal(ui.execute('documentDraft().verification.fields[0].ref'),'output.ticket');
  ui.find('output-delete-0').onclick(); assert.match(ui.find('output-delete-impact').textContent,/1/);
  ui.find('output-delete-cancel').onclick(); assert.equal(ui.execute('documentDraft().verification.fields.length'),1);
  ui.find('output-delete-0').onclick(); ui.find('output-delete-confirm').onclick();
  assert.equal(ui.execute('documentDraft().verification.fields.length'),0);
});

test("retention mode needs confirmation to discard overrides and dynamic TTL errors open the form", () => {
  const ui=resultEditor();
  assert.ok(ui.find('retention-mode'));
  ui.find('retention-mode').value='explicit'; ui.find('retention-mode').onchange();
  const ttl=ui.element('scenario-form').querySelector('[data-path="retention.explicit.transcript.ttl"]');
  ttl.value='invalid';ttl.oninput();
  ui.execute("language='ru';translate()");
  assert.equal(ui.element('scenario-form').querySelector('[data-path="retention.explicit.transcript.ttl"]').value,'invalid');
  ui.find('retention-mode').value='inherit';ui.find('retention-mode').onchange();
  assert.equal(ui.execute('documentDraft().retention.mode'),'explicit');
  ui.find('retention-inherit-cancel').onclick();
  assert.equal(ui.execute('documentDraft().retention.explicit.transcript.ttl'),'invalid');
  ui.execute("showIssues([{path:'retention.explicit.transcript.ttl',code:'invalid_retention_ttl'}]);advancedEditor=true;setEditorMode()");
  ui.element('issues').children[0].children[0].onclick();
  assert.equal(ui.execute('advancedEditor'),false);
  assert.equal(ui.find('section-result').open,true);
  ui.find('retention-mode').value='inherit';ui.find('retention-mode').onchange();ui.find('retention-inherit-confirm').onclick();
  assert.equal(ui.execute('documentDraft().retention.explicit'),null);
});

test("followup picker keeps grants independent and errors open result controls without JSON", async () => {
  const ui=resultEditor();
  assert.ok(ui.find('followup-ref-0'));
  ui.find('followup-ref-0').checked=true;await ui.find('followup-ref-0').onchange();
  assert.equal(ui.execute('documentDraft().written_followup.channels[0].recipient_ref'),'context.facts.reference');
  assert.equal(ui.execute('documentDraft().disclosure.fields[0].mode'),'requires_approval');
  assert.equal(ui.execute('documentDraft().verification.fields.length'),1);
  ui.execute("showIssues([{path:'written_followup.channels.0.recipient_ref',code:'followup_recipient_not_disclosed'}])");
  ui.element('issues').children[0].children[0].onclick();
  assert.equal(ui.execute('advancedEditor'),false);assert.equal(ui.find('section-result').open,true);
});


test("preflight reads retention from the snapshot and followup/output from the saved revision", () => {
  const ui=resultEditor();
  ui.execute(`task.document.target={organization:'Synthetic service',phone_number:'synthetic-destination'};task.document.objective={primary:'Synthetic enquiry'};
    task.document.written_followup.channels=[{type:'email',recipient_ref:'context.facts.reference',verify_recipient:'read_back_and_confirm'}];
    snapshot={id:'snapshot',participants:[],disclosures:[],actions:[],safety_limits:{max_call_duration_seconds:60,max_call_cost:{amount:'0',currency:'XXX'},max_task_total_cost:{amount:'0',currency:'XXX'}},monetary_limit:{amount:'0',currency:'XXX'},retention:TaskEditor.setRetentionMode(task.document,'explicit').retention};
    $('document').value=JSON.stringify({...task.document,output:{fields:{unsaved_field:'DRAFT'}},retention:{mode:'inherit',explicit:null}});drawPreflight();`);
  const text=ui.element('preflight-summary').querySelectorAll('*').map(node=>node.textContent).join(' ');
  assert.match(text,/P7D/);assert.match(text,/case_number/);assert.match(text,/context.facts.reference/);
  assert.doesNotMatch(text,/unsaved_field|DRAFT/);
  const choice=()=>ui.element('preflight-summary').querySelectorAll('*').map(node=>node.textContent).join(' ');
  ui.execute("language='en';snapshot.monetary_limit.amount='100';task.document.authority={};drawPreflight();");
  assert.match(choice(),/Pass the offer on to me/);
  ui.execute("task.document.authority={accept_within_limit:true};drawPreflight();");
  assert.match(choice(),/The assistant agrees itself/);
});


test("external preflight confirmation does not start a call and late review preserves a draft", async () => {
  const ui=resultEditor();
  ui.execute(`snapshot={id:'exact',dialogue_boundary:'external_agent'}; $('confirm-check').checked=true; updateButtons();`);
  assert.equal(ui.element('start').hidden,true);
  assert.equal(ui.element('confirm-external').hidden,false);
  const requests=[];
  ui.context.request=(path,body)=>{requests.push(path);return {confirmed:true}};
  ui.execute('api=async(path,body)=>request(path,body)');
  await ui.execute("$('confirm-external').onclick()");
  assert.deepEqual(requests,['/api/preflights/exact/confirm']);
  assert.equal(ui.element('confirm-external').disabled,true);
  assert.match(ui.element('message').textContent,/external agent/i);

  ui.execute('snapshot=null;');
  let finish;ui.context.pending=new Promise(resolve=>finish=resolve);
  ui.execute('api=async()=>pending');
  const loading=ui.execute("openPreflight('late')");
  ui.execute("$('document').value=JSON.stringify({...task.document,metadata:{title:'Unsaved'}});invalidateDraft();");
  finish({task:ui.execute('task'),snapshot:{id:'late'}});
  await loading;
  assert.equal(ui.execute('snapshot'),null);
  assert.equal(ui.execute('dirty'),true);
  assert.equal(ui.execute('documentDraft().metadata.title'),'Unsaved');
});

test("external live turn blocks duplicate callee input and hides manual agent decisions", () => {
  const ui = workbench();
  ui.execute("call={id:'external',state:'active.agent',driver:'external_agent',awaiting_external_turn:true}; updateButtons();");
  assert.equal(ui.element('test-decision-fields').hidden,true);
  assert.equal(ui.element('external-turn-status').hidden,false);
});

test("external confirmation discovers an MCP-started run without leaving the screen or losing a draft", async () => {
  const ui = factsEditor();
  ui.execute(`
    csrf='token'; currentAccount='owner';
    snapshot={id:'exact',dialogue_boundary:'external_agent'};
    confirmedSnapshotId='exact'; discoverySnapshotId='exact'; nextDiscoveryAt=0; discoveryUntil=Date.now()+60000;
    activeId=null; dirty=true; show('preflight-panel');
  `);
  const paths=[];
  ui.context.capture=path=>paths.push(path);
  ui.execute(`api=async path=>{
    capture(path);
    if(path==='/api/simulations') return [
      {id:'finished',snapshot_id:'exact',state:'completed',started_at:1},
      {id:'mcp-run',snapshot_id:'exact',state:'active.agent',started_at:2}
    ];
    return {};
  }`);
  await ui.execute("pollState()");
  assert.equal(ui.execute("activeId"),"mcp-run");
  assert.equal(ui.element("active-strip").hidden,false);
  assert.equal(ui.element("preflight-panel").hidden,false);
  assert.equal(ui.element("call-panel").hidden,true);
  assert.equal(ui.execute("dirty"),true);
  assert.equal(ui.execute("documentDraft().context.facts.reference"),"SYNTHETIC");
  assert.deepEqual(paths,["/api/simulations"]);
});

test("discovery never restores an already finished MCP run", async () => {
  const ui = workbench();
  ui.execute("csrf='token'; discoverySnapshotId='exact'; nextDiscoveryAt=0; discoveryUntil=Date.now()+60000; activeId=null; $('active-strip').hidden=true;");
  ui.execute("api=async()=>[{id:'finished',snapshot_id:'exact',state:'completed',started_at:1}]");
  await ui.execute("pollState()");
  assert.equal(ui.execute("activeId"),null);
  assert.equal(ui.element("active-strip").hidden,true);
});

test("external discovery is rate limited between list requests", async () => {
  const ui = workbench();
  let list=0;
  ui.context.count=()=>{list+=1;};
  ui.execute("csrf='token'; discoverySnapshotId='exact'; nextDiscoveryAt=Date.now()+1000; activeId=null; api=async()=>{count(); return [];};");
  await ui.execute("pollState()");
  assert.equal(list,0);
});

test("a superseded session cannot apply a late discovery response", async () => {
  const ui = workbench();
  let finish;
  ui.execute("csrf='token'; discoverySnapshotId='exact'; nextDiscoveryAt=0; discoveryUntil=Date.now()+60000; activeId=null; sessionEpoch=3; $('active-strip').hidden=true;");
  ui.context.pending=new Promise(resolve=>{finish=resolve;});
  ui.execute("api=async()=>pending");
  const polling=ui.execute("pollState()");
  ui.execute("sessionEpoch=4");
  finish([{id:'mcp-run',snapshot_id:'exact',state:'active.agent',started_at:1}]);
  await polling;
  assert.equal(ui.execute("activeId"),null);
  assert.equal(ui.element("active-strip").hidden,true);
});

test("models screen keeps the API token write-only and never prefills it", async () => {
  const ui = workbench();
  ui.execute(`api=async()=>[
    {component:'stt',source_kind:'external_endpoint',adapter:'openai_compatible',model_id:'synthetic',base_url:'https://openrouter.ai/api/v1',timeout_seconds:30,headers:{},credential_configured:true,credential_hint:'deadbeef',state:'tested',active:false,tested_at:null},
    {component:'llm',source_kind:null,adapter:null,model_id:null,base_url:null,timeout_seconds:null,headers:{},credential_configured:false,credential_hint:null,state:'missing',active:false,tested_at:null},
    {component:'tts',source_kind:null,adapter:null,model_id:null,base_url:null,timeout_seconds:null,headers:{},credential_configured:false,credential_hint:null,state:'missing',active:false,tested_at:null}
  ]`);
  await ui.execute("loadModels()");
  const card = ui.element("models-components").children.find(node => node.className?.includes("model-card"));
  const nodes = card.querySelectorAll("*");
  const token = nodes.find(node => node.type === "password");
  assert.ok(token);
  assert.equal(token.value, "");
  assert.equal(token.placeholder, "Key saved");
  const text = ui.element("models-components").querySelectorAll("*").map(node => node.textContent).join(" ");
  assert.doesNotMatch(text, /deadbeef/);
});

test("saving a model profile submits a typed token and clears it locally", async () => {
  const ui = workbench();
  ui.execute(`let bodies=[]; api=async(path,body)=>{ if(body) bodies.push({path,body}); if(path.endsWith('/test')) return {health:{ok:true}}; return [{component:'stt',source_kind:'local_worker',adapter:'fake_stt',model_id:'synthetic',base_url:null,timeout_seconds:30,headers:{},credential_configured:false,credential_hint:null,state:'saved_untested',active:false,tested_at:null}]; };`);
  await ui.execute("loadModels()");
  const card = ui.element("models-components").children.find(node => node.className?.includes("model-card"));
  const nodes = card.querySelectorAll("*");
  const token = nodes.find(node => node.type === "password");
  token.value = "synthetic-voice-secret-token";
  await nodes.find(node => node.textContent === "Check and turn on").onclick();
  const saved = ui.execute("bodies").find(item => item.path === "/api/voice/profiles/stt");
  assert.equal(saved.body.token, "synthetic-voice-secret-token");
  assert.equal(token.value, "");
  assert.doesNotMatch(ui.element("models-components").querySelectorAll("*").map(node => node.textContent).join(" "), /synthetic-voice-secret-token/);
});

test("readiness renders capabilities and component states", () => {
  const ui = workbench();
  ui.execute("renderReadiness({components:[{component:'core',state:'ready'},{component:'telephony',state:'missing'}],can_create_tasks:true,can_run_dry_run:true,can_call:false})");
  const text = ui.element("readiness").querySelectorAll("*").map(node => node.textContent).join(" ");
  assert.match(text, /You can create scenarios, run trial conversations\./);
  assert.match(text, /Application/);
  assert.match(text, /ready/);
  assert.match(text, /Telephony/);
  assert.match(text, /not configured/);
  assert.doesNotMatch(text, /make calls/);
});

test("loopback renders transcript, reply, latency and audio", () => {
  const ui = workbench();
  ui.execute("renderLoopback({transcript:'hello', reply:'hi there', total_ms:1234, audio_base64:'QUJD', segments:1, interrupted:false})");
  const nodes = ui.element("loopback-result").querySelectorAll("*");
  const text = nodes.map(node => node.textContent).join(" ");
  assert.match(text, /hello/);
  assert.match(text, /hi there/);
  assert.match(text, /1\.2 s/);
  const audio = nodes.find(node => node.tagName === "AUDIO");
  assert.ok(audio);
  assert.match(audio.src, /^data:audio\/mpeg;base64,QUJD/);
});

test("the conversation reads like a messenger with sides, events and translations", () => {
  const ui = workbench();
  ui.execute("language = 'en'");
  const turns = [
    {role: "user", text: "For support press 2.", line: "ivr", turn: 1},
    {role: "agent", text: "", dtmf: "2", note: "Support fits the goal.", turn: 1},
    {role: "user", text: "Hola, soy Ana.", line: "person", turn: 2, translation: {language: "en", text: "Hi, I am Ana."}},
    {role: "agent", text: "Good morning.", turn: 2},
    {role: "operator", text: "I will take it from here.", turn: 2},
  ];
  const chat = ui.context.chatView(turns, {translation: "en", partial: "I need"});
  const items = chat.children.map(item => [item.className, item.children.map(part => part.textContent)]);
  assert.deepEqual(items, [
    ["chat-bubble them chat-ivr", ["Callee · automated menu", "For support press 2."]],
    ["chat-event", ["⌨ Pressed keys 2"]],
    ["chat-event", ["📝 Assistant note: Support fits the goal."]],
    ["chat-bubble them", ["Callee", "Hola, soy Ana.", "Hi, I am Ana."]],
    ["chat-bubble us", ["AidoVox", "Good morning."]],
    ["chat-bubble operator", ["You (operator)", "I will take it from here."]],
    ["chat-bubble them chat-partial", ["Callee", "I need…"]],
  ]);
});

test("a finished call shows its outcome in the chat and as facts", () => {
  const ui = workbench();
  ui.execute("language = 'en'");
  const chat = ui.context.chatView([
    {role: "user", text: "Please rate us from 1 to 5.", turn: 1, line: "survey"},
    {role: "agent", text: "", turn: 1, outcome: "resolved"},
  ]);
  assert.deepEqual(chat.children.map(item => [item.className, item.children.map(part => part.textContent)]), [
    ["chat-bubble them chat-survey", ["Callee · satisfaction survey", "Please rate us from 1 to 5."]],
    ["chat-event chat-outcome", ["🏁 Outcome: Resolved"]],
  ]);
  const facts = ui.context.resultFacts({
    outcome: "callback_promised", end_reason: "hangup", seconds: 95,
    result: {case_number: "A-7", offers: ["10% off", "free month"], confirmed: true, custom_field: "x"},
  });
  assert.deepEqual(Array.from(facts, pair => pair.join(": ")), [
    "Case number: A-7", "Offers: 10% off · free month", "confirmed: ✓", "custom field: x", "Ended by: other side",
  ]);
  assert.equal(ui.context.outcomeText("something_new"), "something_new");
});

test("operator alerts show in the chat and in the call result", () => {
  const ui = workbench();
  ui.execute("language = 'en'");
  const chat = ui.context.chatView([
    {role: "user", text: "Please read me the code from the SMS.", turn: 1},
    {role: "agent", text: "One moment, please.", turn: 1, alert: "code", note: "SMS code requested"},
  ]);
  assert.deepEqual(chat.children.map(item => item.className), [
    "chat-bubble them", "chat-bubble us", "chat-event", "chat-event chat-alert",
  ]);
  assert.equal(chat.children.at(-1).children[0].textContent, "⚠ They ask for a code, password or PIN");
  const lines = ui.context.resultFacts({outcome: "holder_required", end_reason: "assistant", alerts: ["code", "holder", "code"]}).map(pair => pair.join(": "));
  assert.ok(lines.includes("Alerts: They ask for a code, password or PIN · They want the account holder"));
  assert.equal(ui.context.alertText("new_kind"), "new_kind");
});

test("a call that may be repeated offers a new review with the suggested time", () => {
  const ui = workbench();
  ui.execute("language = 'en'");
  const now = Date.parse("2026-01-05T10:00:00Z");
  const soon = {task_id: "t1", reason: "dropped", after: "2026-01-05T09:55:00Z", left: 2};
  assert.equal(ui.context.retryText(soon, now), "The line dropped on hold · you can call again now · attempts left: 2");
  // A minute ahead is still a time to wait for, not "now".
  const minute = ui.context.retryText({...soon, after: "2026-01-05T10:01:00Z"}, now);
  assert.match(minute, /^The line dropped on hold · call again from .+ · attempts left: 2$/);
  const later = ui.context.retryText({...soon, reason: "closed", after: "2026-01-06T09:00:00Z"}, now);
  assert.match(later, /^Closed now · call again from .+ · attempts left: 2$/);
  const view = ui.context.retryView(soon);
  assert.equal(view.className, "retry-offer");
  assert.equal(view.children.at(-1).textContent, "↻ Call again");
});

test("a lost connection is told once and the message leaves when it is back", () => {
  const ui = workbench(), text = () => ui.element("message").textContent;
  ui.execute("connected('calls', false)");
  const lost = text();
  assert.ok(lost);
  ui.execute("clearMessage(); connected('calls', false); connected('run', false)");
  assert.equal(text(), "");
  ui.execute("note('lost'); connected('calls', true)");
  assert.equal(text(), lost);
  ui.execute("connected('run', true)");
  assert.equal(text(), "");
  ui.execute("connected('run', false); note('unsaved'); connected('run', true)");
  assert.notEqual(text(), "");
});

test("a lost connection is over only after an answer, and the next account starts anew", async () => {
  const ui = workbench(), text = () => ui.element("message").textContent;
  ui.execute("csrf='token'; discoverySnapshotId='s'; nextDiscoveryAt=0; discoveryUntil=Date.now()+60000; api=async()=>{throw Error('down')}");
  await ui.execute("pollState()");
  const lost = text();
  assert.equal(lost, ui.execute("t('lost')"));
  await ui.execute("pollState()"); // not yet time to ask again
  assert.equal(text(), lost);
  ui.execute("nextDiscoveryAt=0; api=async()=>[]");
  await ui.execute("pollState()");
  assert.equal(text(), "");
  ui.execute("connected('calls', false); api=async()=>({required:false})");
  await ui.execute("showLogin()");
  assert.equal(ui.execute("offline.size"), 0);
});

test("a warning right after a success is not marked as one", () => {
  const ui = workbench(), message = ui.element("message");
  ui.execute("note('saved')");
  assert.equal(message.dataset.done, message.textContent);
  ui.execute("note('unsaved')");
  assert.notEqual(message.dataset.done, message.textContent);
});
