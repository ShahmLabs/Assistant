import { randomUUID } from 'node:crypto';
import { setTimeout as wait } from 'node:timers/promises';

const format = { encoding: 'pcm16', sampleRateHz: 24000, channels: 1 };
const ready = () => !!process.env.AWAC_ASSISTANT_KEY;

async function speech(mode, body, signal) {
  const response = await fetch('http://127.0.0.1:18791/v1/speech/' + mode, {
    method: 'POST', body, signal: AbortSignal.any([signal, AbortSignal.timeout(65000)]),
    headers: { Authorization: 'Bearer ' + process.env.AWAC_ASSISTANT_KEY },
  });
  if (!response.ok) throw new Error('Local speech unavailable');
  return mode === 'listen' ? (await response.text()).trim() : Buffer.from(await response.arrayBuffer());
}

// Generate the next phrase while the current one plays.
function phrases(text) {
  const parts = [];
  while (text.length > 68) {
    const limit = parts.length ? 78 : 62;
    if (text.length <= limit) break;
    const prefix = text.slice(0, limit);
    const end = prefix.search(/(?<=[.!?])\s/);
    const cut = end >= 34 ? end : prefix.lastIndexOf(' ');
    if (cut < 1) break;
    parts.push(text.slice(0, cut));
    text = text.slice(cut).trimStart();
  }
  parts.push(text);
  return parts;
}

export function createBridge(req) {
  let connected = false;
  let turn;
  let speaking = false;
  let noise = 100, started = 0;
  const lifetime = new AbortController();
  function interrupt() {
    if (!speaking) return;
    speaking = false;
    turn.abort();
    turn = undefined;
    req.onClearAudio('barge-in');
  }
  let frames = [], voiced = 0, silence = 0, total = 0;
  function reset() {
    frames = [];
    voiced = silence = total = 0;
  }
  async function respond(input) {
    if (turn || !connected) return;
    const current = turn = new AbortController();
    const signal = current.signal;
    const responseId = randomUUID();
    try {
      const prompt = typeof input === 'string' ? input : await speech('listen', input, signal);
      if (!prompt || signal.aborted) return;
      req.onTranscript?.('user', prompt, true);
      req.onEvent?.({ direction: 'server', type: 'response.created', responseId });
      const { text } = await req.runAgentConsult({ prompt, signal });
      signal.throwIfAborted();
      if (text) {
        req.onTranscript?.('assistant', text, true);
        const parts = phrases(text.slice(0, 1600));
        let next = speech('audio', parts[0], signal);
        let deadline = 0;
        for (const [index] of parts.entries()) {
          const audio = await next;
          signal.throwIfAborted();
          if (index + 1 < parts.length) {
            next = speech('audio', parts[index + 1], signal);
            next.catch(() => {}); // Cancellation may happen before the next await.
          }
          if (!speaking) {
            speaking = true;
            started = performance.now();
            deadline = started;
          }
          // 240 ms of jitter headroom. Pace against elapsed time, not timer count.
          deadline = Math.max(deadline, performance.now());
          for (let i = 0; i < audio.length; i += 2400) {
            const chunk = audio.subarray(i, i + 2400);
            req.onAudio(chunk, { itemId: responseId });
            deadline += chunk.length / 48;
            const delay = deadline - performance.now() - 240;
            if (delay > 0) await wait(delay, undefined, { signal });
          }
        }
        await wait(Math.max(0, deadline - performance.now()), undefined, { signal });
        speaking = false;
      }
      req.onResponseDone?.({ status: 'completed', responseId });
    } catch {
      if (signal.aborted && connected) req.onResponseDone?.({ status: 'cancelled', responseId, reason: 'barge-in' });
      if (!signal.aborted) req.onResponseDone?.({ status: 'failed', responseId, message: 'Local voice turn failed. Please try again.' });
    } finally {
      if (turn === current) {
        speaking = false;
        turn = undefined;
        reset();
      }
    }
  }
  return {
    async connect() {
      if (typeof req.runAgentConsult !== 'function') throw new Error('AWAC Talk requires the gateway agent-consult brain');
      if (req.audioFormat && req.audioFormat.encoding !== 'pcm16') throw new Error('AWAC Talk requires PCM16');
      connected = true;
      void speech('warm', '1', lifetime.signal).catch(() => {});
      req.onReady?.();
    },
    isConnected: () => connected,
    handlesInputAudioBargeIn: true,
    handleBargeIn(options) {
      if (options?.force) interrupt();
    },
    sendUserMessage: text => void respond(text),
    sendAudio(audio) {
      if (!connected || (turn && !speaking) || audio.length < 2) return;
      // Evaluate at most 20 ms at a time, regardless of network packet size.
      for (let i = 0; i < audio.length; i += 960) {
        const frame = audio.subarray(i, i + 960);
        let energy = 0;
        for (let j = 0; j + 1 < frame.length; j += 2) energy += frame.readInt16LE(j) ** 2;
        const rms = Math.sqrt(energy * 2 / frame.length);
        if (!speaking && !voiced && rms < 900) noise += 0.05 * (rms - noise);
        const loud = speaking
          ? performance.now() - started >= 320 && rms > Math.max(1100, noise * 4)
          : rms > Math.max(320, noise * 2.5);
        frames.push(Buffer.from(frame));
        total += frame.length;
        if (loud) {
          voiced += frame.length;
          silence = 0;
          if (speaking && voiced >= 480 * 48) interrupt();
        } else {
          silence += frame.length;
          if (speaking && silence >= 100 * 48) voiced = 0;
        }
        if (!voiced) {
          while (total > 12000 && frames.length > 1) total -= frames.shift().length;
        } else if (silence >= 640 * 48 || total >= 1440000) {
          if (!speaking && voiced >= 7680) void respond(Buffer.concat(frames));
          reset();
          if (turn && !speaking) return;
        }
      }
    },
    close() {
      connected = false;
      lifetime.abort();
      speaking = false;
      turn?.abort();
      reset();
      req.onClose?.('completed');
    },
    setMediaTimestamp() {},
    acknowledgeMark() {},
    submitToolResult() {},
  };
}

export default {
  id: 'awac-voice',
  name: 'AWAC Local Talk',
  register(api) {
    api.registerRealtimeVoiceProvider({
      id: 'awac-voice', label: 'AWAC Local Talk', defaultModel: 'assistant', models: ['assistant'],
      capabilities: { transports: ['gateway-relay'], inputAudioFormats: [format], outputAudioFormats: [format],
        supportsBargeIn: true, handlesInputAudioBargeIn: true },
      resolveConfigAsync: async () => ({}), isConfigured: ready, isConfiguredAsync: async () => ready(),
      createBridge,
    });
  },
};
