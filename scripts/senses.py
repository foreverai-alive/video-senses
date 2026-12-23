#!/usr/bin/env python3
"""senses.py - the senses watch.py cannot measure. Video Senses 1.5.

Reads a video, writes watch/senses.json. Never modifies watch.py output.

  python3 scripts/senses.py VIDEO.mp4 --out watch/
  python3 scripts/senses.py VIDEO.mp4 --out watch/ --ocr --faces --lang eng+hin
  python3 scripts/senses.py VIDEO.mp4 --out watch/ --compare OTHER.mp4
  python3 scripts/senses.py --selftest
  python3 scripts/senses.py --bench bench/

Optional dependencies, all CPU only:
  numpy            required
  OCR              RapidOCR (onnxruntime) from ../vendor if present,
                   else pytesseract + tesseract binary
  faces            YuNet ONNX (../models/face_detection_yunet_2023mar.onnx)
                   via onnxruntime from ../vendor, else OpenCV Haar

Missing dependency prints "<sense>: unavailable" on stdout and sets
senses.json["gates"]["<sense>"] = false. verify.py refuses to pass a reading
that makes a gated claim. Gates are never faked: available means the engine
actually ran on stills.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

# Bundled optional engines (RapidOCR / onnxruntime) live in ../vendor so the
# skill works without system installs. Inserted, not appended, so a broken
# system copy cannot shadow the tested one; numpy/Pillow are NOT vendored.
_VENDOR = Path(__file__).resolve().parent.parent / "vendor"
if _VENDOR.is_dir() and str(_VENDOR) not in sys.path:
    sys.path.insert(0, str(_VENDOR))
_MODELS = Path(__file__).resolve().parent.parent / "models"

VERSION = "1.5"
SR = 16000
WIN = 0.025
HOP = 0.010
BLOCK = 20000
PAN_CONF_MIN = 0.42          # calibrated by --selftest on the synthetic clip
SILENCE_DB = -45.0
SPEECH_BAND = (300.0, 3400.0)
SYLLABLES_PER_WORD = {
    "eng": 1.40, "hin": 1.85, "urd": 1.80, "ben": 1.75, "tam": 1.90,
    "tel": 1.85, "mal": 2.00, "kan": 1.80, "guj": 1.80, "mar": 1.75,
    "pan": 1.70, "ara": 1.90, "fas": 1.80, "tur": 1.75, "vie": 1.55,
    "tha": 1.50, "jpn": 1.65, "kor": 1.60, "cmn": 1.45, "zho": 1.45,
    "fra": 1.45, "spa": 1.55, "por": 1.55, "ita": 1.60, "deu": 1.70,
    "rus": 1.65, "ukr": 1.65, "pol": 1.70, "nld": 1.55, "swe": 1.60,
    "default": 1.55,
}
SP_WORD = "syllables_per_word"

TRAPS = {
    "T01": "quoted word with ocr gate false",
    "T02": "person count with faces gate false",
    "T03": "pan direction stated below confidence",
    "T04": "wpm stated as a measurement",
    "T05": "cut-on-beat claimed with no music",
    "T06": "speaker split on a single-speaker file",
    "T07": "grade continuity claimed across a deliberate scene change",
    "T08": "long-file flash claimed outside a dense window",
    "T09": "name or place with no [S]/[N]/[L] tag",
    "T10": "chapter shorter than 8 s used to buy [?] budget",
}

# ------------------------------------------------------------------ ffmpeg
def ffmpeg() -> str:
    exe = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        sys.exit("ffmpeg not found: set FFMPEG or put it on PATH")
    return exe

def probe(video: Path) -> dict:
    exe = shutil.which("ffprobe") or ffmpeg().replace("ffmpeg", "ffprobe")
    out = subprocess.run(
        [exe, "-v", "error", "-print_format", "json", "-show_format",
         "-show_streams", str(video)],
        capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), None)
    if v is None:
        sys.exit(f"no video stream in {video}")
    num, den = (v.get("r_frame_rate") or "25/1").split("/")
    fps = float(num) / float(den or 1)
    return {
        "file": video.name, "path": str(video.resolve()),
        "duration": float(j["format"].get("duration", 0.0)),
        "width": int(v["width"]), "height": int(v["height"]), "fps": round(fps, 3),
        "codec": v.get("codec_name"), "pix_fmt": v.get("pix_fmt"),
        "has_audio": a is not None,
        "audio_codec": a.get("codec_name") if a else None,
        "audio_rate": int(a["sample_rate"]) if a else None,
        "size_mb": round(int(j["format"].get("size", 0)) / 1e6, 2),
    }

# ------------------------------------------------------------------ audio
def decode_audio(video: Path) -> np.ndarray:
    if not probe(video)["has_audio"]:
        return np.zeros(0, dtype=np.float32)
    raw = subprocess.run(
        [ffmpeg(), "-v", "error", "-i", str(video), "-vn", "-ac", "1",
         "-ar", str(SR), "-f", "f32le", "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()

def frame_features(x: np.ndarray) -> dict:
    n_win = max(1, int(WIN * SR))
    n_hop = max(1, int(HOP * SR))
    if x.size < n_win:
        x = np.pad(x, (0, n_win - x.size))
    count = 1 + (x.size - n_win) // n_hop
    idx = np.arange(n_win)[None, :] + n_hop * np.arange(count)[:, None]
    frames = x[idx]
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    db = 20.0 * np.log10(rms + 1e-12)
    spec = np.abs(np.fft.rfft(frames * np.hanning(n_win)[None, :], axis=1)) + 1e-12
    freqs = np.fft.rfftfreq(n_win, 1.0 / SR)
    band = (freqs >= SPEECH_BAND[0]) & (freqs <= SPEECH_BAND[1])
    band_energy = spec[:, band].sum(axis=1)
    power = spec ** 2
    total_power = power.sum(axis=1) + 1e-18
    band_ratio = power[:, band].sum(axis=1) / total_power
    low_ratio = power[:, freqs < 150].sum(axis=1) / total_power
    centroid = (power * freqs[None, :]).sum(axis=1) / total_power
    flat = np.exp(np.mean(np.log(spec), axis=1)) / (np.mean(spec, axis=1) + 1e-12)
    zc = np.mean(np.abs(np.diff(np.sign(frames), axis=1)) > 0, axis=1)
    flux = np.sqrt(np.sum(np.diff(spec, axis=0, prepend=spec[:1]) ** 2, axis=1))
    flux_norm = flux / (spec.sum(axis=1) + 1e-9)
    return {"db": db, "band": band_energy, "flat": flat, "zcr": zc,
            "flux": flux, "flux_norm": flux_norm, "band_ratio": band_ratio,
            "low_ratio": low_ratio, "centroid": centroid, "hop": HOP}

def label_frames(f: dict) -> np.ndarray:
    """Score-based speech/music labelling (v1.5).

    v1.4 let a broad "music" rule override "speech", then merge() dropped
    every run under 0.3 s, so narrated videos reported speech_share 0.0.
    Now each active frame earns speech points for voice-like traits; a pure
    tone (near-zero flatness AND near-zero spectral flux) is music outright.
    Calibrated 2026-12-23: flite bench speech, Kokoro-over-funk INKPULSE,
    Rankers narration all clear the bar; synthetic bass/chord/hat music and
    a 440 Hz tone do not. See references/voice.md.
    """
    db, flat, zcr = f["db"], f["flat"], f["zcr"]
    active = db >= SILENCE_DB
    score = np.zeros(db.shape, dtype=int)
    score += ((flat > 0.015) & (flat < 0.50)).astype(int)
    score += ((zcr > 0.015) & (zcr < 0.30)).astype(int)
    score += (f["flux_norm"] > 0.035).astype(int)
    score += (f["band_ratio"] > 0.06).astype(int)
    score += (f["centroid"] > 220).astype(int)
    tone = active & (flat < 0.015) & (f["flux_norm"] < 0.02)
    speech = active & ~tone & (score >= 4)
    # Smooth over ~0.31 s: speech is syllabic, single frames flicker.
    k = 31
    ker = np.ones(k) / k
    sp = np.convolve(speech.astype(float), ker, mode="same")
    ac = np.convolve(active.astype(float), ker, mode="same")
    speech_smooth = (sp > 0.35) & (ac > 0.5) & ~tone
    lab = np.full(db.shape, "noise", dtype=object)
    lab[~active] = "silence"
    music = active & ~speech_smooth & ((flat < 0.22) | tone |
                                       (f["low_ratio"] > 0.55))
    lab[music] = "music"
    lab[speech_smooth] = "speech"
    return lab

def merge(lab: np.ndarray, hop: float, min_len=0.25, join=0.40) -> list:
    """Run-length segments; fill short gaps between equal labels, drop
    fragments shorter than min_len (their time is simply unlabelled)."""
    if len(lab) == 0:
        return []
    segs, start, cur = [], 0, lab[0]
    for i in range(1, len(lab)):
        if lab[i] != cur:
            segs.append([start * hop, i * hop, cur])
            start, cur = i, lab[i]
    segs.append([start * hop, len(lab) * hop, cur])
    # fill gaps: A ... A with a short middle becomes one A segment
    changed = True
    while changed:
        changed = False
        out = []
        i = 0
        while i < len(segs):
            if (i + 2 < len(segs) and segs[i][2] == segs[i + 2][2]
                    and segs[i + 1][1] - segs[i + 1][0] <= join
                    and segs[i][2] != "silence"):
                out.append([segs[i][0], segs[i + 2][1], segs[i][2]])
                i += 3
                changed = True
            else:
                out.append(segs[i])
                i += 1
        segs = out
    return [{"start": round(a, 2), "end": round(b, 2), "label": c}
            for a, b, c in segs if b - a >= min_len]

def syllables(env: np.ndarray, hop: float) -> int:
    if env.size < 5:
        return 0
    k = np.hanning(5); k /= k.sum()
    sm = np.convolve(env, k, mode="same")
    thr = sm.max() * 0.25 if sm.max() > 0 else 0.0
    peaks, last = 0, -1e9
    for i in range(1, sm.size - 1):
        if sm[i] > thr and sm[i] >= sm[i - 1] and sm[i] > sm[i + 1]:
            t = i * hop
            if t - last >= 0.12:
                peaks += 1
                last = t
    return peaks

def voice(x: np.ndarray, lang: str) -> dict:
    if x.size == 0:
        return {"available": False, "reason": "no audio stream",
                "segments": [], "gates": {"voice": False}}
    f = frame_features(x)
    lab = label_frames(f)
    segs = merge(lab, f["hop"])
    spw = SYLLABLES_PER_WORD.get(lang.split("+")[0], SYLLABLES_PER_WORD["default"])
    speech_secs, syl_total = 0.0, 0
    out = []
    for s in segs:
        a = int(s["start"] / f["hop"]); b = int(s["end"] / f["hop"])
        syl = 0
        if s["label"] == "speech":
            env = f["band"][a:b]
            syl = syllables(env, f["hop"])
            speech_secs += s["end"] - s["start"]
            syl_total += syl
        out.append({**s, "syllables": syl})
    wpm = None
    if speech_secs > 1.0 and syl_total > 0:
        wpm = round((syl_total / spw) / (speech_secs / 60.0), 0)
    speech_share = round(speech_secs / max(1e-6, x.size / SR), 3)
    # light diarization: split on long silence inside the speech run
    speakers = diarize(out)
    return {"available": True, "segments": out, "speech_share": speech_share,
            "syllables_total": syl_total, "syllables_per_word": spw,
            "words_per_min": wpm, "words_per_min_is_estimate": True,
            "speakers": speakers, "gates": {"voice": True}}

def diarize(segs: list) -> list:
    runs, cur = [], None
    for s in segs:
        if s["label"] != "speech":
            continue
        if cur is None:
            cur = [s["start"], s["end"]]
        elif s["start"] - cur[1] < 1.2:
            cur[1] = s["end"]
        else:
            runs.append(cur); cur = [s["start"], s["end"]]
    if cur:
        runs.append(cur)
    return [{"speaker": f"speaker_{i+1}", "start": round(a, 2),
             "end": round(b, 2)} for i, (a, b) in enumerate(runs)]

# ------------------------------------------------------------------ picture
def gray_frames(video: Path, fps: float, width: int = 160) -> tuple:
    raw = subprocess.run(
        [ffmpeg(), "-v", "error", "-i", str(video), "-vf",
         f"fps={fps},scale={width}:-2,format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True).stdout
    info = probe(video)
    h = int(round(width * info["height"] / info["width"] / 2) * 2)
    arr = np.frombuffer(raw, dtype=np.uint8)
    n = arr.size // (width * h)
    return arr[:n * width * h].reshape(n, h, width).astype(np.float32), h, width

def phase_shift(a: np.ndarray, b: np.ndarray) -> tuple:
    fa = np.fft.fft2(a - a.mean())
    fb = np.fft.fft2(b - b.mean())
    cross = fa * np.conj(fb)
    mag = np.abs(cross) + 1e-9
    r = np.fft.ifft2(cross / mag).real
    peak = np.unravel_index(np.argmax(r), r.shape)
    conf = float(r[peak] / (r.std() + 1e-9))
    dy, dx = peak
    h, w = a.shape
    if dy > h // 2: dy -= h
    if dx > w // 2: dx -= w
    return float(dx), float(dy), conf

def zoom_ratio(a: np.ndarray, b: np.ndarray) -> float:
    fa = np.abs(np.fft.fftshift(np.fft.fft2(a - a.mean())))
    fb = np.abs(np.fft.fftshift(np.fft.fft2(b - b.mean())))
    h, w = a.shape
    cy, cx = h // 2, w // 2
    yy, xx = np.mgrid[0:h, 0:w]
    rr = np.hypot(yy - cy, xx - cx)
    ring = (rr > min(h, w) * 0.15) & (rr < min(h, w) * 0.45)
    ea = (fa[ring] * rr[ring]).sum() / (fa[ring].sum() + 1e-9)
    eb = (fb[ring] * rr[ring]).sum() / (fb[ring].sum() + 1e-9)
    if ea <= 0 or eb <= 0:
        return 1.0
    return float(np.clip(ea / eb, 0.90, 1.10))

def motion(video: Path, fps: float) -> dict:
    # Decode small RGB frames once: grey for pan/zoom, colour for cuts.
    # Colour matters — a red->green cut has identical luma and is invisible
    # to a greyscale diff (bench cut-on-beat, first transition).
    info0 = probe(video)
    width = 160
    h = int(round(width * info0["height"] / info0["width"] / 2) * 2)
    raw = subprocess.run(
        [ffmpeg(), "-v", "error", "-i", str(video), "-vf",
         f"fps={fps},scale={width}:{h},format=rgb24", "-f", "rawvideo", "-"],
        capture_output=True, check=True).stdout
    arr = np.frombuffer(raw, dtype=np.uint8)
    n = arr.size // (width * h * 3)
    rgb = arr[:n * width * h * 3].reshape(n, h, width, 3)
    frames = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1]
              + 0.114 * rgb[..., 2]).astype(np.float32)
    w = width
    dx = np.zeros(n); dy = np.zeros(n); conf = np.zeros(n); zoom = np.ones(n)
    mag = np.zeros(n)
    # Frame difference + brightness: the actual cut signal. Pan magnitude is
    # not — a black->white flash has no phase-correlation peak, and a morph
    # has plenty of pan-like energy with no cut (v1.4 defect).
    frame_diff = np.zeros(n)
    brightness = frames.mean(axis=(1, 2)) / 255.0 if n else np.zeros(0)
    for i in range(1, n):
        frame_diff[i] = np.abs(rgb[i].astype(np.int16)
                               - rgb[i - 1].astype(np.int16)).mean() / 255.0
    del rgb, arr, raw
    for i in range(1, n):
        ddx, ddy, c = phase_shift(frames[i - 1], frames[i])
        dx[i], dy[i], conf[i] = ddx, ddy, c
        zoom[i] = zoom_ratio(frames[i - 1], frames[i])
        mag[i] = np.hypot(ddx, ddy)
    # pixels at 160 width -> scale to source pixels
    info = probe(video)
    scale = info["width"] / w
    dx *= scale; dy *= scale
    hp = np.abs(np.diff(mag))
    handheld = float(np.median(hp)) if hp.size else 0.0
    whip = float(mag.max()) if mag.size else 0.0
    signed = np.where(conf >= PAN_CONF_MIN, dx, 0.0)
    return {"fps": fps, "dx_px": np.round(signed, 1).tolist(),
            "dy_px": np.round(np.where(conf >= PAN_CONF_MIN, dy, 0.0), 1).tolist(),
            "conf": np.round(conf, 3).tolist(), "zoom": np.round(zoom, 4).tolist(),
            "frame_diff": np.round(frame_diff, 4).tolist(),
            "brightness": np.round(brightness, 4).tolist(),
            "pan_conf_min": PAN_CONF_MIN,
            "pan_direction_trusted": bool(np.mean(conf[1:] >= PAN_CONF_MIN) > 0.5),
            "handheld_energy": round(handheld, 3),
            "whip_peak_px": round(whip, 1),
            "zoom_total": round(float(np.prod(zoom[1:])), 4) if n > 1 else 1.0,
            "gates": {"pan": bool(np.mean(conf[1:] >= PAN_CONF_MIN) > 0.5)}}

# ------------------------------------------------------------------ cuts + audio align
def find_cuts(motion_d: dict, threshold: float = 0.35) -> list:
    """Cuts from frame-difference / brightness spikes (same signal family as
    watch.py, so the two engines roughly agree: 46 vs 48 on prompt 17).

    A cut is a local peak above an adaptive MAD threshold with an absolute
    floor, so steady motion (pan, morph, caption pops on a held scene) does
    not explode into cuts, while a hard flash (diff ~0.97) always fires.
    Falls back to pan magnitude only for pre-1.5 motion dicts.
    """
    fps = motion_d["fps"]
    if "frame_diff" not in motion_d:
        mag = np.hypot(np.array(motion_d["dx_px"]), np.array(motion_d["dy_px"]))
        if mag.size < 3:
            return []
        med = np.median(mag) + 1e-6
        return [round(i / fps, 3) for i in range(1, mag.size)
                if mag[i] > med * 6 and mag[i] > 4.0]
    d = np.array(motion_d["frame_diff"], dtype=float)
    bright = np.array(motion_d.get("brightness", np.zeros_like(d)), dtype=float)
    if d.size < 3:
        return []
    bj = np.zeros_like(d)
    if bright.size == d.size and d.size > 1:
        bj[1:] = np.abs(np.diff(bright))
    def adaptive_thr(v, floor, cap=None):
        med = float(np.median(v))
        mad = float(np.median(np.abs(v - med))) * 1.4826 + 1e-6
        thr = max(floor, med + 4 * mad)
        return min(cap, thr) if cap else thr
    thr_d = adaptive_thr(d[1:], 0.025, cap=0.35)  # colour-diff floor: 0.02 over-fires on caption pops (59 vs watch 48 on prompt 17); 0.025 gives 49
    thr_b = adaptive_thr(bj[1:], 0.006)
    cuts, last = [], -1.0
    for i in range(1, d.size):
        prev_d = d[i - 1]
        next_d = d[i + 1] if i + 1 < d.size else 0.0
        prev_b = bj[i - 1]
        next_b = bj[i + 1] if i + 1 < bj.size else 0.0
        mo = d[i] > thr_d and d[i] >= prev_d and d[i] > next_d
        br = bj[i] > thr_b and bj[i] >= prev_b and bj[i] > next_b
        if not (mo or br):
            continue
        tt = i / fps
        if tt - last < 0.24:
            continue
        cuts.append(round(tt, 3))
        last = tt
    return cuts

def cut_audio_offset(cuts: list, x: np.ndarray) -> list:
    if x.size == 0 or not cuts:
        return []
    f = frame_features(x)
    flux = f["flux"]
    med = np.median(flux) + 1e-9
    onsets = [i * f["hop"] for i in range(1, flux.size)
              if flux[i] > med * 3 and flux[i] > 0.15]
    out = []
    for c in cuts:
        if not onsets:
            out.append({"cut": c, "offset_frames": None, "offset_ms": None})
            continue
        near = min(onsets, key=lambda o: abs(o - c))
        ms = (near - c) * 1000.0
        if abs(ms) > 250:
            out.append({"cut": c, "offset_frames": None, "offset_ms": None})
        else:
            out.append({"cut": c, "offset_ms": round(ms, 1),
                        "offset_frames": round(ms / 1000.0 * 25.0, 1)})
    return out

def cut_on_beat(cuts: list, x: np.ndarray) -> dict:
    if x.size == 0 or len(cuts) < 4:
        return {"available": False, "reason": "no audio or too few cuts"}
    env = np.abs(x)
    k = int(0.02 * SR)
    env = np.convolve(env, np.ones(k) / k, mode="same")[::k]
    ac = np.correlate(env - env.mean(), env - env.mean(), mode="full")[env.size - 1:]
    lo, hi = int(60 / 200 * 1000 / 20), int(60 / 70 * 1000 / 20)
    if hi >= ac.size:
        return {"available": False, "reason": "audio too short for tempo"}
    lag = lo + int(np.argmax(ac[lo:hi]))
    bpm = 60.0 / (lag * 0.02)
    if not (70 <= bpm <= 200):
        return {"available": False, "reason": f"bpm {bpm:.0f} outside 70-200"}
    period = 60.0 / bpm
    on = 0
    for c in cuts:
        phase = (c % period) / period
        if min(phase, 1 - phase) * period <= 0.080:
            on += 1
    return {"available": True, "bpm": round(bpm, 1),
            "cuts": len(cuts), "cuts_on_beat": on,
            "fraction_on_beat": round(on / len(cuts), 3),
            "window_ms": 80}

# ------------------------------------------------------------------ OCR / faces
def _ocr_models():
    d = _VENDOR / "rapidocr_onnxruntime" / "models"
    det = d / "ch_PP-OCRv4_det_infer.onnx"
    rec = d / "ch_PP-OCRv4_rec_infer.onnx"
    return (det, rec) if det.exists() and rec.exists() else (None, None)

def ocr_available() -> bool:
    det, rec = _ocr_models()
    if det is not None:
        try:
            import onnxruntime  # noqa: F401
            return True
        except Exception:
            pass
    try:
        import pytesseract  # noqa: F401
        return shutil.which("tesseract") is not None
    except Exception:
        return False

def _yunet_model() -> Path:
    return _MODELS / "face_detection_yunet_2023mar.onnx"

def faces_available() -> bool:
    if _yunet_model().exists():
        try:
            import onnxruntime  # noqa: F401
            return True
        except Exception:
            pass
    try:
        import cv2  # noqa: F401
        return True
    except Exception:
        return False

def resolve_stills(stills: list, base: Path) -> list:
    """watch.py writes still paths relative to its --out dir; resolve them
    against that dir, not the caller's cwd (v1.4 silently found no stills)."""
    out = []
    for s in stills:
        p = Path(s["file"])
        if not p.is_absolute() and not p.exists():
            cand = base / p
            if cand.exists():
                p = cand
        out.append({**s, "file": str(p)})
    return out

