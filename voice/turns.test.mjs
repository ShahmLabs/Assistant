import assert from 'node:assert/strict';
import { test } from 'node:test';
import { reader, shortVoiceRequest, localClock, stopCommand } from './turns.mjs';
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

test('only self-contained voice prompts shed history and preserve the gateway tool contract', () => {
  const payload = {messages:[{role:'system'},{role:'user'}],tools:[{}],think:true};
  for (const content of ['What time is it?', 'List the months in order.', 'Count to twenty', 'Explain photosynthesis', 'List the first 20 chemical elements']) {
    const short = shortVoiceRequest({content},payload);
    assert.equal(short.tools,payload.tools);
    assert.equal(short.think,false);
    assert.equal(short.messages.length,2);
  }
  for (const content of ['What time is it in London?', 'Count to ten and open Outlook', 'Do it again', 'What is my calendar today?', 'Explain this', 'What is the weather?', 'List 3 files']) {
    assert.equal(shortVoiceRequest({content},payload),undefined);
  }
  assert.equal(payload.tools.length,1);
});

test('only explicit stop commands interrupt playback', () => {
  for (const text of ['Stop.', 'Please cancel!', 'Stop talking', 'Pause please']) assert.ok(stopCommand.test(text));
  for (const text of ['', 'Asia', 'a bus stop', 'do not stop', 'I need to cancel it']) assert.ok(!stopCommand.test(text));
  assert.ok(localClock('What time is it?'));
  assert.equal(localClock('What time is it in Tokyo?'),undefined);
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
