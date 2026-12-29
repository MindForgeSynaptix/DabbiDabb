"""Rozbor nahrávky hlasu: kvalita, výška, pauzy a výběr ukázek pro klonování."""

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from dabbidabb import audio

STEP = 0.02
STYLES = {"neutral": "vyrovnaný", "lively": "živý", "calm": "klidný", "strong": "důrazný"}


@dataclass
class Reference:
    style: str
    start_s: float
    seconds: float
    pitch_hz: int
    pitch_spread: float  # půltóny
    level_db: float


def typical_pitch(x: np.ndarray, sr: int) -> float:
    """Střední výška znělých míst v Hz, 0 když žádná nejsou."""
    p = _pitch(x, sr)
    return float(np.median(p[p > 0])) if (p > 0).sum() > 4 else 0.0


def _pitch(x: np.ndarray, sr: int) -> np.ndarray:
    """Výška hlasu každých 20 ms (0 = neznělé), autokorelací na signálu převedeném na ~11 kHz."""
    d = max(1, sr // 11025)
    y = x[: len(x) // d * d].reshape(-1, d).mean(1)
    fs = sr / d
    size, hop = int(0.05 * fs), int(STEP * fs)
    count = (len(y) - size) // hop + 1
    if count <= 0:
        return np.zeros(0)
    win = np.hanning(size)
    nfft = int(2 ** np.ceil(np.log2(2 * size)))
    norm = np.fft.irfft(np.abs(np.fft.rfft(win, nfft)) ** 2)
    lo, hi = int(fs / 380), int(fs / 60)
    norm = norm[: hi + 1] / norm[0]
    out = np.zeros(count)
    for a in range(0, count, 4000):  # po dávkách kvůli paměti
        idx = np.arange(a, min(a + 4000, count))[:, None] * hop + np.arange(size)
        f = y[idx]
        level = np.sqrt((f**2).mean(1))
        f = (f - f.mean(1, keepdims=True)) * win
        ac = np.fft.irfft(np.abs(np.fft.rfft(f, nfft, axis=1)) ** 2, axis=1)[:, : hi + 1]
        ac = ac / (ac[:, :1] + 1e-12) / norm
        best = lo + ac[:, lo:hi].argmax(1)
        ok = (ac[np.arange(len(best)), best] > 0.55) & (level > 0.01)
        out[a : a + len(best)] = np.where(ok, fs / best, 0)
    return out


def _runs(mask: np.ndarray) -> list[tuple[int, int, bool]]:
    edges = np.flatnonzero(np.diff(mask.astype(np.int8))) + 1
    bounds = [0, *edges.tolist(), len(mask)]
    return [(a, b, bool(mask[a])) for a, b in zip(bounds[:-1], bounds[1:], strict=True) if b > a]


def _spectrum(x: np.ndarray, sr: int, db: np.ndarray, level: float) -> tuple[np.ndarray, np.ndarray]:
    n = 4096
    starts = np.arange(0, len(x) - n, n * 2)
    frame = np.minimum((starts / (sr * STEP)).astype(int), len(db) - 1)
    starts = starts[db[frame] > level - 12][:4000]
    if not len(starts):
        return np.fft.rfftfreq(n, 1 / sr), np.zeros(n // 2 + 1)
    power = sum(np.abs(np.fft.rfft(x[s : s + n] * np.hanning(n))) ** 2 for s in starts) / len(starts)
    return np.fft.rfftfreq(n, 1 / sr), power


def _references(db: np.ndarray, pitch: np.ndarray, peaks: np.ndarray, speech: np.ndarray, level: float) -> list[Reference]:
    """Ukázky 8–20 s, které začínají i končí v pauze, nejsou přebuzené a nemají dlouhé ticho uvnitř."""
    phrases = [(a, b) for a, b, on in _runs(speech) if on]
    joined: list[tuple[int, int]] = []
    for a, b in phrases:  # mezery pod 0,25 s patří do věty
        if joined and (a - joined[-1][1]) * STEP < 0.25:
            joined[-1] = (joined[-1][0], b)
        else:
            joined.append((a, b))
    found: list[Reference] = []
    for i, (a, _) in enumerate(joined):
        for j in range(i, len(joined)):
            b = joined[j][1]
            seconds = (b - a) * STEP
            if seconds > 20 or (j > i and (joined[j][0] - joined[j - 1][1]) * STEP > 1.2):
                break
            if seconds < 8 or peaks[a:b].max() > 0.985:
                continue
            f = pitch[a:b]
            f = f[f > 0]
            if len(f) < 100:
                continue
            on = db[a:b][speech[a:b]]
            spread = float(np.std(12 * np.log2(f / np.median(f))))
            found.append(Reference("", a * STEP, seconds, round(float(np.median(f))), round(spread, 1),
                                   round(float(10 * np.log10((10 ** (on / 10)).mean())), 1)))  # fmt: skip
    if not found:
        return []
    loud = np.array([r.level_db for r in found])
    spread = np.array([r.pitch_spread for r in found])

    def z(v: np.ndarray) -> np.ndarray:
        return (v - np.median(v)) / (v.std() + 1e-6)

    length = -np.abs(np.array([r.seconds for r in found]) - 14) / 20  # nejlíp kolem 14 s
    score = {
        "neutral": -np.abs(z(loud)) - np.abs(z(spread)) + length,
        "lively": z(spread).clip(max=2) - 0.5 * np.abs(z(loud)) + length,
        "strong": z(loud) + 0.3 * z(spread).clip(max=2) + length,
        "calm": -z(loud).clip(min=-2) - 0.5 * z(spread) + length,
    }
    picked: list[Reference] = []
    for style, s in score.items():
        for k in np.argsort(-s):
            r = found[k]
            if all(r.start_s + r.seconds <= p.start_s or r.start_s >= p.start_s + p.seconds for p in picked):
                picked.append(Reference(style, round(max(0, r.start_s - 0.05), 2), round(r.seconds + 0.1, 2),
                                        r.pitch_hz, r.pitch_spread, r.level_db))  # fmt: skip
                break
    return picked


def analyze(path: Path) -> dict:
    x, sr = audio.load(path)
    if len(x) < sr * 3:
        return {"file": str(path), "seconds": round(len(x) / sr, 1), "verdict": "nepoužitelná",
                "findings": ["Nahrávka je kratší než 3 sekundy."], "references": []}  # fmt: skip
    n = int(sr * STEP)
    db = audio.frames_db(x, sr, STEP)
    m = len(db)
    peaks = np.abs(x[: m * n].reshape(m, n)).max(1)
    level = audio.rms_db(x, sr)
    speech = db > level - 24
    pitch = _pitch(x, sr)[:m]
    pitch = np.pad(pitch, (0, m - len(pitch)))
    voiced = pitch[(pitch > 0) & speech]
    pauses = np.array([(b - a) * STEP for a, b, on in _runs(speech) if not on])
    digital = float((db < -120).mean())
    noise = float(np.percentile(db[db > -120], 5))  # nejtišší místa, která nejsou uměle vymazaná
    freq, power = _spectrum(x, sr, db, level)
    body = 10 * np.log10(power[(freq > 200) & (freq < 3000)].mean() + 1e-20)
    bands = [(f, 10 * np.log10(power[(freq >= f) & (freq < f + 1000)].mean() + 1e-20) - body)
             for f in range(3000, int(sr / 2) - 900, 1000)]  # fmt: skip
    bandwidth = max([f + 1000 for f, v in bands if v > -50] or [3000])
    clipped = int((np.abs(x) >= 0.999).sum())
    near = float((peaks > 0.891).mean())
    loud = audio.loudness(path)
    total, talk = len(x) / sr, float(speech.sum() * STEP)

    findings, bad = [], 0
    if talk < 20:
        findings.append("Málo řeči: na rychlou kopii je potřeba aspoň 20 s, lépe minuta.")
        bad += 1
    if talk < 600:
        findings.append(f"Na natrénování převodníku RVC je řeči málo ({talk / 60:.1f} min), cíl je 10 minut a víc.")
    if sr < 24000 or bandwidth < 8000:
        findings.append(f"Chybí výšky (zvuk končí kolem {bandwidth / 1000:.0f} kHz), hlas bude tlumený.")
        bad += 1
    if clipped > total * 5 or loud["peak_db"] > 1:
        findings.append(f"Přebuzení: {clipped} vzorků na maximu. Nahraj znovu tišeji, opravit se to nedá.")
        bad += 1
    elif near > 0.02:
        findings.append(f"Nahrávka je velmi hlasitá (špičky {loud['peak_db']:+.1f} dBTP), příště nech rezervu −6 dB.")
    if level - noise < 35:
        findings.append(f"Šum je jen {level - noise:.0f} dB pod hlasem. Nejdřív nahrávku vyčisti.")
        bad += 1
    if digital > 0.02:
        findings.append(f"{digital * 100:.0f} % nahrávky je úplné ticho: nějaký program už šum odřezal. Nečisti ji znovu.")
    if len(voiced) and np.std(12 * np.log2(voiced / np.median(voiced))) < 2:
        findings.append("Hlas je jednotvárný, klon bude taky. Přidej živější čtení nebo přímou řeč.")
    refs = _references(db, pitch, peaks, speech, level)
    if not refs:
        findings.append("Nenašel jsem souvislou ukázku 8–20 s bez přebuzení a dlouhých pauz.")
        bad += 1
    return {
        "file": str(path),
        "seconds": round(total, 1),
        "speech_seconds": round(talk, 1),
        "sample_rate": sr,
        "loudness_lufs": loud["lufs"],
        "loudness_range_lu": loud["range_lu"],
        "true_peak_db": loud["peak_db"],
        "clipped_samples": clipped,
        "near_peak_percent": round(near * 100, 1),
        "noise_db": round(noise, 1),
        "digital_silence_percent": round(digital * 100, 1),
        "bandwidth_hz": bandwidth,
        "pitch_median_hz": round(float(np.median(voiced))) if len(voiced) else None,
        "pitch_range_hz": [round(float(v)) for v in np.percentile(voiced, [5, 95])] if len(voiced) else None,
        "pitch_spread_semitones": round(float(np.std(12 * np.log2(voiced / np.median(voiced)))), 1) if len(voiced) else None,
        "pauses": {"0.25-0.6 s": int(((pauses >= 0.25) & (pauses < 0.6)).sum()),
                   "0.6-1.2 s": int(((pauses >= 0.6) & (pauses < 1.2)).sum()),
                   "1.2 s+": int((pauses >= 1.2).sum())},
        "verdict": ["dobrá", "použitelná s výhradami"][bad] if bad < 2 else "špatná",
        "findings": findings,
        "references": [asdict(r) for r in refs],
    }  # fmt: skip


def cut_dataset(path: Path, target: Path, low: float = 3.0, high: float = 12.0) -> dict:
    """Rozřeže nahrávku v pauzách na kusy 3–12 s pro trénink RVC v Appliu."""
    x, sr = audio.load(path)
    db = audio.frames_db(x, sr, STEP)
    n = int(sr * STEP)
    speech = db > audio.rms_db(x, sr) - 24
    parts: list[list[int]] = []
    for a, b, on in _runs(speech):
        if not on:
            continue
        if parts and (a - parts[-1][1]) * STEP < 0.35 and (b - parts[-1][0]) * STEP <= high:
            parts[-1][1] = b
        elif parts and (parts[-1][1] - parts[-1][0]) * STEP < low and (b - parts[-1][0]) * STEP <= high and (
            a - parts[-1][1]) * STEP < 1.0:  # fmt: skip
            parts[-1][1] = b
        else:
            parts.append([a, b])
    target.mkdir(parents=True, exist_ok=True)
    count, seconds = 0, 0.0
    for a, b in parts:
        if (b - a) * STEP < 1.0:
            continue
        piece = audio.trim(x[a * n : b * n], sr, margin=0.1)
        count += 1
        seconds += len(piece) / sr
        audio.save(target / f"{count:04d}.wav", piece, sr)
    return {"folder": str(target), "files": count, "seconds": round(seconds, 1)}