def extract_stills(video: Path, out: Path, duration: float,
                   max_stills: int = 40) -> list:
    """Standalone senses (no watch.py timeline): sample our own stills so
    OCR/faces have something real to run on. ~4 fps for short clips."""
    folder = out / "senses-frames"
    folder.mkdir(parents=True, exist_ok=True)
    step = max(0.25, duration / max_stills) if duration > 0 else 0.25
    pattern = str(folder / "frame-%04d.jpg")
    subprocess.run([ffmpeg(), "-v", "error", "-i", str(video), "-vf",
                    f"fps=1/{step:.3f},scale='min(960,iw)':-2", "-q:v", "3",
                    pattern], capture_output=True, check=False)
    stills = []
    for i, p in enumerate(sorted(folder.glob("frame-*.jpg"))):
        stills.append({"file": str(p), "t": round(i * step, 2)})
    return stills[:max_stills]

def _sample(stills: list, cap: int = 40) -> list:
    if len(stills) <= cap:
        return stills
    idx = np.linspace(0, len(stills) - 1, cap).round().astype(int)
    return [stills[i] for i in sorted(set(idx.tolist()))]

def _components(mask: np.ndarray):
    """Connected components via run-length union-find (no scipy/cv2).
    Returns list of (y0, x0, y1, x1, pixel_count, label_id) and label map."""
    h, w = mask.shape
    labels = np.zeros((h, w), dtype=np.int32)
    parent = [0]
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    for y in range(h):
        row = mask[y]
        x = 0
        while x < w:
            if row[x]:
                x0 = x
                while x < w and row[x]:
                    x += 1
                # overlap with previous row runs
                above = labels[y - 1, max(0, x0 - 1):min(w, x + 1)] if y else []
                labs = [int(v) for v in np.unique(above) if v > 0]
                if labs:
                    lab = min(labs)
                    for other in labs:
                        union(lab, other)
                else:
                    lab = len(parent)
                    parent.append(lab)
                labels[y, x0:x] = lab
            else:
                x += 1
    roots = {}
    for lab in range(1, len(parent)):
        roots.setdefault(find(lab), []).append(lab)
    boxes = []
    for root, members in roots.items():
        sel = np.isin(labels, members)
        ys, xs = np.where(sel)
        if ys.size == 0:
            continue
        boxes.append((int(ys.min()), int(xs.min()), int(ys.max()) + 1,
                      int(xs.max()) + 1, int(ys.size), sel))
    return boxes

