"""Náhrada za audiocpp_server: stejné adresy a tvary odpovědí podle dokumentace, místo řeči pípání.

Každý text dostane vlastní tón, podle kterého ho „přepis“ zase pozná. Barvu hlasu zastupuje tón 3 kHz.
"""

import base64
import io
import json
import re
import sys
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

SR = 24000
config = json.loads(Path(sys.argv[sys.argv.index("--config") + 1]).read_text(encoding="utf-8"))
models = {m["id"]: m for m in config["models"]}
texts: dict[int, str] = {}  # tón → text
calls = Path(sys.argv[sys.argv.index("--config") + 1]).with_name("calls.jsonl")


def read(path):
    with wave.open(path, "rb") as w:
        assert w.getsampwidth() == 2, "jen 16 bitů"
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        return x.reshape(-1, w.getnchannels()).mean(1), w.getframerate()


def b64wav(x, sr=SR):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return base64.b64encode(buf.getvalue()).decode()


def level(x, sr, hz):
    t = np.arange(len(x)) / sr
    return abs(np.mean(x * np.exp(-2j * np.pi * hz * t))) * 2


def tone(x, sr):
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 17))
    freq = np.fft.rfftfreq(1 << 17, 1 / sr)
    spec[(freq < 280) | (freq > 2500)] = 0
    return freq[spec.argmax()], spec.max() / len(x)


def handle(model, req):
    family, options = model["family"], req.get("options", {})
    if family in ("moss_tts_local", "omnivoice", "higgs_audio_tts"):
        assert Path(req["voice_ref"]).is_file()
        if family == "moss_tts_local":
            assert req["language"] == "Czech", "MOSS chce celé jméno jazyka"
        text = req["text"]
        broken = "ROZBITY" in text and options["seed"] < 2000 or options["seed"] % 1000 == 0
        hz = 300 + 20 * len(texts)
        texts[hz] = "úplně jiná věta" if broken else re.sub(r"\[[^\]]*\]|<\|[^|]*\|>", "", text)  # značky se nevyslovují
        t = np.arange(int(max(0.5, len(text) / 14) * SR)) / SR
        x = 0.3 * np.sin(2 * np.pi * hz * t) + 0.02 * np.sin(2 * np.pi * 3000 * t)
        return {"audio": b64wav(np.pad(x, 9000)), "sample_rate": SR, "channels": 1}
    x, sr = read(req["audio"])
    if family == "rvc":
        assert Path(options["voice_model_path"]).is_file()
        t = np.arange(len(x)) / sr
        return {"audio": b64wav(x * 0.9 + 0.1 * np.sin(2 * np.pi * 3000 * t), sr), "sample_rate": sr, "channels": 1}
    if family == "mossformer2":
        assert sr == 48000
        return {"audio": b64wav(x, sr), "sample_rate": sr, "channels": 1}
    if family == "seed_vc":
        assert Path(req["voice_ref"]).is_file() and req["task_route"] == "v2_vc"
        return {"audio": b64wav(x, sr), "sample_rate": sr, "channels": 1}
    if family == "wespeaker":
        assert sr == 16000 and 0.125 <= len(x) / sr <= 30.01
        v = np.array([1.0, 4 * level(x, sr, 3000) / (np.sqrt((x**2).mean()) + 1e-6)], dtype="<f4")
        payload = base64.b64encode((v / np.linalg.norm(v)).astype("<f4").tobytes()).decode()
        return {"artifacts": [{"id": "speaker_embedding", "kind": "speaker_embedding", "payload": payload, "meta": {}}]}
    if family == "parakeet_tdt":
        assert sr == 16000 and "language" not in req
        hz, _ = tone(x, sr)
        near = min(texts, key=lambda k: abs(k - hz), default=None)
        if near is not None and abs(near - hz) < 8:
            return {"text": texts[near]}
        words = "Good morning everyone. How are you today? I am fine.".split()
        return {"text": " ".join(words), 
                "words": [{"word": w, "start_sample": int((0.5 + i * 0.5) * 16000), "end_sample": int((0.9 + i * 0.5) * 16000),
                           "confidence": 0} for i, w in enumerate(words)]}  # fmt: skip
    if family == "nemotron_3_diar":
        turns = [("speaker_0", 0, 3.9), ("speaker_1", 3.9, 6)]
        return {"sample_rate": 16000, "speaker_turns": [
            {"speaker_id": who, "start_sample": int(a * 16000), "end_sample": int(b * 16000), "confidence": 1.0}
            for who, a, b in turns]}  # fmt: skip
    if family == "dbs":
        assert sr == 44100
        return {"named_audio_outputs": [{"id": n, "audio": b64wav(x * g, sr)} for n, g in
                                        (("music", 0.1), ("sfx", 0.05), ("speech", 0.8))]}  # fmt: skip
    raise AssertionError(f"neznámý model {family}")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, code, data):
        raw = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.reply(200, {"status": "ok", "models": len(models)})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with calls.open("a", encoding="utf-8") as f:
            f.write(json.dumps(body, ensure_ascii=False) + "\n")
        try:
            assert self.path == "/v1/tasks/run"
            self.reply(200, handle(models[body["model"]], body["request"]) | {"timing": None})
        except (AssertionError, KeyError) as e:
            self.reply(400, {"error": {"message": f"{type(e).__name__}: {e}", "type": "invalid_request_error"}})


ThreadingHTTPServer((config["host"], config["port"]), Handler).serve_forever()
