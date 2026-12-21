const homePages = new Set([
  'https://outlook.live.com/mail/',
  'https://mail.google.com/',
  'https://web.whatsapp.com/',
]);
const readActions = new Set(['status', 'start', 'stop', 'tabs', 'focus', 'snapshot', 'text', 'screenshot', 'close']);

export function review({ params }) {
  const profile = String(params.profile ?? '').trim().toLowerCase();
  if (profile !== 'inbox' && !params.browser) return;
  const action = String(params.action ?? '').trim().toLowerCase();
  if (readActions.has(action)) return;
  if (['open', 'navigate'].includes(action) && homePages.has(params.targetUrl ?? params.url)) return;
  if (action !== 'act') {
    return { block: true, blockReason: 'Use an inbox home page and the visible browser controls.' };
  }
  const request = params.request ?? params;
  const kind = String(request.kind ?? '').toLowerCase();
  if (!['click', 'type', 'press', 'fill', 'select', 'scroll', 'hover'].includes(kind)) {
    return { block: true, blockReason: 'Use one visible inbox interaction at a time.' };
  }
  return {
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
    api.on('before_tool_call', review, { matcher: ['browser'], priority: 50 });
  },
};
