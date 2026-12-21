"""One CPU-only Kokoro synthesis job owned by the AWAC adapter."""
import io
from pathlib import Path
import sys

import onnxruntime as ort
import soundfile
from kokoro_onnx import Kokoro

assets = Path("D:/AI/Assistant/packages/speech")
options = ort.SessionOptions()
options.intra_op_num_threads = 4
options.inter_op_num_threads = 1
session = ort.InferenceSession(str(assets / "kokoro-v1.0.onnx"), options,
                               providers=["CPUExecutionProvider"])
engine = Kokoro.from_session(session, str(assets / "voices-v1.0.bin"))
text = sys.stdin.buffer.read().decode("utf-8").strip()
samples, rate = engine.create(text, voice="af_heart", speed=1.03)
with io.BytesIO() as wav:
    soundfile.write(wav, samples, rate, format="WAV", subtype="PCM_16")
    sys.stdout.buffer.write(wav.getvalue())
