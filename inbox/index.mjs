import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const gmailHome = 'https://mail.google.com/';
const homePages = new Set([
  'https://outlook.live.com/mail/',
  gmailHome,
  'https://web.whatsapp.com/',
]);
const inboxHosts = new Set([...homePages].map(url => new URL(url).hostname));
const readActions = new Set(['status', 'start', 'stop', 'tabs', 'focus', 'snapshot', 'text', 'screenshot', 'close']);

export function review({ params }, account) {
  const profile = String(params.profile ?? '').trim().toLowerCase();
  const action = String(params.action ?? '').trim().toLowerCase();
  const navigating = action === 'open' || action === 'navigate';
  if (profile !== 'inbox') {
    if (navigating && [params.targetUrl, params.url].some(value =>
      typeof value === 'string' && inboxHosts.has(URL.parse(value)?.hostname.replace(/\.$/, '')))) {
      return { block: true, blockReason: 'Use the inbox profile on the PC for this service.' };
    }
    if (!params.browser) return;
  }
  if (profile === 'inbox' && (params.node || (params.target && params.target !== 'host'))) {
    return { block: true, blockReason: 'The inbox profile is available only on the PC.' };
  }
  if (params.targetUrl != null && params.url != null && params.targetUrl !== params.url) {
    return { block: true, blockReason: 'Use one inbox destination.' };
  }
  const local = profile === 'inbox' ? { params: { ...params, target: 'host' } } : {};
  if (readActions.has(action)) return local;
  if (navigating) {
    const target = params.targetUrl ?? params.url;
    if (target === gmailHome && profile === 'inbox') {
      if (!account) return { block: true, blockReason: 'Configure the Gmail account first.' };
      const url = new URL('mail/', gmailHome);
      url.searchParams.set('authuser', account);
      if (params.url != null) local.params.url = url.href;
      if (params.targetUrl != null) local.params.targetUrl = url.href;
    }
    if (homePages.has(target)) return local;
  }
  if (action !== 'act') {
    return { block: true, blockReason: 'Use an inbox home page and the visible browser controls.' };
  }
  const request = params.request ?? params;
  const kind = String(request.kind ?? '').toLowerCase();
  if (!['click', 'type', 'press', 'fill', 'select', 'scroll', 'hover'].includes(kind)) {
    return { block: true, blockReason: 'Use one visible inbox interaction at a time.' };
  }
  return {
    ...local,
    requireApproval: {
      title: 'Review inbox action',
      description: 'Allow one browser ' + kind + '? This could send a message. Check the target and draft in chat first.',
      severity: 'warning',
      allowedDecisions: ['allow-once', 'deny'],
      timeoutMs: 90000,
    },
  };
}

export default {
  id: 'inbox-review',
  name: 'Inbox review',
  register(api) {
    let account;
    const state = process.env.OPENCLAW_STATE_DIR;
    try {
      if (state) account = readFileSync(join(state, 'gmail-account.txt'), 'utf8').trim();
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
    }
    const touch = ({ params }) => {
      const profile = String(params.profile ?? 'openclaw').trim().toLowerCase();
      if (state && ['inbox', 'openclaw'].includes(profile) && !['status', 'stop'].includes(params.action)) {
        writeFileSync(join(state, profile + '.activity'), '');
      }
    };
    api.on('before_tool_call', event => {
      const decision = review(event, account);
      if (!decision?.block) touch(event);
      return decision;
    }, { matcher: ['browser'], priority: 50 });
    api.on('after_tool_call', touch, { matcher: ['browser'] });
  },
};