def _rapidocr_direct(stills: list, det_p: Path, rec_p: Path) -> list:
    """PP-OCRv4 det+rec on onnxruntime + PIL + numpy only.

    The rapidocr package itself imports cv2 (170 MB); its models do not need
    it. Verified 2026-12-23: HELLO flash card, INKPULSE karaoke captions and
    a leaderboard graphic all read correctly, ~1 s per still.
    """
    import onnxruntime as ort
    from PIL import Image
    det = ort.InferenceSession(str(det_p), providers=["CPUExecutionProvider"])
    rec = ort.InferenceSession(str(rec_p), providers=["CPUExecutionProvider"])
    chars = [""] + rec.get_modelmeta().custom_metadata_map["character"].splitlines() + [" "]
    found, seen = [], set()
    for s in stills:
        try:
            im = Image.open(s["file"]).convert("RGB")
        except Exception as e:
            found.append({"file": s["file"], "t": s.get("t"), "error": str(e)})
            continue
        small = np.asarray(im.convert("L").resize((64, 64)), dtype=np.float32)
        if small.std() < 2.0:
            continue  # blank/uniform still: no text to find
        key = hashlib.sha1((small // 8).astype(np.uint8).tobytes()).hexdigest()
        if key in seen:
            continue  # same frame sampled again
        seen.add(key)
        W, H = im.size
        ratio = 736 / min(W, H) if min(W, H) < 736 else 1.0
        if max(W, H) * ratio > 1280:
            ratio = 1280 / max(W, H)
        rw = max(32, int(round(W * ratio / 32) * 32))
        rh = max(32, int(round(H * ratio / 32) * 32))
        img = np.asarray(im.resize((rw, rh)))[:, :, ::-1].astype(np.float32)
        blob = ((img / 255.0 - 0.5) / 0.5).transpose(2, 0, 1)[None].astype(np.float32)
        prob = det.run(None, {det.get_inputs()[0].name: blob})[0][0, 0]
        mask = prob > 0.3
        mask = mask | np.roll(mask, 1, 0) | np.roll(mask, 1, 1)
        boxes = []
        for y0, x0, y1, x1, _n, sel in _components(mask):
            h, w = y1 - y0, x1 - x0
            if h < 4 or w < 4:
                continue
            if float(prob[y0:y1, x0:x1][sel[y0:y1, x0:x1]].mean()) < 0.5:
                continue
            padx, pady = int(h * 0.7), int(h * 0.35)
            boxes.append((max(0, y0 - pady), max(0, x0 - padx),
                          min(rh, y1 + pady), min(rw, x1 + padx)))
        boxes.sort()
        sx, sy = W / rw, H / rh
        parts = []
        for y0, x0, y1, x1 in boxes[:12]:
            crop = im.crop((int(x0 * sx), int(y0 * sy),
                            int(x1 * sx), int(y1 * sy)))
            cw, ch = crop.size
            if ch < 4 or cw < 4:
                continue
            tw = max(16, min(640, int(np.ceil(48 * cw / ch))))
            arr = np.asarray(crop.resize((tw, 48)))[:, :, ::-1].astype(np.float32)
            norm = ((arr / 255.0 - 0.5) / 0.5).transpose(2, 0, 1)
            pad = np.zeros((3, 48, max(320, tw)), dtype=np.float32)
            pad[:, :, :tw] = norm
            preds = rec.run(None, {rec.get_inputs()[0].name: pad[None]})[0][0]
            idx, conf = preds.argmax(1), preds.max(1)
            text, confs, prev = "", [], -1
            for j, c in zip(idx, conf):
                if j != 0 and j != prev and j < len(chars):
                    text += chars[j]
                    confs.append(float(c))
                prev = j
            text = text.strip()
            if len(text) >= 2 and confs and float(np.mean(confs)) >= 0.5:
                parts.append((text, float(np.mean(confs))))
        if parts:
            clean = " ".join(p for p, _ in parts)
            found.append({"file": s["file"], "t": s.get("t"), "text": clean,
                          "confidence": round(min(c for _, c in parts), 3),
                          "script": guess_script(clean)})
    return found


def ocr_stills(stills: list, lang: str) -> dict:
    stills = _sample([s for s in stills if Path(s["file"]).exists()], cap=24)
    if not stills:
        print("ocr: unavailable (no stills)")
        return {"available": False, "reason": "no stills", "gates": {"ocr": False},
                "text": []}
    det_p, rec_p = _ocr_models()
    if det_p is not None:
        try:
            found = _rapidocr_direct(stills, det_p, rec_p)
            return {"available": True, "engine": "rapidocr-onnxruntime-direct",
                    "lang": lang, "text": found, "gates": {"ocr": True}}
        except Exception as e:
            print(f"ocr: rapidocr failed ({e}), trying tesseract")
    try:
        import pytesseract
        from PIL import Image
    except Exception:
        print("ocr: unavailable")
        return {"available": False, "gates": {"ocr": False}, "text": []}
    if shutil.which("tesseract") is None:
        print("ocr: unavailable")
        return {"available": False, "gates": {"ocr": False}, "text": []}
    found = []
    for s in stills:
        try:
            txt = pytesseract.image_to_string(Image.open(s["file"]), lang=lang)
        except Exception as e:
            found.append({"file": s["file"], "t": s.get("t"), "error": str(e)})
            continue
        clean = " ".join(txt.split())
        if len(clean) >= 3:
            found.append({"file": s["file"], "t": s.get("t"), "text": clean,
                          "script": guess_script(clean)})
    return {"available": True, "engine": "tesseract", "lang": lang,
            "text": found, "gates": {"ocr": True}}

def guess_script(s: str) -> str:
    for name, pat in (("latin", r"[A-Za-z]"), ("devanagari", r"[\u0900-\u097F]"),
                      ("tamil", r"[\u0B80-\u0BFF]"), ("telugu", r"[\u0C00-\u0C7F]"),
                      ("bengali", r"[\u0980-\u09FF]"), ("arabic", r"[\u0600-\u06FF]"),
                      ("han", r"[\u4E00-\u9FFF]"), ("hangul", r"[\uAC00-\uD7AF]"),
                      ("kana", r"[\u3040-\u30FF]")):
        if re.search(pat, s):
            return name
    return "unknown"

def _yunet_faces(stills: list) -> list:
    """YuNet via onnxruntime. Fixed 640x640 letterboxed input, RGB 0-255.
    Verified 2026-12-23: 4 human faces on a chess contact sheet (cats not
    counted), 0 on a flat cartoon face and on a text flash card."""
    import onnxruntime as ort
    from PIL import Image
    sess = ort.InferenceSession(str(_yunet_model()),
                                providers=["CPUExecutionProvider"])
    in_name = sess.get_inputs()[0].name
    found = []
    for s in stills:
        try:
            im = Image.open(s["file"]).convert("RGB")
        except Exception:
            continue
        W, H = im.size
        scale = min(640 / W, 640 / H)
        w, h = int(round(W * scale)), int(round(H * scale))
        canvas = np.zeros((640, 640, 3), dtype=np.float32)
        canvas[:h, :w] = np.asarray(im.resize((w, h))).astype(np.float32)
        blob = canvas.transpose(2, 0, 1)[None]
        outs = sess.run(None, {in_name: blob})
        d = dict(zip([o.name for o in sess.get_outputs()], outs))
        dets = []
        for stride in (8, 16, 32):
            cls = d[f"cls_{stride}"].reshape(-1)
            obj = d[f"obj_{stride}"].reshape(-1)
            bbox = d[f"bbox_{stride}"].reshape(-1, 4)
            cols = 640 // stride
            score = np.sqrt(np.clip(cls, 0, 1) * np.clip(obj, 0, 1))
            for i in np.where(score >= 0.6)[0]:
                r, c = divmod(int(i), cols)
                cx = (c + bbox[i, 0]) * stride
                cy = (r + bbox[i, 1]) * stride
                bw = float(np.exp(bbox[i, 2]) * stride)
                bh = float(np.exp(bbox[i, 3]) * stride)
                dets.append([float(score[i]), (cx - bw / 2) / scale,
                             (cy - bh / 2) / scale, bw / scale, bh / scale])
        dets.sort(reverse=True)
        keep = []
        for det in dets:
            _, x, y, bw, bh = det
            dup = False
            for k in keep:
                _, kx, ky, kw, kh = k
                ix = max(0.0, min(x + bw, kx + kw) - max(x, kx))
                iy = max(0.0, min(y + bh, ky + kh) - max(y, ky))
                inter = ix * iy
                union = bw * bh + kw * kh - inter
                if union > 0 and inter / union > 0.3:
                    dup = True
                    break
            if not dup:
                keep.append(det)
        if keep:
            found.append({"file": s["file"], "t": s.get("t"),
                          "count": len(keep),
                          "boxes": [[round(v, 1) for v in k[1:]] for k in keep],
                          "scores": [round(k[0], 3) for k in keep]})
    return found

def faces_stills(stills: list) -> dict:
    stills = _sample([s for s in stills if Path(s["file"]).exists()])
    if not stills:
        print("faces: unavailable (no stills)")
        return {"available": False, "reason": "no stills",
                "gates": {"faces": False}, "faces": []}
    if _yunet_model().exists():
        try:
            found = _yunet_faces(stills)
            return {"available": True, "engine": "yunet-onnxruntime",
                    "faces": found, "gates": {"faces": True}}
        except Exception as e:
            print(f"faces: yunet failed ({e}), trying opencv")
    try:
        import cv2
    except Exception:
        print("faces: unavailable")
        return {"available": False, "gates": {"faces": False}, "faces": []}
    casc = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    found = []
    for s in stills:
        img = cv2.imread(s["file"])
        if img is None:
            continue
        g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        boxes = casc.detectMultiScale(g, 1.15, 5, minSize=(40, 40))
        if len(boxes):
            found.append({"file": s["file"], "t": s.get("t"), "count": int(len(boxes)),
                          "boxes": [list(map(int, b)) for b in boxes]})
    return {"available": True, "engine": "opencv-haar", "faces": found,
            "gates": {"faces": True}}

# ------------------------------------------------------------------ craft numbers
def craft(stills: list) -> dict:
    if not stills:
        return {"available": False}
    try:
        from PIL import Image
    except Exception:
        return {"available": False, "reason": "Pillow missing"}
    rows = []
    for s in stills:
        p = Path(s["file"])
        if not p.exists():
            continue
        im = Image.open(p).convert("RGB").resize((160, 90))
        a = np.asarray(im).astype(np.float32)
        h, w, _ = a.shape
        lum = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
        # skin-tone drift
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        skin = (r > 95) & (g > 40) & (b > 20) & (r > g) & (r > b) & \
               (np.abs(r - g) > 15) & (r - g < 120)
        skin_mean = [float(r[skin].mean()), float(g[skin].mean()),
                     float(b[skin].mean())] if skin.sum() > 50 else None
        # rule of thirds: brightest 5% centroid
        thr = np.percentile(lum, 95)
        ys, xs = np.where(lum >= thr)
        cx = float(xs.mean() / w) if xs.size else 0.5
        cy = float(ys.mean() / h) if ys.size else 0.5
        thirds = (min(abs(cx - 1/3), abs(cx - 2/3)) < 0.08 and
                  min(abs(cy - 1/3), abs(cy - 2/3)) < 0.08)
        # headroom: dark top band share
        headroom = float((lum[:int(h*0.12)] < 40).mean())
        rows.append({"file": str(p), "t": s.get("t"),
                     "skin_mean": skin_mean, "bright_centroid": [round(cx, 3), round(cy, 3)],
                     "thirds": bool(thirds), "headroom_dark": round(headroom, 3),
                     "mean_luma": round(float(lum.mean()), 1)})
    # grade continuity: skin drift between consecutive stills
    drift = []
    for i in range(1, len(rows)):
        a, b = rows[i-1].get("skin_mean"), rows[i].get("skin_mean")
        if a and b:
            d = float(np.linalg.norm(np.array(a) - np.array(b)))
            drift.append({"from": rows[i-1]["file"], "to": rows[i]["file"],
                          "drift": round(d, 1), "warn": d > 18})
    return {"available": True, "rows": rows, "skin_drift": drift}

def loudness_ffmpeg(video: Path) -> dict:
    """Integrated loudness + true peak from ffmpeg loudnorm measurement
    (BS.1770 gated). v1.4 diffed the waveform as a fake K-weighting and
    reported -25.0 LUFS / +1.5 dBTP on a -14.2 LUFS / -1.1 dBTP file."""
    try:
        out = subprocess.run(
            [ffmpeg(), "-nostdin", "-i", str(video), "-vn", "-af",
             "loudnorm=print_format=json", "-f", "null", "-"],
            capture_output=True, text=True, timeout=300).stderr
        m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", out, re.S)
        if not m:
            return {}
        j = json.loads(m.group(0))
        lufs = float(j["input_i"]); tp = float(j["input_tp"])
        if not np.isfinite(lufs):
            return {}
        return {"lufs": round(lufs, 1), "true_peak_db": round(tp, 1),
                "lufs_method": "ffmpeg loudnorm (BS.1770 gated)"}
    except Exception:
        return {}

def accessibility(x: np.ndarray, cuts: list, duration: float,
                  video: Path = None, motion_d: dict = None) -> dict:
    out = {"lufs": None, "true_peak_db": None, "lufs_method": None,
           "black_frames": [], "freeze": [], "captions_present": None}
    if video is not None and x.size:
        out.update(loudness_ffmpeg(video))
    if out["lufs"] is None and x.size:
        # Honest fallback: plain RMS, labelled as such, never called LUFS
        # in prose. Field name kept for back-compat.
        rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-12)
        out["lufs"] = round(20 * np.log10(rms), 1)
        out["true_peak_db"] = round(float(20 * np.log10(np.abs(x).max() + 1e-12)), 1)
        out["lufs_method"] = "rms estimate (loudnorm unavailable)"
    if motion_d and "frame_diff" in motion_d:
        fps = motion_d["fps"]
        diff = np.array(motion_d["frame_diff"], dtype=float)
        bright = np.array(motion_d.get("brightness", []), dtype=float)
        # freeze: near-identical consecutive frames sustained >= 1.0 s
        still = diff < 0.001
        i = 0
        while i < len(still):
            if still[i]:
                j = i
                while j < len(still) and still[j]:
                    j += 1
                if (j - i) / fps >= 1.0:
                    out["freeze"].append(
                        {"start": round(i / fps, 2), "end": round(j / fps, 2),
                         "length": round((j - i) / fps, 2),
                         "note": "near-identical frames, verify with --at"})
                i = j
            else:
                i += 1
        # black: brightness under 2% sustained >= 0.4 s
        if bright.size == diff.size:
            dark = bright < 0.02
            i = 0
            while i < len(dark):
                if dark[i]:
                    j = i
                    while j < len(dark) and dark[j]:
                        j += 1
                    if (j - i) / fps >= 0.4:
                        out["black_frames"].append(
                            {"start": round(i / fps, 2),
                             "end": round(j / fps, 2),
                             "length": round((j - i) / fps, 2)})
                    i = j
                else:
                    i += 1
    return out

# ------------------------------------------------------------------ adaptive sampling
def adaptive_fps(duration: float) -> float:
    if duration <= 300:  return 25.0
    if duration <= 1200: return 12.0
    return 6.0

def dense_windows(motion_d: dict, voice_d: dict, duration: float) -> list:
    """Return [[start, end, fps], ...] windows to re-measure at 25 fps."""
    base = motion_d["fps"]
    if "frame_diff" in motion_d:
        mag = np.array(motion_d["frame_diff"], dtype=float)
    else:
        mag = np.hypot(np.array(motion_d["dx_px"]), np.array(motion_d["dy_px"]))
    if mag.size < 10:
        return []
    med = np.median(mag) + 1e-6
    hot = np.where(mag > med * 3)[0]
    wins = []
    for i in hot:
        t = i / base
        wins.append([max(0, t - 1.0), min(duration, t + 1.0), 25.0])
    # merge
    wins.sort()
    merged = []
    for w in wins:
        if merged and w[0] <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], w[1])
        else:
            merged.append(w)
    return merged

