import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const path = new URL("../../src/aidovox/web/static/task-editor.js", import.meta.url);
const context = vm.createContext({});
vm.runInContext(readFileSync(path, "utf8"), context);
const editor = vm.runInContext("TaskEditor", context);

function factDocument() {
  return {context:{facts:{reference:"SYNTHETIC", count:0, flag:false, empty:null},assumptions:["Keep"]},
    disclosure:{groups:[],fields:[{ref:"context.facts.reference",mode:"requires_approval"},{ref:"context.facts.reference_extra",mode:"forbidden"}]},
    verification:{fields:[{ref:"context.facts.reference",method:"read_back_and_confirm"},{ref:"output.case_number",method:"read_back_and_confirm"}]},
    written_followup:{mode:"required",channels:[{type:"email",recipient_ref:"context.facts.reference",verify_recipient:"read_back_and_confirm"}]},
    output:{fields:{case_number:"string"}},retention:{mode:"inherit"}};
}

test("facts preserve scalar types, reject invalid numbers/keys and never grant disclosure", () => {
  assert.equal(typeof editor.changeFact,"function");
  const original=factDocument();
  for (const [type,raw,expected] of [["string","0012","0012"],["number","0",0],["number","12.5",12.5],["boolean","false",false],["null","",null]]) {
    const changed=editor.changeFact(original,null,"new_fact",type,raw);
    assert.equal(changed.context.facts.new_fact,expected);
    assert.equal(changed.disclosure.fields.length,original.disclosure.fields.length);
    assert.deepEqual(JSON.parse(JSON.stringify(changed.retention)),original.retention);
  }
  for(const value of ["", "NaN", "Infinity", "1e999", "9007199254740993", "0x10", "01"]) assert.throws(()=>editor.changeFact(original,null,"new_fact","number",value));
  for(const key of ["__proto__","a.b","", "two words"]) assert.throws(()=>editor.changeFact(original,null,key,"string","value"));
  assert.throws(()=>editor.changeFact(original,null,"reference","string","overwrite"));
  assert.equal(original.context.facts.reference,"SYNTHETIC");
});

test("fact rename and deletion update only exact structured references", () => {
  assert.equal(typeof editor.changeFact,"function");
  const original=factDocument();
  const renamed=editor.changeFact(original,"reference","ticket","string","SYNTHETIC");
  assert.equal(Object.hasOwn(renamed.context.facts,"reference"),false);
  assert.equal(renamed.disclosure.fields[0].ref,"context.facts.ticket");
  assert.equal(renamed.disclosure.fields[0].mode,"requires_approval");
  assert.equal(renamed.disclosure.fields[1].ref,"context.facts.reference_extra");
  assert.equal(renamed.verification.fields[0].ref,"context.facts.ticket");
  assert.equal(renamed.written_followup.channels[0].recipient_ref,"context.facts.ticket");
  assert.deepEqual(JSON.parse(JSON.stringify(editor.factUsage(renamed,"ticket"))),{disclosure:1,verification:1,followup:1});
  const removed=editor.removeFact(renamed,"ticket");
  assert.equal(Object.hasOwn(removed.context.facts,"ticket"),false);
  assert.equal(removed.disclosure.fields.length,1);
  assert.equal(removed.verification.fields[0].ref,"output.case_number");
  assert.equal(removed.written_followup.channels.length,0);
  assert.equal(removed.written_followup.mode,"required");
  assert.equal(original.context.facts.reference,"SYNTHETIC");
});

test("fact disclosure and verification are separate opt-in rules with person-scoped options", () => {
  assert.equal(typeof editor.setFactDisclosure,"function");
  const doc=factDocument(); doc.participants={caller:{person_profile_id:"owner"},represented_party:{person_profile_id:null}};
  const catalog={people:[{id:"owner",display_name:"Owner"}],fields:[{id:"a",person_id:"owner",reference_key:"email",label:"Email"},{id:"b",person_id:"other",reference_key:"private",label:"Other"}]};
  const verified=editor.setVerification(doc,"context.facts.flag",true,catalog);
  assert.equal(verified.verification.fields.at(-1).method,"read_back_and_confirm");
  assert.equal(verified.disclosure.fields.length,doc.disclosure.fields.length);
  const selected=editor.setFactDisclosure(verified,"flag","allowed");
  assert.equal(selected.disclosure.fields.at(-1).ref,"context.facts.flag");
  assert.equal(editor.setFactDisclosure(selected,"flag","").disclosure.fields.some(f=>f.ref==="context.facts.flag"),false);
  const refs=editor.verificationOptions(doc,catalog).map(item=>item.ref);
  assert.ok(refs.includes("context.facts.empty") && refs.includes("output.case_number") && refs.includes("participants.caller.email"));
  assert.equal(refs.includes("participants.represented_party.private"),false);
  assert.throws(()=>editor.setVerification(doc,"context.facts.missing",true,catalog));
  assert.equal(editor.setVerification(verified,"context.facts.flag",false,catalog).verification.fields.length,doc.verification.fields.length);
});

