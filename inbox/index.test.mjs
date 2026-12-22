import test from 'node:test';
import assert from 'node:assert/strict';
import { review } from './index.mjs';

const gmail = 'https://mail.google.com/';
const account = 'student+inbox@example.invalid';
const open = { profile: 'inbox', action: 'open', url: gmail };
const check = params => review({ params }, account);

test('inbox destinations require the dedicated profile, including bound tabs', () => {
  for (const url of [gmail, 'https://OUTLOOK.live.com/mail/', 'https://web.whatsapp.com./']) {
    assert.equal(check({ action: 'open', url }).block, true);
    assert.equal(check({ action: 'navigate', targetUrl: url, browser: 'tab' }).block, true);
    assert.equal(check({ ...open, profile: 'openclaw', targetUrl: url }).block, true);
  }
  assert.equal(check({ action: 'open', url: 'https://example.org/' }), undefined);
  assert.equal(check({ action: 'open', url: 'https://mail.google.com.example.org/' }), undefined);
});

test('account selection stays on the PC and both URL aliases agree', () => {
  for (const override of [{target:'node'}, {node:'remote'}, {target:'sandbox'}]) {
    const result = check({ ...open, ...override });
    assert.equal(result.block, true);
    assert.equal(result.params, undefined);
  }
  assert.equal(review({params:open}).block, true);
  assert.equal(check({ ...open, targetUrl:'https://web.whatsapp.com/' }).block, true);
  const { params } = check({ ...open, targetUrl:gmail });
  assert.equal(params.target, 'host');
  assert.equal(params.url, params.targetUrl);
  assert.equal(new URL(params.url).searchParams.get('authuser'), account);
  assert.equal(open.url, gmail);
});

test('reading stays local and interactive steps still require one-time approval', () => {
  const params = { profile:'inbox', action:'snapshot' };
  assert.equal(check(params).params.target, 'host');
  for (const kind of ['click','type','press','fill']) {
    const result = check({ ...params, action:'act', request:{kind} });
    assert.equal(result.params.target, 'host');
    assert.deepEqual(result.requireApproval.allowedDecisions, ['allow-once','deny']);
  }
  assert.equal(check({ ...params, action:'act', kind:'evaluate' }).block, true);
  assert.equal(check({ ...open, url:'https://example.org/' }).block, true);
});