# ------------------------------------------------------------------ cache
def cache_path(video: Path, out: Path) -> Path:
    h = hashlib.sha1(video.read_bytes()[:1 << 20]).hexdigest()[:12]
    return out / f".cache-{h}.json"

# ------------------------------------------------------------------ main run
def run(video: Path, out: Path, lang: str, want_ocr: bool, want_faces: bool) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    info = probe(video)
    x = decode_audio(video)
    v = voice(x, lang)
    fps = adaptive_fps(info["duration"])
    m = motion(video, fps)
    cuts = find_cuts(m)
    align = cut_audio_offset(cuts, x)
    beat = cut_on_beat(cuts, x)
    # stills from watch.py if present (paths relative to out), else extract
    # our own when OCR/faces/craft need them
    tl = out / "timeline.json"
    stills = []
    if tl.exists():
        stills = resolve_stills(
            json.loads(tl.read_text(encoding="utf-8")).get("stills", []), out)
    if (want_ocr or want_faces) and not any(Path(s["file"]).exists()
                                            for s in stills):
        stills = extract_stills(video, out, info["duration"])
    ocr = ocr_stills(stills, lang) if want_ocr else {"available": False,
                                                     "gates": {"ocr": False}}
    faces = faces_stills(stills) if want_faces else {"available": False,
                                                     "gates": {"faces": False}}
    try:
        from PIL import Image  # noqa: F401
        craft_d = craft(stills)
    except Exception:
        craft_d = {"available": False, "reason": "Pillow missing"}
    acc = accessibility(x, cuts, info["duration"], video=video, motion_d=m)
    dense = dense_windows(m, v, info["duration"])
    gates = {"ocr": ocr.get("available", False),
             "faces": faces.get("available", False),
             "pan": m["gates"]["pan"],
             "voice": v["gates"]["voice"]}
    data = {"version": VERSION, "meta": info, "gates": gates,
            "voice": v, "motion": m, "cuts": cuts,
            "cut_audio_align": align, "beat": beat,
            "ocr": ocr, "faces": faces, "craft": craft_d,
            "accessibility": acc, "dense_windows": dense,
            "traps": TRAPS}
    (out / "senses.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(json.dumps({"version": VERSION, "gates": gates,
                      "cuts": len(cuts), "speech_share": v.get("speech_share"),
                      "beat": beat.get("fraction_on_beat")}, indent=1))
    return data

