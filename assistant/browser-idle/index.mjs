import { writeFileSync } from 'node:fs';
import { join } from 'node:path';

export default {
  id: 'browser-idle',
  name: 'Browser idle cleanup',
  register(api) {
    const state = process.env.OPENCLAW_STATE_DIR;
    if (!state) return;
    const touch = ({ params }) => {
      const profile = String(params.profile ?? 'openclaw').trim().toLowerCase();
      if (profile === 'openclaw' && !['status', 'stop'].includes(params.action)) {
        writeFileSync(join(state, 'openclaw.activity'), '');
      }
    };
    for (const hook of ['before_tool_call', 'after_tool_call']) {
      api.on(hook, touch, { matcher: ['browser'] });
    }
  },
};
