import { spawn } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { existsSync } from 'node:fs';
import { mkdtemp, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';

const speech = 'D:/Projects/Assistant/speech.ps1';
const pwsh = 'C:/Program Files/PowerShell/7/pwsh.exe';
const ffmpeg = join(process.env.LOCALAPPDATA, 'Microsoft/WinGet/Links/ffmpeg.exe');
const format = { encoding: 'pcm16', sampleRateHz: 24000, channels: 1 };
const ready = () => [speech, pwsh, ffmpeg].every(existsSync);

function pipe(program, args, input, signal) {
  return new Promise((resolve, reject) => {
    const child = spawn(program, args, { windowsHide: true, signal, timeout: 60000,
      stdio: ['pipe', 'pipe', 'ignore'] });
    const data = [];
    child.stdout.on('data', chunk => data.push(chunk));
    child.once('error', reject);
    child.stdin.on('error', reject);
    child.once('close', code => code === 0 ? resolve(Buffer.concat(data)) : reject(new Error('Local speech conversion failed')));
    child.stdin.end(input);
  });
}

async function convert(mode, input, signal) {
  const folder = await mkdtemp('D:/AI/Assistant/state/tmp/voice-');
  const wav = join(folder, 'turn.wav');
  const command = ['-NoProfile', '-NonInteractive', '-File', speech, mode, wav];
  const pcm = ['-f', 's16le', '-ar', '24000', '-ac', '1'];
  try {
    if (mode === 'Transcribe') {
      await pipe(ffmpeg, ['-v', 'error', ...pcm, '-i', 'pipe:0', wav], input, signal);
      return (await pipe(pwsh, command, null, signal)).toString('utf8').trim();
    }
    await pipe(pwsh, command, input, signal);
    return await pipe(ffmpeg, ['-v', 'error', '-i', wav, ...pcm, 'pipe:1'], null, signal);
  } finally {
    await rm(folder, { recursive: true, force: true });
  }
}

export function createBridge(req) {
  let connected = false;
  let turn;
  let speaking = false;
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
      const prompt = typeof input === 'string' ? input : await convert('Transcribe', input, signal);
      if (!prompt || signal.aborted) return;
      req.onTranscript?.('user', prompt, true);
      req.onEvent?.({ direction: 'server', type: 'response.created', responseId });
      const { text } = await req.runAgentConsult({ prompt, signal });
      signal.throwIfAborted();
      if (text) {
        req.onTranscript?.('assistant', text, true);
        const audio = await convert('Speak', text.slice(0, 1600), signal);
        signal.throwIfAborted();
        speaking = true;
        for (let i = 0; i < audio.length; i += 2400) {
          const chunk = audio.subarray(i, i + 2400);
          req.onAudio(chunk, { itemId: responseId });
          await wait(chunk.length / 48, undefined, { signal });
        }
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
      req.onReady?.();
    },
    isConnected: () => connected,
    handlesInputAudioBargeIn: true,
    handleBargeIn: interrupt,
    sendUserMessage: text => void respond(text),
    sendAudio(audio) {
      if (!connected || (turn && !speaking) || audio.length < 2) return;
      let energy = 0;
      for (let i = 0; i + 1 < audio.length; i += 2) energy += audio.readInt16LE(i) ** 2;
      const loud = energy * 2 > audio.length * 380 ** 2;
      frames.push(Buffer.from(audio));
      total += audio.length;
      if (loud) {
        voiced += audio.length;
        silence = 0;
        if (speaking && voiced >= 8640) interrupt();
      } else {
        silence += audio.length;
        if (speaking && silence >= 4800) voiced = 0;
      }
      // 48 bytes per ms. Keep a short lead-in and allow one bounded utterance.
      if (!voiced) {
        while (total > 12000 && frames.length > 1) total -= frames.shift().length;
      } else if (silence >= 57600 || total >= 1440000) {
        if (voiced >= 7680) void respond(Buffer.concat(frames));
        reset();
      }
    },
    close() {
      connected = false;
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