test("editing one field preserves unexposed settings and scalar fact types", () => {
  assert.ok(editor, "structured editor is available");
  const original = {metadata:{title:"Before"},context:{facts:{count:12,flag:false,empty:null}},retention:{mode:"explicit",explicit:{audit_log:{ttl:"P7D"}}}};
  const changed = editor.patch(original, "metadata.title", "After");
  assert.equal(changed.metadata.title, "After");
  assert.equal(original.metadata.title, "Before");
  assert.deepEqual(JSON.parse(JSON.stringify(changed.context)), original.context);
  assert.deepEqual(JSON.parse(JSON.stringify(changed.retention)), original.retention);
});

test("list fields split lines, budgets retain decimal precision, blank duration is not zero", () => {
  assert.ok(editor, "structured editor is available");
  const original = {objective:{success_criteria:["old"]},safety:{max_call_duration_seconds:60,max_call_cost:{amount:"0"}}};
  const lines = editor.patch(original, "objective.success_criteria", "First\n\n Second ");
  assert.deepEqual(Array.from(lines.objective.success_criteria), ["First", "Second"]);
  const money = editor.patch(original, "safety.max_call_cost.amount", "12345678901234567890.12");
  assert.equal(money.safety.max_call_cost.amount, "12345678901234567890.12");
  assert.equal(editor.patch(original, "safety.max_call_duration_seconds", "").safety.max_call_duration_seconds, "");
  assert.equal(editor.patch(original, "safety.max_call_duration_seconds", "90").safety.max_call_duration_seconds, 90);
});

test("remaining policy fields are form-editable without narrowing free-text identifiers", () => {
  const doc = {
    conversation:{
      language:{require_ready_voice_reference:true},
      off_topic:{redirect_attempts:1,after_limit:"return_to_goal_or_end"},
      ivr:{preferred_departments:["returns"],max_navigation_attempts:2},
      voicemail:{mode:"disabled"},
      retry:{retry_on:["busy"],authorization:"preapproved_in_task",respect_schedule_window:true},
      exception_templates:{external_agent_unavailable:"technical_end",protected_data_request:"polite_refusal",emergency_end:"emergency_end"},
    },
    schedule:{allowed_window:{days:["mon","fri"]},when_missed:"require_approval"},
    human_control:{supervision:"live",allow_text_coaching:true,allow_voice_takeover:false,
      ephemeral_input:{allow_one_time_code:true,ttl_seconds:120,single_use:true,persist:false}},
  };
  const fields = Object.fromEntries(editor.fields(doc).map(field => [field.path, field]));
  for (const path of [
    "conversation.language.require_ready_voice_reference", "conversation.off_topic.redirect_attempts",
    "conversation.off_topic.after_limit", "conversation.ivr.preferred_departments",
    "conversation.ivr.max_navigation_attempts", "conversation.retry.retry_on",
    "conversation.retry.authorization", "conversation.retry.respect_schedule_window",
    "conversation.exception_templates.external_agent_unavailable", "conversation.exception_templates.protected_data_request",
    "conversation.exception_templates.emergency_end", "schedule.allowed_window.days", "schedule.when_missed",
    "human_control.supervision", "human_control.allow_text_coaching", "human_control.ephemeral_input.allow_one_time_code",
    "human_control.ephemeral_input.ttl_seconds", "human_control.ephemeral_input.single_use",
  ]) assert.ok(fields[path], path);
  for (const path of ["conversation.voicemail.mode", "human_control.allow_voice_takeover", "human_control.ephemeral_input.persist"])
    assert.equal(fields[path].kind, "fixed", path);
  const changed = editor.patch(doc, "conversation.retry.retry_on", "disconnected_during_hold\nprovider_custom_reason");
  assert.deepEqual(Array.from(changed.conversation.retry.retry_on), ["disconnected_during_hold", "provider_custom_reason"]);
  assert.equal(editor.patch(changed, "conversation.exception_templates.emergency_end", "custom_template_id").conversation.exception_templates.emergency_end, "custom_template_id");
  assert.throws(() => editor.patch(doc, "human_control.allow_voice_takeover", "true"));
});

test("changing a disclosure rule touches only that explicit rule, never a group's members", () => {
  assert.ok(editor, "structured editor is available");
  const original = {disclosure:{groups:[{ref:"participants.caller.data_groups.basic",mode:"allowed"}],fields:[{ref:"context.facts.reference",mode:"forbidden"}]}};
  const changed = editor.patch(original, "disclosure.fields.0.mode", "requires_approval");
  assert.equal(changed.disclosure.fields[0].mode, "requires_approval");
  assert.equal(changed.disclosure.groups[0].mode, "allowed");
  assert.equal(original.disclosure.fields[0].mode, "forbidden");
  assert.throws(() => editor.patch(original, "disclosure.fields.0.mode", "allow_everything"));
  assert.throws(() => editor.patch(original, "__proto__.polluted", "yes"));
});

