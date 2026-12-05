const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const now = Date.parse('2026-12-05T10:00:00Z');
class Clock extends Date {
  constructor(...args) { super(...(args.length ? args : [now])); }
  static now() { return now; }
}
const sandbox = { window: {}, Date: Clock, Intl };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../static/onboarding.js'), 'utf8'), sandbox);
const start = sandbox.window.RimStart;
const allowed = () => true;
function state() {
  return {
    access: { canReadCampaign: true, gameRole: 'RC', side: 'republic' },
    cadence: { status: 'active', slots: { republic: { end: '2026-12-06T10:00:00Z' } } },
    planets: [{ id: 'ukio', name: 'Укио' }],
    council: {
      units: [{ id: 'army-5', name: '5-я армия' }],
      polls: [{ id: 'direction-later', side: 'republic', unit: 'army-5', canVote: true,
        end: '2026-12-05T16:00:00Z', options: [{ id: 'scout', planet: 'ukio', eligible: true }] }]
    },
    commerce: {
      plans: [{ id: 'supply', title: 'Пополнение' }],
      polls: [{ id: 'purchase-first', side: 'republic', status: 'voting', canVote: true,
        endsAt: '2026-12-05T11:00:00Z', plans: ['supply', 'save'] }]
    }
  };
}
const html = s => start.render({ state: s }, 'hq', allowed);

// Catches a fixed council-first recommendation overriding an earlier purchase deadline.
test('next action opens the earliest permitted question across modules', () => {
  const [, action] = start.nextAction(state(), 'RC', allowed);
  assert.match(action, /data-start-decision="commerce"/);
  assert.match(action, /data-id="purchase-first"/);
});

// Catches disappeared voted questions, including the valid save-resources choice.
test('an existing vote remains visible with its deadline and a recorded status', () => {
  const s = state();
  s.commerce.polls[0].ownVote = 'save';
  const rendered = html(s);
  assert.match(rendered, /data-id="purchase-first"/);
  assert.match(rendered, /Голос учтён/);
  assert.equal((rendered.match(/data-id="purchase-first"/g)||[]).length, 1);
  assert.equal((rendered.match(/data-id="direction-later"/g)||[]).length, 1);
  assert.ok(rendered.indexOf('direction-later') < rendered.indexOf('purchase-first'));
  assert.match(rendered, /datetime="2026-12-05T11:00:00Z"/);
});

test('the campaign clock uses the visible timetable and keeps the opposing command cycle hidden', () => {
  const s=state();
  s.cadence.slots.supply={start:'2026-12-05T04:00:00Z',end:'2026-12-05T16:00:00Z'};
  s.cadence.slots.cis={end:'2026-12-05T12:00:00Z'};
  const rendered=html(s);
  assert.match(rendered, /Волна снабжения/);
  assert.match(rendered, /<progress[^>]*value="50"/);
  assert.match(rendered, /Ход Республики/);
  assert.doesNotMatch(rendered, /Ход КНС/);
});

// Catches recommending an expired or wrong-side ballot from stale client data.
test('expired and foreign questions cannot become the next action', () => {
  const s = state();
  s.commerce.polls[0].side = 'cis';
  s.council.polls[0].end = '2026-12-05T09:00:00Z';
  const [, action] = start.nextAction(s, 'RC', allowed);
  assert.doesNotMatch(action, /direction-later|purchase-first/);
  assert.doesNotMatch(html(s), /data-id="purchase-first"|data-id="direction-later"/);
});

test('regular members cannot inherit commander decisions from a data snapshot', () => {
  const s = state();
  s.access.gameRole = 'RT';
  assert.doesNotMatch(html(s), /data-start-decision=/);
  assert.doesNotMatch(start.nextAction(s, 'RT', allowed)[1], /data-start-decision=/);
});

// Catches showing a waiting ballot or a fictitious mission before activation.
test('scheduled campaigns guide the player to the map instead of voting', () => {
  const s = state();
  s.cadence = { status: 'scheduled', anchor: '2026-12-05T08:00:00Z' };
  const rendered = html(s);
  assert.match(rendered, /Ожидается активация/);
  assert.doesNotMatch(rendered, /data-start-decision=/);
  assert.match(start.nextAction(s, 'RC', allowed)[1], /data-start-jump="map-area"/);
});

test('guest briefing labels the starting scenario without inventing a live phase', () => {
  const rendered = html({ publicHq: { perspective: 'republic' }, access: { canReadCampaign: false } });
  assert.match(rendered, /Стартовая карта/);
  assert.match(rendered, /Гость/);
  assert.doesNotMatch(rendered, /Игра идёт|Ждут моего решения/);
});

test('an unselected public world has a useful empty dossier', () => {
  const rendered = start.publicMap({ publicHq: { focus: 'orto-plutonia' } }, null,
    'list', () => '<ul></ul>', () => '', 'cis', 7);
  assert.match(rendered, /Досье системы/);
  assert.match(rendered, /Выберите одну из 7 систем/);
  assert.match(rendered, /data-act="map-reset"/);
});
