"""CPU speech worker. Only the AWAC adapter owns these pipes and the idle timeout."""
from concurrent.futures import ThreadPoolExecutor
from functools import cache
import io
import os
from pathlib import Path
import re
import struct
import sys
import time

# ONNX owns inference threads. Avoid reserving a second pool in NumPy.
os.environ["OPENBLAS_NUM_THREADS"] = "1"

import numpy as np
import onnxruntime as ort
import soundfile

if sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).parent))
from echo import subtract_echo

assets = Path("D:/AI/Assistant/packages/speech")
options = ort.SessionOptions()
options.intra_op_num_threads = 6
options.inter_op_num_threads = 1


class SpeechSession(ort.InferenceSession):
    def run(self, output_names, input_feed, run_options=None):
        return super().run(output_names, input_feed, run_options or self.phrase)


def load_playback():
    from kokoro_onnx import Kokoro
    session = SpeechSession(str(assets / "kokoro-v1.0.onnx"), options,
                            providers=["CPUExecutionProvider"])
    return session, Kokoro.from_session(session, str(assets / "voices-v1.0.bin"))


@cache
def playback():
    # Start in parallel with recognition on warm-up, but never for transcription alone.
    loader = ThreadPoolExecutor(max_workers=1)
    future = loader.submit(load_playback)
    loader.shutdown(wait=False)
    return future


@cache
def recognizer():
    import sherpa_onnx
    model = assets / "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        *(str(model / name) for name in ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt")),
        num_threads=6, model_type="nemo_transducer", provider="cpu")


@cache
def prepare_playback(engine):
    # Initialize the phonemizer and ONNX buffers once. Discard the synthetic samples.
    engine.create('Ready.', voice='af_heart', speed=1.03)


# Keep synthesized audio only, in memory, at the interruption microphone rate.
reference = np.empty(0, dtype='float32')
last_audio = 0


def level_playback(samples, rate):
    # One gain per phrase. Exclude quiet 20 ms frames so pauses do not affect it.
    width = rate // 50
    frames = np.pad(samples, (0, -len(samples) % width)).reshape(-1, width)
    power = np.mean(frames ** 2, axis=1)
    active = power[power > 1e-5]
    if not active.size:
        return samples
    # Match the voice's normal sentence level (-21 dBFS) without boosting quiet audio.
    gain = min(1.0, 10 ** (-21 / 20) / np.sqrt(active.mean()))
    return samples * gain


def convert(mode, data, phrase):
    global reference, last_audio
    if mode == b'P' or time.monotonic() - last_audio > 16:
        reference = np.empty(0, dtype='float32')
    if mode == b'R':
        recognizer()
        return b'ready'
    if mode in (b'T', b'P', b'I'):
        if mode != b'T':
            samples = np.frombuffer(data, dtype='<i2').astype('float32') / 32768
            rate = 16000 if mode == b'I' else 24000
        else:
            samples, rate = soundfile.read(io.BytesIO(data), dtype='float32')
            if samples.ndim == 2:
                samples = samples.mean(axis=1)
        if mode == b'I' and reference.size:
            samples = subtract_echo(samples, reference)
        # Boost quiet microphones before feature extraction without clipping.
        peak = np.max(np.abs(samples), initial=0)
        if peak == 0:
            return b' '
        if 0.001 < peak < 0.5:
            samples = samples * min(32.0, 0.5 / float(peak))
        if mode == b'P':
            playback()
        stream = recognizer().create_stream()
        stream.accept_waveform(rate, samples)
        recognizer().decode_stream(stream)
        text = re.sub(r'\bOpen Code\b', 'OpenCode', stream.result.text.strip())
        # The English vocabulary still includes Cyrillic characters. Never execute
        # a partial command by removing a misrecognized name or negation.
        if re.search(r'[\u0400-\u052f]', text):
            return b' '
        # An empty pipe frame means failure. Silence is a valid negative detection.
        return text.encode('utf-8') or b' '
    pending = playback()
    if mode in (b'W', b'B'):
        recognizer()
    if mode == b'W':
        # Talk can start recognizing while the playback engine finishes loading.
        return b'ready'
    session, engine = pending.result()
    phrase.add_run_config_entry("memory.enable_memory_arena_shrinkage", "cpu:0")
    session.phrase = phrase
    if mode == b'B':
        prepare_playback(engine)
    if mode in (b'K', b'B'):
        return b'ready'
    text = data.decode("utf-8").strip()
    segments = []
    for item in re.split(r"(?m)^[ \t]*(?:[-*+•]|\d{1,3}[.)])[ \t]+", text):
        if not item.strip():
            continue
        samples, rate = engine.create(item.strip(), voice="af_heart", speed=1.03)
        if segments:
            segments.append(np.zeros(round(rate * 0.32), dtype=samples.dtype))
        segments.append(level_playback(samples, rate))
    samples = np.concatenate(segments) if len(segments) > 1 else segments[0]
    if mode == b'A':
        assert rate == 24000
        reduced = np.interp(np.arange(0, len(samples), 1.5), np.arange(len(samples)), samples)
        reference = np.concatenate((reference, reduced.astype('float32')))[-16 * 16000:].copy()
        last_audio = time.monotonic()
        return (np.clip(samples, -1, 1) * 32767).astype('<i2').tobytes()
    with io.BytesIO() as wav:
        soundfile.write(wav, samples, rate, format="WAV", subtype="PCM_16")
        return wav.getvalue()


def reply(mode, data, phrase):
    try:
        output = convert(mode, data, phrase)
    except Exception:
        output = b''
    sys.stdout.buffer.write(struct.pack('<I', len(output)))
    sys.stdout.buffer.write(output)
    sys.stdout.buffer.flush()


# The router sends one request at a time. Keep the pipe responsive to cancellation
# while ONNX runs, then acknowledge with the usual length-prefixed reply.
with ThreadPoolExecutor(max_workers=1) as worker:
    active = None
    while header := sys.stdin.buffer.read(5):
        mode, size = struct.unpack('<cI', header)
        data = sys.stdin.buffer.read(size)
        if mode == b'X':
            if active is not None:
                active.terminate = True
            continue
        active = ort.RunOptions()
        worker.submit(reply, mode, data, active)
