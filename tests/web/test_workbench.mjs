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
      append(...children) { children.forEach(child => { child.parent = this; }); this.children.push(...children); },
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
    window: { addEventListener() {} },
  });
  vm.runInContext(readFileSync(new URL("../../src/aidovox/web/static/task-editor.js", import.meta.url), "utf8"), context);
  const libraryPath = new URL("../../src/aidovox/web/static/library.js", import.meta.url);
  vm.runInContext(readFileSync(libraryPath, "utf8"), context);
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

test("picker searches metadata, previews groups and needs an explicit disclosure mode", () => {
  const ui = participantEditor();
  ui.execute(`catalog = {people:[{id:'owner',kind:'owner',display_name:'Owner'},{id:'old',kind:'represented',display_name:'Synthetic friend'}],fields:[{id:'email',person_id:'old',reference_key:'email',label:'Email label',field_type:'email'}],groups:[{id:'contact',person_id:'old',reference_key:'contact',name:'Contact group',search_tags:['service'],field_ids:['email']}]}; drawEditor();`);
  const find = id => ui.element("scenario-form").querySelectorAll("*").find(e => e.id === id);
  const search = find("data-search-represented_party");
  assert.ok(search, "person-scoped picker is visible");
  search.value = "service"; search.oninput();
  const item = find("data-item-represented_party");
  assert.equal(item.children.length, 2); // placeholder + matching group
  item.value = "groups:contact"; item.onchange();
  assert.match(find("data-preview-represented_party").textContent, /Email label/);
  assert.equal(find("data-add-represented_party").disabled, true);
  const mode = find("data-mode-represented_party");
  mode.value = "requires_approval"; mode.onchange();
  assert.equal(find("data-add-represented_party").disabled, false);
  find("data-add-represented_party").onclick();
  assert.equal(JSON.parse(ui.element("document").value).disclosure.groups[0].ref, "participants.represented_party.data_groups.contact");
});

test("library field edits save independent group memberships without revealing a stored value", async () => {
  const ui = workbench();
  assert.equal(ui.execute("typeof Library"), "object");
  ui.execute(`catalog={people:[{id:'owner',kind:'owner',display_name:'Owner'}],fields:[{id:'field',person_id:'owner',field_type:'custom_text',label:'Reference',version:1}],groups:[{id:'a',person_id:'owner',name:'First',field_ids:['field'],search_tags:[],version:2},{id:'b',person_id:'owner',name:'Second',field_ids:[],search_tags:[],version:1}]}; api=async path => path.endsWith('/usage') ? {tasks:[],groups:[],version:1} : catalog;`);
  await ui.execute("Library.open('fields'); Library.select('field')");
  const find = id => ui.element("library-panel").querySelectorAll("*").find(e => e.id === id);
  find("library-edit").onclick();
  const membership = find("library-member-b"); membership.checked = true; await membership.onchange();
  let payload;
  ui.context.capture = body => { payload = body; };
  ui.execute("api=async (path,body) => {if(body) {capture(body); throw new Error('library_conflict');} return catalog;}");
  await find("library-save").onclick();
  assert.equal(payload.value, undefined);
  assert.equal(payload.memberships.a.included, true);
  assert.equal(payload.memberships.b.included, true);
  assert.equal(ui.execute("Library.hasChanges()"), true);
  assert.equal(find("library-member-b").checked, true);
});

test("late reveal cannot restore a secret after leaving the library", async () => {
  const ui = workbench();
  assert.equal(ui.execute("typeof Library"), "object");
  ui.execute(`catalog={people:[{id:'owner',display_name:'Owner'}],fields:[{id:'field',person_id:'owner',label:'Reference',field_type:'custom_text',version:1}],groups:[]}; api=async path => path.endsWith('/usage') ? {tasks:[],groups:[],version:1} : catalog;`);
  await ui.execute("Library.open('fields'); Library.select('field')");
  let finish;
  ui.context.revealPromise = new Promise(resolve => { finish = resolve; });
  ui.execute("api=async()=>revealPromise");
  const reveal = ui.element("library-panel").querySelectorAll("*").find(e => e.id === "library-reveal").onclick();
  ui.execute("Library.reset()");
  finish({value:"SYNTHETIC_SECRET",version:1}); await reveal;
  assert.equal(ui.element("library-panel").querySelectorAll("*").some(e => e.textContent.includes("SYNTHETIC_SECRET")), false);
});

