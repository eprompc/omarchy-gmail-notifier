const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');

const source = fs.readFileSync('FerdiumServices.js', 'utf8').replace(/^\.pragma library\s*/, '');
const scripts = vm.createContext({});
vm.runInContext(source, scripts);

const personal = '1d1d4ba7-ab73-4ef5-9d15-a15e3431a931';
const work = '314f7a42-3f8f-4ef2-a7df-4353cde07b89';
const savedOnly = 'ad7e2497-08c5-43a8-b2a2-f58504228541';
const normalize = value => JSON.parse(JSON.stringify(value));

test('recognizable names survive merges and previously configured IDs show linked accounts', () => {
  const choices = scripts.choices(
    [{id: personal, label: 'Gmail'}, {id: work, label: 'Work'}],
    [{id: personal, label: 'Personal'}],
    [{id: personal, active: true}, {id: work, active: false}],
    [
      {email: 'saved@example.invalid', open_destination: {app: 'ferdium', id: savedOnly}},
      {email: 'work@example.invalid', open_destination: {app: 'ferdium', id: work}},
    ],
  );
  assert.deepEqual(normalize(choices), [
    {id: personal, label: 'Personal', isGmail: true, wasActive: true, linkedAccounts: []},
    {id: work, label: 'Work', isGmail: true, wasActive: false, linkedAccounts: ['work@example.invalid']},
    {id: savedOnly, label: '', isGmail: false, wasActive: false, linkedAccounts: ['saved@example.invalid'], number: 1},
  ]);
});

test('same names and opaque names have distinguishable entries without a guessed Gmail identity', () => {
  const ids = [personal, work, savedOnly];
  const models = [
    [{id: personal, label: 'Gmail'}, {id: work, label: '15da21b1'}, {id: savedOnly, label: savedOnly}],
    [{id: personal, label: 'Office'}, {id: work, label: 'office'}, {id: savedOnly, label: 'Home'}],
  ];
  for (const entries of models) {
    const choices = normalize(scripts.choices(entries, [], [], []));
    assert.deepEqual(choices.map(row => row.id), ids);
    assert.deepEqual(choices.map(row => row.linkedAccounts), [[], [], []]);
    assert.deepEqual(choices.slice(0, 2).map(row => row.number), [1, 2]);
  }
  assert.equal(scripts.meaningfulName('Office'), 'Office');
  assert.equal(scripts.meaningfulName('937048'), '');
});