test("switching dialogue mode preserves the configured model and chooses no implicit fallback", () => {
  assert.ok(editor, "structured editor is available");
  const original = {runtime:{dialogue_driver:"builtin_llm",model_profile:"configured-model"}};
  const changed = editor.patch(original, "runtime.dialogue_driver", "external_agent");
  assert.equal(changed.runtime.dialogue_driver, "external_agent");
  assert.equal(changed.runtime.model_profile, "configured-model");
  assert.equal(editor.patch(changed, "runtime.dialogue_driver", "none").runtime.dialogue_driver, "none");
});

test("malformed advanced disclosure data does not prevent editing unrelated fields", () => {
  const doc = {metadata:{title:"Draft"},disclosure:{groups:{},fields:[null]}};
  const changed = editor.patch(doc, "metadata.title", "Correcting draft");
  assert.equal(changed.metadata.title, "Correcting draft");
  assert.equal(changed.disclosure.fields[0], null);
});

function representedDocument() {
  return {
    metadata:{title:"Keep objective"}, conversation:{opening:"Keep wording for review"}, safety:{max_call_duration_seconds:90},
    participants:{caller:{person_profile_id:"owner"},represented_party:{person_profile_id:"old",relationship_to_caller:"Friend",authority:{basis:"direct_request",scope:"Enquiry",confirmed_by_user:true}}},
    identity:{presentation:"caller_for_represented_party",representation_disclosure:{mode:"at_start",text:"Old wording"},target_relationship:{participant:"represented_party",value:"Customer"}},
    disclosure:{groups:[{ref:"participants.represented_party.data_groups.basic",mode:"allowed"}],fields:[{ref:"participants.represented_party.email",mode:"allowed"},{ref:"participants.caller.email",mode:"requires_approval"},{ref:"context.facts.order",mode:"allowed"}]},
    verification:{fields:[{ref:"participants.represented_party.email"},{ref:"output.case_number"}]},
    written_followup:{mode:"required",channels:[{type:"email",recipient_ref:"participants.represented_party.email"}]},
  };
}

test("replacing a person removes role-bound permissions and destinations but preserves the task", () => {
  assert.equal(typeof editor.resetParticipant, "function");
  const original = representedDocument();
  const changed = editor.resetParticipant(original, "represented_party", "new");
  assert.equal(changed.participants.represented_party.person_profile_id, "new");
  assert.equal(changed.participants.represented_party.authority.confirmed_by_user, false);
  assert.equal(changed.participants.represented_party.authority.scope, null);
  assert.equal(changed.participants.represented_party.relationship_to_caller, null);
  assert.equal(changed.identity.representation_disclosure.text, null);
  assert.equal(changed.identity.target_relationship.value, "");
  assert.equal(changed.disclosure.groups.length, 0);
  assert.deepEqual(Array.from(changed.disclosure.fields, f => f.ref), ["participants.caller.email","context.facts.order"]);
  assert.deepEqual(Array.from(changed.verification.fields, f => f.ref), ["output.case_number"]);
  assert.equal(changed.written_followup.channels.length, 0);
  assert.equal(changed.written_followup.mode, "required");
  assert.equal(changed.metadata.title, "Keep objective");
  assert.equal(changed.conversation.opening, "Keep wording for review");
  assert.equal(changed.safety.max_call_duration_seconds, 90);
  assert.equal(original.disclosure.groups.length, 1);
  assert.equal(editor.resetParticipant(original, "represented_party", null).identity.presentation, "caller_as_self");
});

test("catalog selection is person-scoped, stores references only and permits explicit field overrides", () => {
  assert.equal(typeof editor.selectDisclosure, "function");
  const doc = representedDocument();
  const catalog = {fields:[{id:"email",person_id:"old",reference_key:"email",label:"Email"},{id:"other",person_id:"another",reference_key:"email"}],groups:[{id:"contact",person_id:"old",reference_key:"contact",field_ids:["email"]},{id:"empty",person_id:"old",reference_key:"empty",field_ids:[]}]};
  const grouped = editor.selectDisclosure(doc,catalog,"represented_party","groups","contact","requires_approval");
  const changed = editor.selectDisclosure(grouped,catalog,"represented_party","fields","email","forbidden");
  assert.equal(changed.disclosure.groups[1].ref, "participants.represented_party.data_groups.contact");
  assert.equal(changed.disclosure.fields[0].mode, "forbidden");
  assert.equal(changed.disclosure.fields.length, 3);
  assert.deepEqual(Object.keys(changed.disclosure.fields[0]).sort(), ["mode","ref"]);
  assert.throws(() => editor.selectDisclosure(doc,catalog,"represented_party","fields","other","allowed"));
  assert.throws(() => editor.selectDisclosure(doc,catalog,"represented_party","groups","empty","allowed"));
  assert.throws(() => editor.selectDisclosure(doc,catalog,"represented_party","fields","email",""));
});