function libraryEditor() {
  const ui = workbench();
  ui.execute(`catalog={people:[{id:'owner',kind:'owner',display_name:'Owner',version:1}],fields:[{id:'field',person_id:'owner',field_type:'custom_text',label:'Reference',version:1,confirmed_at:null}],groups:[]}; api=async path => path.endsWith('/usage') ? {tasks:[],groups:[],version:1,confirmation:'preview'} : catalog;`);
  ui.find = id => ui.element("library-panel").querySelectorAll("*").find(e => e.id === id);
  return ui;
}

test("library save blocks navigation and logout while pending, then invalidates preflight", async () => {
  const ui = libraryEditor();
  await ui.execute("Library.open('fields'); Library.select('field')");
  ui.find("library-edit").onclick();
  ui.find("library-label").value = "Updated"; ui.find("library-label").oninput();
  let finish;
  ui.context.pending = new Promise(resolve => { finish = resolve; });
  ui.execute("api=async (path,body) => body ? pending : catalog; snapshot={id:'old'}; validated=true;");
  const saving = ui.find("library-save").onclick();
  assert.equal(ui.execute("Library.hasChanges()"), true);
  await ui.execute("Library.open('people')");
  assert.ok(ui.find("library-label"));
  assert.equal(ui.element("logout").disabled, true);
  finish({id:'field',version:2}); await saving;
  assert.equal(ui.execute("snapshot"), null);
  assert.equal(ui.execute("validated"), false);
  assert.equal(ui.execute("Library.hasChanges()"), false);
});

test("library search and filters use metadata and reset; edit/reveal stay explicit", async () => {
  const ui = libraryEditor();
  await ui.execute("Library.open('fields'); Library.select('field')");
  assert.equal(ui.find("library-value"), undefined);
  ui.find("library-search").value = "absent"; ui.find("library-search").oninput();
  assert.equal(ui.find("library-list").querySelectorAll("*").some(e => e.id === 'library-row-field'), false);
  ui.find("library-clear-filters").onclick();
  assert.ok(ui.find("library-row-field"));
  ui.find("library-edit").onclick();
  ui.find("library-value").value = "SYNTHETIC_DRAFT"; ui.find("library-value").oninput();
  ui.execute("Library.translate()");
  assert.equal(ui.find("library-value").value, "SYNTHETIC_DRAFT");
  await ui.execute("api=async()=>({required:false}); showLogin()");
  assert.equal(ui.element("library-panel").children.length, 0);
});

test("late navigation and hide cannot erase a library draft", async () => {
  const ui = libraryEditor();
  await ui.execute("Library.open('fields'); Library.select('field')");
  let finish;
  ui.context.pendingNavigation = new Promise(resolve => { finish = resolve; });
  ui.execute("api=async()=>pendingNavigation");
  const navigation = ui.execute("loadTasks()");
  ui.find("library-edit").onclick();
  ui.find("library-label").value = "Draft"; ui.find("library-label").oninput();
  finish([]); await navigation;
  assert.equal(ui.element("library-panel").hidden, false);
  assert.equal(ui.find("library-label").value, "Draft");
  assert.equal(ui.execute("Library.hasChanges()"), true);
});

test("catalog refresh cannot erase edits entered while its response is pending", async () => {
  const ui=libraryEditor();
  await ui.execute("Library.open('fields'); Library.select('field')");
  ui.find("library-edit").onclick();
  let finish;
  const original=ui.execute("catalog");
  ui.context.pendingRefresh=new Promise(resolve=>{finish=resolve;});
  ui.execute("api=async()=>pendingRefresh");
  const refreshing=ui.find("library-refresh").onclick();
  ui.find("library-value").value="SYNTHETIC_DRAFT"; ui.find("library-value").oninput();
  finish(original); await refreshing;
  assert.equal(ui.find("library-value")?.value,"SYNTHETIC_DRAFT");
  assert.equal(ui.execute("Library.hasChanges()"),true);
});

