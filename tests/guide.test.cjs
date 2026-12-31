// Drive the real sidebar readback methods with independent HTTP and loaded state snapshots.
const assert = require('node:assert/strict');
const test = require('node:test');
global.HTMLElement = class {};
global.customElements = {get: () => undefined, define: (_, component) => { global.Guide = component; }};
require('../candidates/haos_discovery/custom_components/agentic_discovery/guide.js');

const config = {id:'test', conditions:[{weekday:['mon']}]};
const previous = {...config, conditions:[{weekday:['sat']}]};
const state = {entity_id:'automation.test', attributes:{id:'test'}, state:'on'};

function lab({stored = () => config, loaded = () => config, current = () => state} = {}) {
  const guide = Object.create(Guide.prototype);
  let elapsed = 0;
  guide.findRule = () => current(elapsed);
  guide.wait = async () => { elapsed++; };
  guide.native = async (method, arg, path) => {
    if (method === 'callApi') {
      assert.equal(arg,'GET');
      assert.equal(path,'config/automation/config/test');
      return stored(elapsed);
    }
    assert.equal(method,'callWS');
    assert.deepEqual(arg,{type:'automation/config',entity_id:state.entity_id});
    return {config:loaded(elapsed)};
  };
  return {guide, waits:() => elapsed};
}

test('an old enabled entity is not proof that a schedule edit loaded', async () => {
  const {guide, waits} = lab({loaded:n => n < 3 ? previous : config});
  assert.equal(await guide.verifySave(config),true);
  assert.equal(waits(),3);
});

test('a rule that never reloads leaves a bounded unverified result', async () => {
  const {guide, waits} = lab({loaded:() => previous});
  assert.equal(await guide.verifySave(config),false);
  assert.equal(waits(),24);
});

test('an intervening save supersedes our edit while HA reloads', async () => {
  const {guide} = lab({stored:n => n ? previous : config, loaded:n => n ? config : previous});
  assert.equal(await guide.verifySave(config),false);
});

test('a transient missing entity during reload can recover', async () => {
  const {guide, waits} = lab({loaded:n => {
    if (!n) throw Object.assign(new Error(),{code:'not_found'});
    return config;
  }});
  assert.equal(await guide.verifySave(config),true);
  assert.equal(waits(),1);
});

test('lost permissions surface immediately without repeating a write', async () => {
  const {guide, waits} = lab({loaded:() => { throw new Error('unauthorized'); }});
  await assert.rejects(guide.verifySave(config),/unauthorized/);
  assert.equal(waits(),0);
});

test('both copies and the state must still match before changes', async () => {
  const prior = {entity:state.entity_id, config};
  for (const scenario of [
    {loaded:() => previous}, {stored:() => previous}, {current:() => undefined},
    {current:() => ({...state,state:'off'})}, {current:() => ({...state,entity_id:'automation.other'})}
  ]) assert.equal(await lab(scenario).guide.currentRule(prior,'on'),false);
  assert.equal(await lab().guide.currentRule(prior,'on'),true);
});