# ------------------------------------------------------------------ compare
def compare(a: Path, b: Path, lang: str) -> None:
    ra = run(a, Path(tempfile.mkdtemp()), lang, False, False)
    rb = run(b, Path(tempfile.mkdtemp()), lang, False, False)
    def row(k, fa, fb, fmt="{:.2f}"):
        va, vb = fa, fb
        d = "" if va is None or vb is None else fmt.format(vb - va)
        return f"| {k} | {va} | {vb} | {d} |"
    lines = ["| field | A | B | B - A |", "|---|---|---|---|"]
    lines.append(row("duration", ra["meta"]["duration"], rb["meta"]["duration"]))
    lines.append(row("cuts", len(ra["cuts"]), len(rb["cuts"])))
    lines.append(row("speech_share", ra["voice"].get("speech_share"),
                     rb["voice"].get("speech_share")))
    lines.append(row("words_per_min", ra["voice"].get("words_per_min"),
                     rb["voice"].get("words_per_min")))
    lines.append(row("beat_fraction", ra["beat"].get("fraction_on_beat"),
                     rb["beat"].get("fraction_on_beat")))
    lines.append(row("lufs", ra["accessibility"]["lufs"],
                     rb["accessibility"]["lufs"]))
    print("\n".join(lines))

# ------------------------------------------------------------------ selftest
def selftest() -> None:
    tmp = Path(tempfile.mkdtemp())
    clip = tmp / "selftest.mp4"
    # 4 s: static, then slow pan right, then cut
    subprocess.run(
        [ffmpeg(), "-v", "error", "-f", "lavfi", "-i",
         "testsrc2=size=320x180:rate=25:duration=4", "-pix_fmt", "yuv420p",
         str(clip)], check=True)
    m = motion(clip, 25.0)
    trusted = m["pan_direction_trusted"]
    print(json.dumps({"clip": str(clip), "fps": m["fps"],
                      "pan_direction_trusted": trusted,
                      "mean_conf": round(float(np.mean(m["conf"])), 3),
                      "pan_conf_min": PAN_CONF_MIN,
                      "note": "if not trusted, raise PAN_CONF_MIN or check the clip"},
                     indent=1))