test("usage 404 on a deleted selection offers recovery without losing its draft", async () => {
  const ui=libraryEditor();
  await ui.execute("Library.open('fields')");
  let reject;
  ui.context.pendingUsage=new Promise((resolve,fail)=>{reject=fail;});
  ui.execute("api=async(path)=>path.endsWith('/usage')?pendingUsage:{...catalog,fields:[]}");
  const selecting=ui.execute("Library.select('field')");
  ui.find("library-edit").onclick();
  ui.find("library-value").value="SYNTHETIC_DRAFT"; ui.find("library-value").oninput();
  reject(Object.assign(Error('missing'),{status:404}));
  await selecting;
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(ui.find("library-rebase"));
  ui.find("library-rebase").onclick();
  assert.equal(ui.find("library-value").value,"SYNTHETIC_DRAFT");
  assert.equal(ui.find("library-save").disabled,false);
});

test("late conflict metadata cannot restore rebase after cancelling edits", async () => {
  const ui=libraryEditor();
  await ui.execute("Library.open('fields')");
  let finish;
  ui.context.pendingCatalog=new Promise(resolve=>{finish=resolve;});
  ui.execute("api=async(path)=>{if(path.endsWith('/usage')) throw Object.assign(Error('missing'),{status:404}); return pendingCatalog;}");
  const selecting=ui.execute("Library.select('field')");
  ui.find("library-edit").onclick();
  await selecting;
  await new Promise(resolve=>setImmediate(resolve));
  ui.find("library-cancel").onclick();
  finish(ui.execute("({...catalog,fields:[]})"));
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(!!ui.find("library-rebase"),false);
  assert.equal(ui.execute("Library.hasChanges()"),false);
});

test("a late reveal after entering edit cannot appear after cancel", async () => {
  const ui=libraryEditor();
  await ui.execute("Library.open('fields'); Library.select('field')");
  let finish;
  ui.context.revealPending=new Promise(resolve=>{finish=resolve;});
  ui.execute("api=async()=>revealPending");
  const reveal=ui.find("library-reveal").onclick();
  ui.find("library-edit").onclick(); ui.find("library-cancel").onclick();
  finish({value:"SYNTHETIC_SECRET",version:1}); await reveal;
  assert.equal(ui.find("library-revealed").textContent,"••••••••");
});

test("library recovers rotated session CSRF without submitting a draft to a different account", async () => {
  const ui=libraryEditor();
  await ui.execute("Library.open('fields'); Library.select('field')");
  ui.find("library-edit").onclick(); ui.find("library-label").value="Draft"; ui.find("library-label").oninput();
  ui.execute(`currentAccount='account-one'; csrf='expired'; const fixtureCatalog=catalog; api=async(path,body)=>{
    if(path==='/auth/me') return {account:{id:'account-one'},csrf_token:'fresh'};
    if(body && csrf==='expired') throw Object.assign(Error('csrf'),{status:403});
    if(body) return {id:'field',version:2};
    if(path.endsWith('/usage')) return {tasks:[],groups:[],version:2};
    return fixtureCatalog;
  }`);
  await ui.find("library-save").onclick();
  assert.equal(ui.execute("csrf"),"fresh");
  assert.equal(ui.execute("Library.hasChanges()"),false);
  assert.equal(ui.element("logout").disabled,false);
  ui.find("library-edit").onclick(); ui.find("library-label").value="Still private"; ui.find("library-label").oninput();
  ui.execute(`csrf='expired'; let writes=0; api=async(path,body)=>{
    if(path==='/auth/me') return {account:{id:'another-account'},csrf_token:'another-token'};
    if(body){writes++; throw Object.assign(Error('csrf'),{status:403});}
    return fixtureCatalog;
  }`);
  await ui.find("library-save").onclick();
  assert.equal(ui.execute("writes"),1);
  assert.equal(ui.execute("csrf"),"expired");
  assert.equal(ui.execute("Library.hasChanges()"),true);
  assert.equal(ui.find("library-label").value,"Still private");
});

