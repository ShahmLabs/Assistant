import assert from 'node:assert/strict';
import { test } from 'node:test';
import { reader } from './turns.mjs';
import { latest } from './speaker.mjs';

test('speak stable text before completion and never replay its prefix', () => {
  const chunks = [];
  const out = reader(text => chunks.push(text));
  out.update('One, two, three, fo');
  assert.deepEqual(chunks,['One, two, three,']);
  out.update('One, two, three, four, five.');
  out.update('One, two, three, four, five.',true);
  assert.deepEqual(chunks,['One, two, three,','four, five.']);
});

test('keep the next numbered item intact and pause at the break', () => {
  const chunks = [];
  const out = reader((text,pause) => chunks.push([text,pause]));
  out.update('First item.\n2. ');
  out.update('First item.\n2. Second item.',true);
  assert.deepEqual(chunks,[['First item.',false],['2. Second item.',true]]);
});

test('typed chat and Talk never qualify for background playback', () => {
  const question = {id:1, ts:1, role:'user'};
  const answer = {id:1, ts:2, role:'assistant', reason:'stop', content:'[{"type":"text","text":"hello"}]'};
  const db = {prepare:()=>({all:()=>[answer,question]})};
  assert.equal(latest(db,'phone'),undefined);
  question.source = 'realtime_voice';
  assert.equal(latest(db,'phone'),undefined);
  question.source = 'gateway.voice.transcript';
  assert.equal(latest(db,'phone').text,'hello');
});