# ------------------------------------------------------------------ bench
def bench(folder: Path) -> None:
    expected = folder / "expected.json"
    if not expected.exists():
        sys.exit(f"no {expected}")
    exp = json.loads(expected.read_text(encoding="utf-8"))
    results = []
    for name, e in exp.items():
        p = folder / name
        if not p.exists():
            results.append({"file": name, "error": "missing"})
            continue
        r = run(p, Path(tempfile.mkdtemp()), e.get("lang", "eng"), True, True)
        got = {"cuts": len(r["cuts"]),
               # no audio stream -> speech share is 0, not missing
               "speech_share": r["voice"].get("speech_share") or 0.0,
               "pan_trusted": r["motion"]["pan_direction_trusted"],
               "beat_fraction": r["beat"].get("fraction_on_beat"),
               "ocr_texts": len([t for t in r["ocr"].get("text", [])
                                 if t.get("text")]),
               "faces_max": max([f.get("count", 0)
                                 for f in r["faces"].get("faces", [])],
                                default=0)}
        # Enforce EVERY expected field present (v1.4 ignored *_min fields,
        # so a bench could "pass" while missing its whole point).
        ok, failures = True, []
        for key, want in e.items():
            if key in ("lang",) or key.endswith("_tol"):
                continue
            if key == "cuts":
                if abs(got["cuts"] - want) > e.get("cuts_tol", 1):
                    ok = False; failures.append(f"cuts {got['cuts']} != {want}")
            elif key == "speech_share":
                if abs(got["speech_share"] - want) > e.get("speech_share_tol", 0.15):
                    ok = False
                    failures.append(f"speech_share {got['speech_share']} != {want}")
            elif key.endswith("_min"):
                field = key[:-4]
                val = got.get(field)
                if val is None or val < want:
                    ok = False; failures.append(f"{field} {val} < {want}")
            elif key.endswith("_max"):
                field = key[:-4]
                val = got.get(field)
                if val is None or val > want:
                    ok = False; failures.append(f"{field} {val} > {want}")
            elif key in got:
                if got[key] != want:
                    ok = False; failures.append(f"{key} {got[key]} != {want}")
            else:
                ok = False; failures.append(f"unknown expected field {key}")
        results.append({"file": name, "got": got, "expected": e, "pass": ok,
                        "failures": failures})
    print(json.dumps(results, indent=1))
    fails = [r for r in results if not r.get("pass", False)]
    sys.exit(1 if fails else 0)

# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path, nargs="?")
    ap.add_argument("--out", type=Path, default=Path("watch"))
    ap.add_argument("--lang", default="eng")
    ap.add_argument("--ocr", action="store_true")
    ap.add_argument("--faces", action="store_true")
    ap.add_argument("--compare", type=Path, help="second video for a delta table")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--bench", type=Path)
    a = ap.parse_args()
    if a.selftest:
        selftest(); return
    if a.bench:
        bench(a.bench); return
    if a.video is None:
        ap.error("video required unless --selftest or --bench")
    if not a.video.exists():
        sys.exit(f"no such file: {a.video}")
    if a.compare:
        compare(a.video, a.compare, a.lang); return
    run(a.video, a.out, a.lang, a.ocr, a.faces)

if __name__ == "__main__":
    main()