test("new field conflict and deleted membership recover without losing the typed value", async () => {
  const ui=libraryEditor();
  ui.execute("catalog.groups=[{id:'g',person_id:'owner',name:'Contacts',version:1,field_ids:[],search_tags:[]}]");
  await ui.execute("Library.open('fields')"); ui.find("library-add").onclick();
  ui.find("library-label").value="Draft"; ui.find("library-label").oninput();
  ui.find("library-value").value="SYNTHETIC_SECRET"; ui.find("library-value").oninput();
  ui.find("library-member-g").checked=true; await ui.find("library-member-g").onchange();
  ui.execute("const latestCatalog=JSON.parse(JSON.stringify(catalog)); latestCatalog.groups[0].version=2; api=async(path,body)=>{if(body) throw Object.assign(Error('conflict'),{status:409}); return path.endsWith('/usage')?{tasks:[],groups:[],version:2}:latestCatalog;}");
  await ui.find("library-save").onclick();
  assert.equal(ui.find("library-value").value,"SYNTHETIC_SECRET");
  assert.ok(ui.find("library-rebase"));
  ui.find("library-rebase").onclick();
  assert.equal(ui.find("library-member-g").checked,true);
  assert.equal(ui.find("library-value").value,"SYNTHETIC_SECRET");
});

test("deletion remains visible until success and failed DELETE can be reviewed again", async () => {
  const ui=libraryEditor();
  await ui.execute("Library.open('fields'); Library.select('field')");
  await ui.find("library-delete").onclick();
  assert.ok(ui.find("library-delete-confirm"));
  ui.execute("api=async()=>{throw Object.assign(Error('changed'),{status:409});}");
  await ui.find("library-delete-confirm").onclick();
  assert.ok(ui.find("library-row-field"));
  assert.equal(ui.find("library-delete-confirm"),undefined);
  assert.ok(ui.find("library-delete"));
});

test("failed membership usage can retry without losing changes", async () => {
  const ui=libraryEditor();
  ui.execute("catalog.groups=[{id:'g',person_id:'owner',name:'Contacts',version:1,field_ids:[],search_tags:[]}]");
  await ui.execute("Library.open('fields'); Library.select('field')"); ui.find("library-edit").onclick();
  ui.execute("api=async()=>{throw Error('offline');}");
  ui.find("library-member-g").checked=true; await ui.find("library-member-g").onchange();
  assert.equal(ui.find("library-save").disabled,true);
  assert.ok(ui.find("library-usage-retry-g"));
  ui.execute("api=async()=>({tasks:[],groups:[],version:1})");
  await ui.find("library-usage-retry-g").onclick();
  assert.equal(ui.find("library-save").disabled,false);
  assert.equal(ui.find("library-member-g").checked,true);
});

test("successful deletion with failed catalog refresh cannot leave actionable stale details", async () => {
  const ui=libraryEditor();
  await ui.execute("Library.open('fields'); Library.select('field')");
  await ui.find("library-delete").onclick();
  ui.execute("api=async(path,body)=>{if(body)return {deleted:true};throw Error('offline');}");
  await ui.find("library-delete-confirm").onclick();
  assert.ok(!ui.find("library-edit"));
  assert.equal(ui.find("library-add").disabled,true);
  assert.ok(ui.find("library-refresh"));
});


test("library defaults to the owner and scopes lists to the selected person", async () => {
  const ui = workbench();
  ui.execute(`catalog={people:[{id:'owner',kind:'owner',display_name:'Owner',version:1},{id:'other',kind:'represented',display_name:'Friend',version:1}],fields:[{id:'f-owner',person_id:'owner',field_type:'first_name',label:'Owner name',version:1},{id:'f-other',person_id:'other',field_type:'phone',label:'Friend phone',version:1}],groups:[]}; api=async path => path.endsWith('/usage') ? {tasks:[],groups:[],version:1} : catalog;`);
  await ui.execute("Library.open('fields')");
  const rows = () => ui.element("library-panel").querySelectorAll("*").filter(e => typeof e.id === "string" && e.id.startsWith("library-row-")).map(e => e.id);
  assert.deepEqual(rows(), ["library-row-f-owner"]);
  ui.execute("Library.selectPerson('other')");
  assert.deepEqual(rows(), ["library-row-f-other"]);
});

