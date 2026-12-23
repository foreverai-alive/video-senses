#!/usr/bin/env python3
"""watch.py - measure a video and export the frames a person would look at.

It does not see. It measures time, cuts, motion, light, colour, sound and
emphasis, then writes report.md, timeline.json, stills and contact sheets.
The model reads the stills and writes the meaning.

  python3 watch.py VIDEO                   full watch -> watch/
  python3 watch.py VIDEO --out o/ --fps 12
  python3 watch.py VIDEO --at 42.5 --span 3
  python3 watch.py VIDEO --every 10

Needs ffmpeg, python3 + numpy. Pillow is optional (labelled contact sheets).
"""
from __future__ import annotations

import argparse, json, math, os, re, shutil, subprocess, sys
from pathlib import Path

import numpy as np


def ffmpeg():
    p = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if not p:
        sys.exit("ffmpeg not found. Install ffmpeg or set FFMPEG=/path/to/ffmpeg.")
    return p


def ffprobe():
    return os.environ.get("FFPROBE") or shutil.which("ffprobe")


def run(args):
    r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.stdout, r.stderr


def ft(sec, long=False):
    sec = max(0.0, float(sec))
    h, m, s = int(sec // 3600), int((sec % 3600) // 60), sec % 60
    return f"{h}:{m:02d}:{s:06.3f}" if (h or long) else f"{m}:{s:06.3f}"


def pct(a, q):
    return float(np.percentile(a, q)) if len(a) else 0.0


# ---------------------------------------------------------------- probe
def probe(video: Path) -> dict:
    i = {"file": video.name, "path": str(video.resolve()), "duration": None,
         "width": None, "height": None, "fps": None, "video_codec": None,
         "audio_codec": None, "sample_rate": None, "channels": None,
         "size_mb": round(video.stat().st_size / 1e6, 2)}
    fp = ffprobe()
    if fp:
        out, _ = run([fp, "-v", "error", "-print_format", "json",
                      "-show_format", "-show_streams", str(video)])
        try:
            data = json.loads(out or b"{}")
        except json.JSONDecodeError:
            data = {}
        for st in data.get("streams", []):
            if st.get("codec_type") == "video" and i["width"] is None:
                i["width"], i["height"] = st.get("width"), st.get("height")
                i["video_codec"] = st.get("codec_name")
                rate = st.get("avg_frame_rate") or st.get("r_frame_rate") or "0/1"
                try:
                    n, d = rate.split("/")
                    i["fps"] = round(float(n) / float(d), 3) if float(d) else None
                except ValueError:
                    pass
                if st.get("duration") not in (None, "N/A"):
                    i["duration"] = float(st["duration"])
            elif st.get("codec_type") == "audio" and i["audio_codec"] is None:
                i["audio_codec"] = st.get("codec_name")
                i["channels"] = st.get("channels")
                try:
                    i["sample_rate"] = int(st.get("sample_rate"))
                except (TypeError, ValueError):
                    pass
        if data.get("format", {}).get("duration"):
            i["duration"] = float(data["format"]["duration"])
    if i["width"] is None or i["fps"] is None:
        _, err = run([ffmpeg(), "-hide_banner", "-i", str(video)])
        t = err.decode("utf-8", "replace")
        m = re.search(r"Duration: (\d+):(\d+):(\d+\.?\d*)", t)
        if m and i["duration"] is None:
            i["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
        m = re.search(r"Video: (\w+).*?(\d{2,5})x(\d{2,5})", t)
        if m:
            i["video_codec"] = i["video_codec"] or m[1]
            i["width"] = i["width"] or int(m[2])
            i["height"] = i["height"] or int(m[3])
        m = re.search(r"(\d+\.?\d*) fps", t)
        if m and i["fps"] is None:
            i["fps"] = float(m[1])
        m = re.search(r"Audio: (\w+).*?(\d+) Hz", t)
        if m and i["audio_codec"] is None:
            i["audio_codec"], i["sample_rate"] = m[1], int(m[2])
    if not i["duration"]:
        sys.exit("Cannot read the duration of this file.")
    return i


def has_audio(video: Path) -> bool:
    fp = ffprobe()
    if fp:
        out, _ = run([fp, "-v", "error", "-select_streams", "a", "-show_entries",
                      "stream=index", "-of", "csv=p=0", str(video)])
        return bool(out.strip())
    _, err = run([ffmpeg(), "-hide_banner", "-i", str(video)])
    return b"Audio:" in err


# ---------------------------------------------------------------- sight
def gray_frames(video: Path, w: int, h: int, fps: float, start=0.0):
    seek = ["-ss", f"{start:.3f}"] if start > 0 else []
    p = subprocess.Popen(
        [ffmpeg(), "-v", "error", *seek, "-i", str(video), "-an",
         "-vf", f"fps={fps},scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    n, i = w * h, 0
    while True:
        b = p.stdout.read(n)
        if not b or len(b) < n:
            break
        yield start + i / fps, np.frombuffer(b, dtype=np.uint8).reshape(h, w)
        i += 1
    p.stdout.close()
    err = p.stderr.read().decode("utf-8", "replace") if p.stderr else ""
    p.wait()
    if err.strip() and i == 0:
        sys.exit("ffmpeg could not decode this file:\n" + err.strip()[:600])


def shift(a, b, max_shift):
    if len(a) < 8:
        return 0, 0.0
    a, b = a - a.mean(), b - b.mean()
    c = np.correlate(a, b, mode="full")
    lags = np.arange(-len(b) + 1, len(a))
    keep = np.abs(lags) <= max_shift
    if not np.any(keep):
        return 0, 0.0
    k = int(np.argmax(c[keep]))
    den = math.sqrt(float((a * a).sum()) * float((b * b).sum())) + 1e-9
    val = float(c[keep][k]) / den
    # a flat or unrecognisable pair has no direction; the peak is noise
    if abs(val) < 0.3:
        return 0, round(val, 3)
    return int(lags[keep][k]), round(val, 3)


def sight(video: Path, info: dict, fps: float, w: int, start=0.0, span=None) -> dict:
    h = max(2, int(round(w * info["height"] / info["width"] / 2)) * 2)
    span = span if span is not None else info["duration"]
    n = max(1, int(span * fps) + 2)
    mo, br = np.zeros(n, np.float32), np.zeros(n, np.float32)
    sh, ed = np.zeros(n, np.float32), np.zeros(n, np.float32)
    dx, dy = np.zeros(n, np.float32), np.zeros(n, np.float32)
    g = np.zeros((n, 3, 3), np.float32)
    prev, k = None, 0
    ms = max(4, w // 10)
    for _t, f in gray_frames(video, w, h, fps, start):
        if k >= n:
            break
        fl = f.astype(np.float32) / 255
        br[k] = float(fl.mean())
        if k % 2 == 0 or k == 1:
            gy, gx = np.gradient(fl)
            sh[k] = float((gx * gx + gy * gy).mean()) * 1e4
            ed[k] = float((np.abs(gx) + np.abs(gy) > 0.06).mean())
        else:
            sh[k], ed[k] = sh[k - 1], ed[k - 1]
        if prev is not None:
            d = np.abs(fl - prev)
            mo[k] = float(d.mean())
            hh, ww = d.shape
            for r in range(3):
                for c in range(3):
                    g[k, r, c] = float(d[r * hh // 3:(r + 1) * hh // 3,
                                       c * ww // 3:(c + 1) * ww // 3].mean())
            dx[k] = shift(prev.mean(0), fl.mean(0), ms)[0]
            dy[k] = shift(prev.mean(1), fl.mean(1), ms)[0]
        prev, k = fl, k + 1
    if k == 0:
        sys.exit("No frames decoded.")
    return {"fps": k / max(1e-6, span), "motion": mo[:k], "bright": br[:k],
            "sharp": sh[:k], "edge": ed[:k], "dx": dx[:k], "dy": dy[:k], "grid": g[:k]}


def colour(video: Path) -> list[dict]:
    w, h = 64, 36
    out, _ = run([ffmpeg(), "-v", "error", "-i", str(video), "-an", "-vf",
                  f"fps=1,scale={w}:{h}:flags=area,format=rgb24", "-f", "rawvideo", "-"])
    raw = np.frombuffer(out, np.uint8)
    n = len(raw) // (w * h * 3)
    if not n:
        return []
    fr = raw[:n * w * h * 3].reshape(n, h, w, 3).astype(np.float32) / 255
    res = []
    for i, f in enumerate(fr):
        r, gg, b = f[..., 0], f[..., 1], f[..., 2]
        mx, mn = f.max(2), f.min(2)
        sat = float(np.mean((mx - mn) / np.maximum(mx, 1e-6)))
        d = np.maximum(mx - mn, 1e-6)
        hue = np.zeros_like(mx)
        m = mx == r
        hue[m] = (60 * ((gg - b) / d) % 360)[m]
        m = (mx == gg) & ~(mx == r)
        hue[m] = (60 * ((b - r) / d) + 120)[m]
        m = (mx == b) & ~(mx == r) & ~(mx == gg)
        hue[m] = (60 * ((r - gg) / d) + 240)[m]
        hist, _ = np.histogram(hue[sat > 0.12], bins=12, range=(0, 360))
        res.append({"t": i, "brightness": round(float(f.mean()), 4),
                    "saturation": round(sat, 4),
                    "dominant_hue": int(hist.argmax() * 30) if hist.sum() else -1,
                    "colourfulness": round(float(np.std(f, axis=2).mean() * 2), 4)})
    return res


HUE = ["red", "orange", "amber", "yellow-green", "green", "teal",
       "cyan", "azure", "blue", "violet", "magenta", "rose"]


def hue_name(deg):
    return "neutral / grey" if deg < 0 else HUE[(deg // 30) % 12]


def light_name(b):
    for lim, name in ((0.08, "black / near black"), (0.2, "very dark"), (0.35, "dark"),
                      (0.55, "mid / balanced"), (0.72, "bright")):
        if b < lim:
            return name
    return "high key / blown"


# ---------------------------------------------------------------- sound
def sound(video: Path) -> dict:
    if not has_audio(video):
        return {"has_audio": False}
    sr = 16000
    out, _ = run([ffmpeg(), "-v", "error", "-i", str(video), "-vn", "-ac", "1",
                  "-ar", str(sr), "-f", "s16le", "-"])
    x = np.frombuffer(out, np.int16).astype(np.float32) / 32768
    if not x.size:
        return {"has_audio": False}
    dur = x.size / sr
    hop = sr // 100
    n = x.size // hop
    x = x[:n * hop].reshape(n, hop)
    rms = np.sqrt((x * x).mean(1) + 1e-12)
    db = 20 * np.log10(np.maximum(rms, 1e-6))
    peak = float(db.max())

    win = step = 512
    flat = x.reshape(-1)
    nf = max(1, (flat.size - win) // step + 1)
    freqs = np.fft.rfftfreq(win, 1 / sr)
    wnd = np.hanning(win).astype(np.float32)
    edges = [(20, 120), (120, 300), (300, 3400), (3400, 8000), (8000, sr / 2 + 1)]
    masks = [(freqs >= a) & (freqs < b) for a, b in edges]
    bands = [np.zeros(nf, np.float32) for _ in edges]
    flux = np.zeros(nf, np.float32)
    msum = np.zeros(nf, np.float32)
    csum = np.zeros(nf, np.float32)
    view = np.lib.stride_tricks.sliding_window_view(np.pad(flat, (0, win)), win)
    prev = None
    for s0 in range(0, nf, 2048):
        idx = s0 + np.arange(min(2048, nf - s0))
        m = np.abs(np.fft.rfft(view[idx * step] * wnd, axis=1)).astype(np.float32)
        for bi, msk in enumerate(masks):
            bands[bi][idx] = m[:, msk].sum(1)
        msum[idx] = m.sum(1) + 1e-9
        csum[idx] = (m * freqs).sum(1)
        flux[idx[0]] = 0.0 if prev is None else float(np.maximum(0, m[0] - prev).sum())
        if idx.size > 1:
            flux[idx[1:]] = np.maximum(0, np.diff(m, axis=0)).sum(1)
        prev = m[-1]
    e_low, e_bass, e_voice, e_pres, e_air = bands
    total = e_low + e_bass + e_voice + e_pres + e_air + 1e-9
    t = np.arange(nf) * step / sr

    # a rise as a share of the energy before it: steady tones give no onsets
    rel = flux / np.concatenate([[1e-9], msum[:-1]])
    if float(rel.max()) <= 1e-6:
        rel[:] = 0.0
    thr = max(float(np.median(rel) + 3 * np.median(np.abs(rel - np.median(rel)))), 0.15)
    onsets = []
    for i in range(1, len(rel) - 1):
        if rel[i] > thr and rel[i] >= rel[i - 1] and rel[i] > rel[i + 1]:
            tt = float(t[i])
            if not onsets or tt - onsets[-1] > 0.12:
                onsets.append(tt)

    env = rel / (rel.max() + 1e-9)
    env = np.convolve(env, np.hanning(5) / np.hanning(5).sum(), "same")
    env -= env.mean()
    bpm = None
    if len(env) > 40:
        ac = np.correlate(env, env, "full")[len(env) - 1:]
        lo, hi = int(0.3 / (step / sr)), min(int(1.2 / (step / sr)), len(ac) - 2)
        if hi > lo:
            k = int(np.argmax(ac[lo:hi])) + lo
            if ac[k] > 0:
                bpm = round(60 / (k * step / sr), 1)

    per = 50
    loud = [{"t": round(i / 100, 2), "db": round(float(db[i:i + per].mean()), 1)}
            for i in range(0, n, per)]
    silent, start = [], None
    for i, v in enumerate(db):
        quiet = v < peak - 32 or v < -55
        if quiet and start is None:
            start = i / 100
        elif not quiet and start is not None:
            if i / 100 - start >= 0.4:
                silent.append({"start": round(start, 2), "end": round(i / 100, 2)})
            start = None
    if start is not None and dur - start >= 0.4:
        silent.append({"start": round(start, 2), "end": round(dur, 2)})

    speech_ratio = float(np.mean(e_voice / total > 0.5))
    rate = len(onsets) / max(dur, 1e-6) * 60
    if len(onsets) < 8 or rate < 10:
        bpm = None
    if bpm is not None and not 50 <= bpm <= 200:
        bpm = None
    while bpm is not None and bpm < 70 and bpm * 2 <= 200:
        bpm = round(bpm * 2, 1)
    while bpm is not None and bpm > 200:
        bpm = round(bpm / 2, 1)
    speech, beat = speech_ratio >= 0.55, bpm is not None and rate >= 20
    if speech and beat:
        bed = "speech over music"
    elif speech:
        bed = "speech or voice, no steady beat"
    elif beat:
        bed = "music with a steady beat"
    elif rate >= 15:
        bed = "fx or edited sound, uneven onsets"
    else:
        bed = "tone, ambience or room noise, no clear voice or beat"
    return {
        "has_audio": True, "duration": round(dur, 2), "peak_db": round(peak, 1),
        "median_db": round(float(np.median(db)), 1),
        "dynamics_db": round(pct(db, 95) - pct(db, 5), 1),
        "silences": silent, "onsets_count": len(onsets),
        "onsets_per_min": round(rate, 1), "bpm_guess": bpm,
        "onsets": [round(o, 2) for o in onsets],
        "loudness_curve": loud,
        "spectral_balance": {
            "sub_bass_pct": round(float(e_low.sum() / total.sum() * 100), 1),
            "bass_pct": round(float(e_bass.sum() / total.sum() * 100), 1),
            "voice_band_pct": round(float(e_voice.sum() / total.sum() * 100), 1),
            "presence_pct": round(float(e_pres.sum() / total.sum() * 100), 1),
            "air_pct": round(float(e_air.sum() / total.sum() * 100), 1)},
        "spectral_centroid_hz": round(float(csum.sum() / (msum.sum() + 1e-9))),
        "speech_like_ratio": round(speech_ratio, 2),
        "clipping_ratio": round(float(np.mean(np.abs(flat) > 0.999)), 4),
        "bed_guess": bed,
    }


def sound_window(video: Path, a: float, b: float, sr: int = 16000) -> dict:
    """Loudness of one span only, so a 3 s re-look does not decode the whole file."""
    span = max(0.5, b - a)
    out, _ = run([ffmpeg(), "-v", "error", "-ss", f"{max(0.0, a):.3f}", "-t", f"{span:.3f}",
                  "-i", str(video), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"])
    x = np.frombuffer(out, np.int16).astype(np.float32) / 32768
    if not x.size:
        return {"has_audio": False, "duration": round(span, 2)}
    hop = sr // 100
    n = max(1, x.size // hop)
    x = x[:n * hop].reshape(n, hop)
    db = 20 * np.log10(np.maximum(np.sqrt((x * x).mean(1) + 1e-12), 1e-6))
    per = 50
    loud = [{"t": round(a + i / 100, 2), "db": round(float(db[i:i + per].mean()), 1)}
            for i in range(0, n, per)]
    return {"has_audio": True, "duration": round(x.size / sr, 2),
            "peak_db": round(float(db.max()), 1),
            "median_db": round(float(np.median(db)), 1),
            "loudness_curve": loud}


# ---------------------------------------------------------------- cuts, shots
def find_cuts(sg):
    """A cut shows as a spike in frame change or in brightness. Use both."""
    if len(sg["motion"]) < 3:
        return []
    d = sg["motion"][1:]
    bj = np.abs(np.diff(sg["bright"][1:]))
    med = float(np.median(d))
    mad = float(np.median(np.abs(d - med))) * 1.4826 + 1e-6
    thr_d = min(0.35, max(0.02, med + 4 * mad))
    bmed = float(np.median(bj))
    bmad = float(np.median(np.abs(bj - bmed))) * 1.4826 + 1e-6
    thr_b = max(0.006, bmed + 4 * bmad)
    cuts, last = [], -1.0
    for i in range(1, len(d) - 1):
        mo = d[i] > thr_d and d[i] >= d[i - 1] and d[i] > d[i + 1]
        br = bj[i] > thr_b and bj[i] >= bj[i - 1] and bj[i] > bj[i + 1]
        if not (mo or br):
            continue
        tt = (i + 1) / sg["fps"]
        if tt - last < 0.3:
            continue
        cuts.append(round(tt, 3))
        last = tt
    return cuts


def make_shots(cuts, dur):
    b = [0.0] + [c for c in cuts if 0 < c < dur] + [dur]
    return [{"id": i + 1, "in": round(b[i], 3), "out": round(b[i + 1], 3),
             "dur": round(b[i + 1] - b[i], 3)}
            for i in range(len(b) - 1) if b[i + 1] - b[i] >= 0.05]


CELLS = ["top left", "top centre", "top right", "middle left", "centre",
         "middle right", "bottom left", "bottom centre", "bottom right"]


def describe(s, sg, sd, col):
    fps = sg["fps"]
    i0 = max(0, int(s["in"] * fps))
    i1 = max(i0 + 1, min(len(sg["motion"]), int(s["out"] * fps)))
    mo = float(sg["motion"][i0:i1].mean())
    br = float(sg["bright"][i0:i1].mean())
    dxs, dys = sg["dx"][i0:i1], sg["dy"][i0:i1]
    cam = math.hypot(float(dxs.mean()), float(dys.mean()))
    jit = math.hypot(float(dxs.std()), float(dys.std()))
    if mo < 0.006:
        cn = "near static"
    elif cam > 1.2 and cam > 2 * jit:
        cn = "camera moves (pan or tilt)"
    elif jit > 1.2 and mo > 0.012:
        cn = "handheld or shaking camera"
    elif mo > 0.012:
        cn = "subject moves, camera holds"
    else:
        cn = "small movement only"
    secs = [p for p in col if s["in"] <= p["t"] < s["out"]]
    hues = [p["dominant_hue"] for p in secs if p["dominant_hue"] >= 0]
    hue = int(np.median(hues)) if hues else -1
    loud, on = 0.0, False
    if sd.get("has_audio"):
        seg = [p["db"] for p in sd["loudness_curve"] if s["in"] <= p["t"] < s["out"]]
        loud = round(float(np.mean(seg)), 1) if seg else 0.0
        if s["id"] > 1:
            on = any(abs(o - s["in"]) <= 0.14 for o in sd.get("onsets", []))
    return {**s, "motion": round(mo, 4),
            "motion_level": "high" if mo > 0.055 else "medium" if mo > 0.018 else "low",
            "camera": cn, "pan_px": [round(float(dxs.mean()), 1), round(float(dys.mean()), 1)],
            "brightness": round(br, 3), "light": light_name(br),
            "contrast_sd": round(float(sg["bright"][i0:i1].std()), 4),
            "sharpness": round(float(np.mean(sg["sharp"][i0:i1])), 1),
            "edge_density": round(float(sg["edge"][i0:i1].mean()), 3),
            "focus_region": (CELLS[int(sg["grid"][i0:i1].mean(0).argmax())]
                             if float(sg["grid"][i0:i1].sum()) > 0 else "centre"),
            "hue": hue, "hue_name": hue_name(hue),
            "saturation": round(float(np.mean([p["saturation"] for p in secs])), 3) if secs else 0.0,
            "loud_db": loud, "cut_on_sound": on,
            "flash_cut": bool(s["dur"] < 0.4),
            "still_at": round(s["in"] + min(1.2, 0.25 * s["dur"]), 3)}


def chapters(shots):
    if not shots:
        return []
    out, start = [], 0
    for i in range(1, len(shots)):
        a, b = shots[i - 1], shots[i]
        if (abs(b["brightness"] - a["brightness"]) > 0.18
                or abs(b["loud_db"] - a["loud_db"]) > 8
                or (a["hue"] >= 0 and b["hue"] >= 0 and abs(a["hue"] - b["hue"]) > 90)):
            out.append(chapter(shots[start:i], len(out) + 1))
            start = i
    out.append(chapter(shots[start:], len(out) + 1))
    return [c for c in out if c]


def events(sg) -> list[dict]:
    """Fades, frozen pictures and flashes. A person notices all three."""
    fps = sg["fps"]
    b, mo = sg["bright"], sg["motion"]
    out = []
    if not len(b) or not len(mo):
        return out

    # a run of dark frames between two lit stretches is a fade
    dark = b < 0.09
    i = 0
    while i < len(dark):
        if not dark[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(dark) and dark[j + 1]:
            j += 1
        run = (j - i + 1) / fps
        if run >= 0.4 and 0 < i and j + 1 < len(b):
            before = float(b[max(0, i - int(0.5 * fps)):i].mean())
            after = float(b[j + 1:j + 1 + int(0.5 * fps)].mean())
            if before > 0.18:
                out.append({"t": round(i / fps, 2), "kind": "fade to black",
                            "detail": f"picture goes black for {run:.2f} s"})
            if after > 0.18:
                out.append({"t": round((j + 1) / fps, 2), "kind": "fade from black",
                            "detail": f"picture returns after {run:.2f} s of black"})
        i = j + 1

    # a long stretch with no movement in a video that otherwise moves is a freeze
    if float(np.median(mo)) > 0.004:
        still = mo < 0.0015
        i = 1
        while i < len(still):
            if not still[i] or still[i - 1]:
                i += 1
                continue
            j = i
            while j + 1 < len(still) and still[j + 1]:
                j += 1
            if (j - i + 1) / fps >= 1.5:
                out.append({"t": round(i / fps, 2), "kind": "frozen picture",
                            "detail": f"no movement for {(j - i + 1) / fps:.1f} s"})
            i = j + 1

    # a one-frame brightness spike is a flash or a strobe
    for i in range(1, len(b) - 1):
        up = float(b[i] - b[i - 1])
        if up > 0.22 and float(b[i + 1] - b[i]) < -0.18:
            t = round(i / fps, 2)
            if not any(e["kind"] == "flash" and t - e["t"] < 0.5 for e in out):
                out.append({"t": t, "kind": "flash",
                            "detail": f"brightness jumps {up:.2f} for one frame"})
    return sorted(out, key=lambda e: e["t"])


def chapter(g, idx):
    if not g:
        return {}
    d = [s["dur"] for s in g]
    return {"id": idx, "in": g[0]["in"], "out": g[-1]["out"], "shots": len(g),
            "cut_rate_per_min": round(60 * len(g) / max(0.1, sum(d)), 1),
            "median_shot": round(float(np.median(d)), 2),
            "avg_motion": round(float(np.mean([s["motion"] for s in g])), 4),
            "light": light_name(float(np.mean([s["brightness"] for s in g]))),
            "hue_name": g[len(g) // 2]["hue_name"],
            "avg_loud_db": round(float(np.mean([s["loud_db"] for s in g])), 1)}


def notice(shots, sd):
    if not shots:
        return []
    mo = np.array([s["motion"] for s in shots])
    br = np.array([s["brightness"] for s in shots])
    du = np.array([s["dur"] for s in shots])
    items = []

    def add(s, why, w):
        items.append({"t": s["in"], "shot": s["id"], "why": why, "weight": round(float(w), 2)})

    for s in shots:
        if mo.std() > 1e-6 and (s["motion"] - mo.mean()) / mo.std() > 1.6:
            add(s, f"sudden movement ({s['motion_level']})", (s["motion"] - mo.mean()) / mo.std())
        if s["motion"] > 0.08:
            add(s, "fast action", 2 + s["motion"])
        if len(shots) > 4 and s["brightness"] > np.percentile(br, 92):
            add(s, "much brighter than the rest", 1.4)
        if len(shots) > 4 and s["brightness"] < np.percentile(br, 8):
            add(s, "much darker than the rest", 1.4)
        if len(shots) > 4 and s["dur"] > max(2.5, np.percentile(du, 88)):
            add(s, "long hold, the video wants attention here", 1.6 + s["dur"] / 10)
        if s["cut_on_sound"]:
            add(s, "cut lands on a sound", 1.2)
    if sd.get("has_audio") and sd.get("loudness_curve"):
        c = sd["loudness_curve"]
        k = int(np.argmax([p["db"] for p in c]))
        items.append({"t": c[k]["t"], "shot": 0,
                      "why": f"loudest half second ({c[k]['db']} dB)", "weight": 2.0})
        sil = sd.get("silences") or []
        if sil:
            lng = max(sil, key=lambda s: s["end"] - s["start"])
            if lng["end"] - lng["start"] >= 0.8:
                items.append({"t": lng["start"], "shot": 0, "weight": 1.8,
                              "why": f"silence for {round(lng['end'] - lng['start'], 2)} s"})
    items += [{"t": shots[0]["in"], "shot": shots[0]["id"], "why": "first frame (the hook)", "weight": 3.0},
              {"t": shots[-1]["in"], "shot": shots[-1]["id"], "why": "last shot (the landing)", "weight": 2.4}]
    seen, out = set(), []
    for it in sorted(items, key=lambda i: -i["weight"]):
        if round(it["t"], 1) in seen:
            continue
        seen.add(round(it["t"], 1))
        out.append(it)
    return out[:12]


# ---------------------------------------------------------------- stills
def still(video: Path, t: float, dest: Path, width=960) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg(), "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", str(video),
                    "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "3",
                    "-y", str(dest)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return dest.exists() and dest.stat().st_size > 0


def sheet(paths, labels, dest, cols=4, tile=320) -> bool:
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return False
    thumbs = []
    for p in paths:
        try:
            im = Image.open(p).convert("RGB")
        except Exception:
            continue
        thumbs.append(im.resize((tile, max(1, int(tile * im.height / im.width)))))
    if not thumbs:
        return False
    th = thumbs[0].height
    rows = math.ceil(len(thumbs) / cols)
    out = Image.new("RGB", (cols * tile, rows * (th + 18)), (10, 10, 12))
    dr = ImageDraw.Draw(out)
    for i, im in enumerate(thumbs):
        x, y = (i % cols) * tile, (i // cols) * (th + 18)
        out.paste(im, (x, y))
        dr.text((x + 4, y + th + 3), labels[i] if i < len(labels) else "", fill=(220, 220, 225))
    dest.parent.mkdir(parents=True, exist_ok=True)
    out.save(dest, quality=88)
    return True


# ---------------------------------------------------------------- report
def report(path, info, sg, sd, col, shots, chaps, note, stills, sheets, ev):
    d = [s["dur"] for s in shots] or [0.0]
    dur = info["duration"]
    L = [f"# Watch report: {info['file']}", "",
         f"- Length: {ft(dur)} ({dur:.1f} s)",
         f"- Picture: {info['width']}x{info['height']}, {info['fps']} fps, {info['video_codec']}",
         "- Sound: " + (f"yes, {info['audio_codec']}"
                        + (f", {info['sample_rate']} Hz" if info.get("sample_rate") else "")
                        + (f", {info['channels']} ch" if info.get("channels") else "")
                        if info.get("audio_codec") else "no audio track"),
         f"- Size: {info['size_mb']} MB",
         f"- Shots: {len(shots)}  |  cuts/min: {round(60*len(shots)/max(dur,1e-6),1)}  |  median shot: {round(float(np.median(d)),2)} s",
         "", "## 1. Rhythm (measured)", "",
         f"- Median shot {round(float(np.median(d)),2)} s, shortest {round(min(d),2)} s, longest {round(max(d),2)} s",
         f"- Fast shots under 1 s: {sum(1 for x in d if x < 1)}; holds over 3 s: {sum(1 for x in d if x > 3)}",
         f"- Cuts on a sound: {sum(1 for s in shots if s['cut_on_sound'])} of {len(shots)}"
         + ("" if sd.get("onsets_count") else " (no clear onsets, so cut spacing alone carries the rhythm)"),
         f"- Flash cuts (shot under 0.4 s): {sum(1 for s in shots if s['flash_cut'])}",
         "", "| Time | Cuts | Motion | dB |", "|---|---|---|---|"]
    t = 0.0
    while t < dur:
        seg = [s for s in shots if t <= s["in"] < t + 10]
        if seg:
            L.append(f"| {ft(t)} | {len(seg)} | {round(float(np.mean([s['motion'] for s in seg])),4)} "
                     f"| {round(float(np.mean([s['loud_db'] for s in seg])),1)} |")
        t += 10
    L += ["", "## 2. Shot list", "",
          "| # | In | Dur | Motion | Camera | Light | Colour | Focus | Sound | Still |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for s in shots:
        L.append(f"| {s['id']} | {ft(s['in'])} | {s['dur']:.2f}{' flash' if s['flash_cut'] else ''} | {s['motion_level']} {s['motion']:.3f} "
                 f"| {s['camera']} | {s['light']} | {s['hue_name']} | {s['focus_region']} "
                 f"| {s['loud_db']} dB{', on beat' if s['cut_on_sound'] else ''} | frames/shot-{s['id']:02d}.jpg |")
    L += ["", "## 3. Chapters", "",
          "| Part | In | Out | Shots | Cuts/min | Light | Colour | dB |",
          "|---|---|---|---|---|---|---|---|"]
    for c in chaps:
        L.append(f"| {c['id']} | {ft(c['in'])} | {ft(c['out'])} | {c['shots']} | {c['cut_rate_per_min']} "
                 f"| {c['light']} | {c['hue_name']} | {c['avg_loud_db']} |")
    if ev:
        L += ["", "Events (fades, freezes, flashes):"
              + "".join(f"\n- {ft(e['t'])} - {e['kind']}: {e['detail']}" for e in ev)]
    L += ["", "## 4. Sound (measured)", ""]
    if sd.get("has_audio"):
        sb = sd["spectral_balance"]
        L += [f"- Bed guess: **{sd['bed_guess']}** (speech-like windows {int(sd['speech_like_ratio']*100)}%)",
              f"- Peak {sd['peak_db']} dB, median {sd['median_db']} dB, dynamics {sd['dynamics_db']} dB",
              f"- Onsets {sd['onsets_count']} ({sd['onsets_per_min']}/min), tempo guess {sd['bpm_guess'] or 'none steady'} BPM",
              f"- Bands: sub-bass {sb['sub_bass_pct']}%, bass {sb['bass_pct']}%, voice {sb['voice_band_pct']}%, "
              f"presence {sb['presence_pct']}%, air {sb['air_pct']}%",
              f"- Spectral centre {sd['spectral_centroid_hz']} Hz; clipping {round(sd['clipping_ratio']*100,2)}%",
              f"- Silences of 0.4 s or more: {len(sd['silences'])}"
              + (": " + "; ".join(f"{ft(s['start'])}-{ft(s['end'])}" for s in sd["silences"][:8]) if sd["silences"] else ""),
              "", "Loudness curve (0.5 s steps, dB):", "",
              "`" + " ".join(str(int(p["db"])) for p in sd["loudness_curve"]) + "`"]
    else:
        L.append("- No audio track. Read this as a silent film: gesture, light, text and cut rate carry the meaning.")
    L += ["", "## 5. What a person would notice", ""]
    L += [f"- {ft(i['t'])} - {i['why']} (shot {i['shot']})" for i in note]
    if col:
        b = {}
        for p in col:
            k = hue_name(p["dominant_hue"])
            b[k] = b.get(k, 0) + 1
        top = sorted(b.items(), key=lambda kv: -kv[1])[:5]
        L += ["", "## 6. Colour and light", "",
              f"- Brightness mean {round(float(np.mean([p['brightness'] for p in col])),3)}, "
              f"range {round(min(p['brightness'] for p in col),3)} to {round(max(p['brightness'] for p in col),3)}",
              f"- Saturation mean {round(float(np.mean([p['saturation'] for p in col])),3)}",
              "- Dominant hues: " + ", ".join(f"{k} ({v} s)" for k, v in top),
              "- A colour that holds for under 2 s is an accent, not a new look."]
    L += ["", "## 7. Stills to read", "", "| File | Time | Shot |", "|---|---|---|"]
    L += [f"| {s['file']} | {ft(s['t'])} | {s['shot']} |" for s in stills]
    if sheets:
        L += ["", "Contact sheets: " + ", ".join(f"`{s}`" for s in sheets)
              + " (read them in order first, like a flip book)."]
    L += ["", "## 8. Notes (write these yourself, from the stills)", "",
          "- **Gist in one sentence:**", "- **Who and what is on screen:**",
          "- **Where it happens:**", "- **What changes, in order:**",
          "- **How it feels, and what makes that feeling:**",
          "- **The moment a person would remember:**", "- **Unclear or unreadable parts:**", "",
          "Fill every line. Use times from the shot list. Do not invent a detail that no still shows."]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(L), encoding="utf-8")


def coverage(info, stills):
    dur = info["duration"]
    times = sorted(s["t"] for s in stills)
    if not times:
        return {"percent_visible": 0.0, "max_gap_s": round(dur, 1), "gaps": [[0.0, round(dur, 2)]]}
    gaps, prev, mx = [], 0.0, 0.0
    for t in times:
        mx = max(mx, t - prev)
        if t - prev > 20:
            gaps.append([round(prev, 1), round(t, 1)])
        prev = t
    mx = max(mx, dur - prev)
    if dur - prev > 20:
        gaps.append([round(prev, 1), round(dur, 1)])
    seen = max(0.0, dur - sum(b - a for a, b in gaps))
    return {"percent_visible": round(100 * seen / max(dur, 1e-6), 1),
            "max_gap_s": round(mx, 1), "gaps": gaps}


# ---------------------------------------------------------------- commands
def watch(video: Path, out: Path, fps_cap: float, width: int):
    info = probe(video)
    if fps_cap <= 0:
        d = info["duration"]
        fps_cap = 25.0 if d <= 300 else 12.0 if d <= 1200 else 6.0
    fps = min(float(info["fps"] or 25), fps_cap)
    out.mkdir(parents=True, exist_ok=True)
    print(f"watching {info['file']}: {ft(info['duration'])}, "
          f"{info['width']}x{info['height']} @ {info['fps']} fps")
    sg = sight(video, info, fps, width)
    print(f"  {len(sg['motion'])} frames at {round(sg['fps'],2)} fps")
    col, sd = colour(video), sound(video)
    shots = [describe(s, sg, sd, col) for s in make_shots(find_cuts(sg), info["duration"])]
    chaps, note = chapters(shots), notice(shots, sd)
    ev = events(sg)
    print(f"  shots {len(shots)}, chapters {len(chaps)}, onsets {sd.get('onsets_count', 0)}, events {len(ev)}")

    stills, paths, labels = [], [], []
    for s in shots:
        marks = []
        marks.append(s["still_at"])
        step = max(3.0, s["dur"] / 4)
        t = s["still_at"] + step
        while t < s["out"] - 0.25 and len(marks) < 8:
            marks.append(round(t, 3))
            t += step
        for k, t in enumerate(marks):
            if len(stills) >= 200:
                break
            tag = f"shot-{s['id']:02d}" + (chr(97 + k) if k else "")
            dest = out / "frames" / f"{tag}.jpg"
            if still(video, t, dest):
                stills.append({"file": str(dest.relative_to(out)), "t": t, "shot": s["id"]})
                paths.append(dest)
                labels.append(f"#{s['id']} {ft(t)}")
    # one still for each top noticed moment, so it can be checked
    for i, it in enumerate(note[:8]):
        t = min(max(float(it["t"]), 0.0), info["duration"] - 0.05)
        if any(abs(s["t"] - t) < 0.6 for s in stills):
            continue
        dest = out / "frames" / f"notice-{i:02d}.jpg"
        if still(video, t, dest):
            stills.append({"file": str(dest.relative_to(out)), "t": t,
                           "shot": int(it.get("shot", 0)), "notice": True})
            paths.append(dest)
            labels.append(f"notice {ft(t)}")
    # one still for each fade, freeze or flash
    for i, e in enumerate(ev[:6]):
        t = min(max(float(e["t"]), 0.0), info["duration"] - 0.05)
        dest = out / "frames" / f"event-{i:02d}.jpg"
        if still(video, t, dest):
            stills.append({"file": str(dest.relative_to(out)), "t": t,
                           "shot": 0, "event": e["kind"]})
            paths.append(dest)
            labels.append(f"{e['kind']} {ft(t)}")
    sheets = []
    for i in range(0, len(paths), 16):
        dest = out / f"sheet-{i//16 + 1:02d}.jpg"
        if sheet(paths[i:i + 16], labels[i:i + 16], dest):
            sheets.append(str(dest.relative_to(out)))
    for name, t in (("first", 0.0), ("last", max(0.0, info["duration"] - 0.05))):
        dest = out / "frames" / f"{name}.jpg"
        if still(video, t, dest):
            stills.append({"file": str(dest.relative_to(out)), "t": t, "shot": 0})

    data = {"meta": info,
            "sight": {"analysis_fps": round(sg["fps"], 3),
                      "brightness_median": round(float(np.median(sg["bright"])), 3),
                      "sharpness_median": round(float(np.median(sg["sharp"])), 1)},
            "sound": sd, "cuts": find_cuts(sg), "shots": shots, "chapters": chaps,
            "events": ev, "notice": note, "colour": col, "stills": stills, "sheets": sheets,
            "coverage": coverage(info, stills)}
    (out / "timeline.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    report(out / "report.md", info, sg, sd, col, shots, chaps, note, stills, sheets, ev)
    print(f"  stills {len(stills)}, sheets {len(sheets)}")
    print(f"  read {out/'report.md'} and {out/'timeline.json'}")
    print(f"  coverage {json.dumps(data['coverage'])}")


def look(video: Path, out: Path, at: float, span: float, width: int):
    info = probe(video)
    a, b = max(0.0, at - span / 2), min(info["duration"], at + span / 2)
    out.mkdir(parents=True, exist_ok=True)
    sg = sight(video, info, 30.0, 160, start=a, span=max(0.5, b - a))
    sd = sound_window(video, a, b)
    frames, t = [], a
    while t < b:
        dest = out / f"look-{t:07.2f}.jpg"
        if still(video, t, dest, width):
            frames.append({"file": str(dest), "t": round(t, 2)})
        t += 0.25
    made = sheet([Path(f["file"]) for f in frames], [ft(f["t"]) for f in frames],
                 out / "look-sheet.jpg", 4, 420)
    dbs = [p["db"] for p in sd.get("loudness_curve", [])]
    k = max(1, int((b - a) * sg["fps"]))
    print(json.dumps({"window": [round(a, 2), round(b, 2)], "frames": frames,
                      "motion_mean": round(float(sg["motion"][:k].mean()), 4),
                      "motion_peak": round(float(sg["motion"][:k].max()), 4),
                      "brightness_mean": round(float(sg["bright"][:k].mean()), 3),
                      "pan_px": [round(float(sg["dx"][:k].mean()), 1),
                                 round(float(sg["dy"][:k].mean()), 1)],
                      "loud_db": round(float(np.mean(dbs)), 1) if dbs else None,
                      "sheet": str(out / "look-sheet.jpg") if made else None}, indent=1))


def every(video: Path, out: Path, step: float, width: int):
    info = probe(video)
    out.mkdir(parents=True, exist_ok=True)
    paths, labels, t = [], [], 0.0
    while t < info["duration"]:
        dest = out / f"every-{t:08.2f}.jpg"
        if still(video, t, dest, width):
            paths.append(dest)
            labels.append(ft(t))
        t += step
    for i in range(0, len(paths), 16):
        sheet(paths[i:i + 16], labels[i:i + 16], out / f"sheet-every-{i//16 + 1:02d}.jpg")
    print(json.dumps({"frames": [str(p) for p in paths],
                      "sheets": sorted(str(p) for p in out.glob("sheet-every-*.jpg"))}, indent=1))


def main():
    ap = argparse.ArgumentParser(description="Measure a video and export stills.")
    ap.add_argument("video", type=Path)
    ap.add_argument("--out", type=Path, default=Path("watch"))
    ap.add_argument("--fps", type=float, default=0.0, help="max analysis fps; 0 = auto")
    ap.add_argument("--width", type=int, default=960, help="still width (default 960)")
    ap.add_argument("--at", type=float, help="re-look at this time, seconds")
    ap.add_argument("--span", type=float, default=3.0)
    ap.add_argument("--every", type=float, help="only evenly spaced stills, this far apart")
    a = ap.parse_args()
    if not a.video.exists():
        sys.exit(f"no such file: {a.video}")
    if a.at is not None:
        look(a.video, a.out / "look", a.at, a.span, a.width)
    elif a.every:
        every(a.video, a.out, a.every, a.width)
    else:
        watch(a.video, a.out, a.fps, a.width)


if __name__ == "__main__":
    main()