test("output rename/delete preserves exact verification settings and custom type descriptions", () => {
  const doc={output:{fields:{case_number:'string|null',case_number_extra:'custom schema'}},verification:{fields:[{ref:'output.case_number',method:'read_back_and_confirm'},{ref:'output.case_number_extra',method:'read_back_and_confirm'}]},disclosure:{fields:[]}};
  const changed=editor.changeOutput(doc,'case_number','ticket','custom result description');
  assert.equal(changed.output.fields.ticket,'custom result description');
  assert.equal(changed.verification.fields[0].ref,'output.ticket');
  assert.equal(changed.verification.fields[1].ref,'output.case_number_extra');
  assert.equal(editor.outputUsage(changed,'ticket'),1);
  assert.equal(editor.removeOutput(changed,'ticket').verification.fields.length,1);
  assert.throws(()=>editor.changeOutput(doc,null,'case_number','string'));
  assert.throws(()=>editor.changeOutput(doc,null,'ok','  '));
  assert.equal(doc.verification.fields[0].ref,'output.case_number');
});

test("retention opt-in has safe defaults and changing policy clears only its obsolete TTL", () => {
  const doc={retention:{mode:'inherit',explicit:null}};
  const changed=editor.setRetentionMode(doc,'explicit');
  assert.equal(changed.retention.explicit.audio.capture,false);
  assert.equal(changed.retention.explicit.transcript.ttl,'P7D');
  changed.retention.explicit.audio.consent_policy='Synthetic consent';
  const next=editor.patch(changed,'retention.explicit.transcript.policy','until_deleted');
  assert.equal(next.retention.explicit.transcript.ttl,null);
  assert.equal(next.retention.explicit.audio.consent_policy,'Synthetic consent');
  assert.equal(editor.patch(next,'retention.explicit.transcript.policy','duration').retention.explicit.transcript.ttl,null);
  assert.equal(editor.setRetentionMode(next,'inherit').retention.explicit,null);
  assert.equal(doc.retention.explicit,null);
});

test("followup chooses only configured email or text fact references without granting disclosure", () => {
  const doc={context:{facts:{email:'synthetic-email-value',count:2,empty:''}},output:{fields:{email:'string'}},participants:{caller:{person_profile_id:'owner'}},disclosure:{fields:[]},verification:{fields:[]},written_followup:{mode:'required',channels:[]}};
  const catalog={fields:[{person_id:'owner',reference_key:'contact.email',field_type:'email',label:'Email'},{person_id:'owner',reference_key:'data_groups.email',field_type:'email'},{person_id:'other',reference_key:'email',field_type:'email'},{person_id:'owner',reference_key:'name',field_type:'text'}]};
  assert.deepEqual(Array.from(editor.followupOptions(doc,catalog),item=>item.ref),['context.facts.email','participants.caller.contact.email']);
  const next=editor.setFollowup(doc,'participants.caller.contact.email',true,catalog);
  assert.equal(next.written_followup.channels[0].verify_recipient,'read_back_and_confirm');
  assert.equal(next.disclosure.fields.length,0); assert.equal(next.verification.fields.length,0);
  assert.throws(()=>editor.setFollowup(doc,'output.email',true,catalog));
  assert.equal(editor.setFollowup(next,'participants.caller.contact.email',false,catalog).written_followup.channels.length,0);
});

test("the survey choice is editable even in documents saved before it existed", () => {
  const original = {conversation:{voicemail:{mode:"disabled"}}, retention:{mode:"inherit"}};
  const changed = editor.patch(original, "conversation.survey.mode", "rate");
  assert.equal(changed.conversation.survey.mode, "rate");
  assert.equal(original.conversation.survey, undefined);
  assert.throws(() => editor.patch(original, "conversation.survey.mode", "ignore"));
});

test("agreeing to a price is a yes or no choice, also in documents saved before it existed", () => {
  const original = {authority:{monetary_limit:{amount:"100",currency:"EUR"}}, retention:{mode:"inherit"}};
  const changed = editor.patch(original, "authority.accept_within_limit", "true");
  assert.equal(changed.authority.accept_within_limit, true);
  assert.equal(editor.patch(changed, "authority.accept_within_limit", "false").authority.accept_within_limit, false);
  assert.throws(() => editor.patch(original, "authority.accept_within_limit", "maybe"));
});