test("dirty library draft blocks a person switch and is preserved", async () => {
  const ui = workbench();
  ui.execute(`catalog={people:[{id:'owner',kind:'owner',display_name:'Owner',version:1},{id:'other',kind:'represented',display_name:'Friend',version:1}],fields:[{id:'f-owner',person_id:'owner',field_type:'custom_text',label:'Ref',version:1}],groups:[]}; api=async path => path.endsWith('/usage') ? {tasks:[],groups:[],version:1} : catalog;`);
  await ui.execute("Library.open('fields'); Library.select('f-owner')");
  const find = id => ui.element("library-panel").querySelectorAll("*").find(e => e.id === id);
  find("library-edit").onclick();
  find("library-label").value = "Draft"; find("library-label").oninput();
  ui.execute("Library.selectPerson('other')");
  assert.equal(find("library-person").value, "owner");
  assert.equal(find("library-label").value, "Draft");
  assert.equal(ui.execute("Library.hasChanges()"), true);
});

test("selecting a record opens the detail and back returns to the list", async () => {
  const ui = workbench();
  ui.execute(`catalog={people:[{id:'owner',kind:'owner',display_name:'Owner',version:1}],fields:[{id:'f-owner',person_id:'owner',field_type:'custom_text',label:'Ref',version:1}],groups:[]}; api=async path => path.endsWith('/usage') ? {tasks:[],groups:[],version:1} : catalog;`);
  await ui.execute("Library.open('fields'); Library.select('f-owner')");
  assert.equal(ui.element("library-panel").className.includes("detail-open"), true);
  const find = id => ui.element("library-panel").querySelectorAll("*").find(e => e.id === id);
  find("library-back").onclick();
  assert.equal(ui.element("library-panel").className.includes("detail-open"), false);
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

test("status screen shows component health and latency without secrets", async () => {
  const ui = workbench();
  ui.execute(`api=async()=>({context:'synthetic_test',generated_at:1,end_to_end:{name:'turn',current_ms:450,p95_ms:1000,target_ms:2000},components:[
    {component:'stt',state:'active',source_kind:'local_worker',active:true,credential_configured:false,capability:null,health:{ok:true,code:'ok',latency_ms:1},latency:[{name:'stt_final',current_ms:120,p95_ms:260,target_ms:400}]},
    {component:'llm',state:'failed',source_kind:'external_endpoint',active:false,credential_configured:true,capability:null,health:{ok:false,code:'auth',latency_ms:null},latency:[]},
    {component:'tts',state:'missing',source_kind:null,active:false,credential_configured:false,capability:null,health:{ok:false,code:'not_configured',latency_ms:null},latency:[]}
  ]});`);
  await ui.execute("loadStatus()");
  assert.equal(ui.element("status-panel").hidden, false);
  const text = ui.element("status-components").querySelectorAll("*").map(node => node.textContent).join(" ");
  assert.match(text, /STT final/);
  assert.match(text, /Authentication failed/);
  assert.match(text, /Not configured/);
  assert.doesNotMatch(text, /synthetic-voice-secret-token/);
});

test("models screen keeps the API token write-only and never prefills it", async () => {
  const ui = workbench();
  ui.execute(`api=async()=>[
    {component:'stt',source_kind:'local_worker',adapter:'fake_stt',model_id:'synthetic',base_url:null,timeout_seconds:30,headers:{},credential_configured:true,credential_hint:'deadbeef',state:'tested',active:false,tested_at:null},
    {component:'llm',source_kind:null,adapter:null,model_id:null,base_url:null,timeout_seconds:null,headers:{},credential_configured:false,credential_hint:null,state:'missing',active:false,tested_at:null},
    {component:'tts',source_kind:null,adapter:null,model_id:null,base_url:null,timeout_seconds:null,headers:{},credential_configured:false,credential_hint:null,state:'missing',active:false,tested_at:null}
  ]`);
  await ui.execute("loadModels()");
  const card = ui.element("models-components").children[0];
  const nodes = card.querySelectorAll("*");
  const token = nodes.find(node => node.type === "password");
  assert.ok(token);
  assert.equal(token.value, "");
  const text = ui.element("models-components").querySelectorAll("*").map(node => node.textContent).join(" ");
  assert.match(text, /Token saved/);
  assert.doesNotMatch(text, /deadbeef/);
});

test("saving a model profile submits a typed token and clears it locally", async () => {
  const ui = workbench();
  ui.execute(`let bodies=[]; api=async(path,body)=>{ if(body) bodies.push({path,body}); return [{component:'stt',source_kind:'local_worker',adapter:'fake_stt',model_id:'synthetic',base_url:null,timeout_seconds:30,headers:{},credential_configured:false,credential_hint:null,state:'saved_untested',active:false,tested_at:null}]; };`);
  await ui.execute("loadModels()");
  const card = ui.element("models-components").children[0];
  const nodes = card.querySelectorAll("*");
  const token = nodes.find(node => node.type === "password");
  token.value = "synthetic-voice-secret-token";
  const saveLabel = ui.execute('t("saveProfile")');
  await nodes.find(node => node.textContent === saveLabel).onclick();
  const saved = ui.execute("bodies").find(item => item.path === "/api/voice/profiles/stt");
  assert.equal(saved.body.token, "synthetic-voice-secret-token");
  assert.equal(token.value, "");
  assert.doesNotMatch(ui.element("models-components").querySelectorAll("*").map(node => node.textContent).join(" "), /synthetic-voice-secret-token/);
});

test("voices screen renders profiles, references and quality issues", async () => {
  const ui = workbench();
  ui.execute(`api=async()=>[{id:'v1',display_name:'Synthetic voice',consent_confirmed:true,active:true,created_at:'',updated_at:'',references:[
    {id:'r1',locale:'ru',transcript:'privet',duration_ms:1500,quality:{ok:true,issues:[]},status:'verified',created_at:''},
    {id:'r2',locale:'ru',transcript:null,duration_ms:500,quality:{ok:false,issues:['too_short']},status:'failed',created_at:''}
  ]}]`);
  await ui.execute("loadVoices()");
  assert.equal(ui.element("voices-panel").hidden, false);
  const text = ui.element("voices-list").querySelectorAll("*").map(node => node.textContent).join(" ");
  assert.match(text, /Synthetic voice/);
  assert.match(text, /Verified/);
  assert.match(text, /too short/);
  assert.match(text, /Active/);
});

test("creating a voice profile posts name and consent", async () => {
  const ui = workbench();
  ui.execute(`let bodies=[]; api=async(path,body)=>{ if(body) bodies.push({path,body}); return []; };`);
  ui.execute("$('voice-name').value='Synthetic voice'; $('voice-consent').checked=true;");
  await ui.execute("$('voice-create').onclick()");
  const created = ui.execute("bodies").find(item => item.path === "/api/voice/voices");
  assert.equal(created.body.display_name, "Synthetic voice");
  assert.equal(created.body.consent_confirmed, true);
});

test("readiness renders capabilities and component states", () => {
  const ui = workbench();
  ui.execute("renderReadiness({components:[{component:'core',state:'ready'},{component:'telephony',state:'missing'}],can_create_tasks:true,can_run_dry_run:true,can_call:false})");
  const text = ui.element("readiness").querySelectorAll("*").map(node => node.textContent).join(" ");
  assert.match(text, /can create tasks/);
  assert.match(text, /Core/);
  assert.match(text, /ready/);
  assert.match(text, /Telephony/);
  assert.match(text, /not configured/);
  assert.doesNotMatch(text, /can call/);
});

test("loopback renders transcript, reply, latency and audio", () => {
  const ui = workbench();
  ui.execute("renderLoopback({transcript:'hello', reply:'hi there', total_ms:123.4, audio_base64:'QUJD', segments:1, interrupted:false})");
  const nodes = ui.element("loopback-result").querySelectorAll("*");
  const text = nodes.map(node => node.textContent).join(" ");
  assert.match(text, /hello/);
  assert.match(text, /hi there/);
  assert.match(text, /123.4/);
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

test("a finished call shows its outcome in the chat and as a result card", () => {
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
  const card = ui.context.resultView({
    outcome: "callback_promised", end_reason: "hangup", seconds: 95,
    result: {case_number: "A-7", offers: ["10% off", "free month"], confirmed: true, custom_field: "x"},
  });
  const [heading, ...lines] = card.children;
  assert.equal(heading.children.at(-1).className, "badge warn");
  assert.deepEqual(lines.map(line => line.children.map(part => part.textContent).join("")), [
    "Ended by: other side", "Duration: 1:35", "Case number: A-7", "Offers: 10% off · free month",
    "confirmed: ✓", "custom_field: x",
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
  const card = ui.context.resultView({outcome: "holder_required", end_reason: "assistant", alerts: ["code", "holder", "code"]});
  const lines = card.children.slice(1).map(line => line.children.map(part => part.textContent).join(""));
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
