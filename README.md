# Video Senses

Watch a whole video the way a person does — measured, not guessed.

Video Senses is an agent skill (plus standalone Python tools) that turns a
video file into an honest, evidence-tagged reading: gist, shot list,
chapters, sound, noticed moments, and explicit gaps. Every claim in the
reading must point at a still or a measured field, and a verification gate
fails readings that claim more than the measurements support.

## What it measures

- **Picture** — shots/cuts, motion, camera movement (pan/tilt/zoom/handheld
  with confidence), brightness, colour, sharpness, freeze/flash/fade events,
  contact sheets and stills.
- **Sound** — loudness (BS.1770 gated LUFS via ffmpeg loudnorm), dynamics,
  silences, onsets, speech/music/silence labelling, speech share, estimated
  words per minute, cut-on-beat fraction.
- **Text & faces (optional)** — OCR of on-screen text (PP-OCRv4 models on
  onnxruntime) and face detection (YuNet), each behind a *gate*: if the
  sense did not run, the reading may not quote text or count people.
- **Craft & accessibility** — freeze/black-frame detection, true peak,
  cross-modal cut-to-audio alignment, dense windows for long files.

## Quick start

Requirements: Python 3, ffmpeg/ffprobe, numpy, Pillow.
Optional (OCR + faces): `onnxruntime`, `rapidocr-onnxruntime` — see
`requirements.txt`. The YuNet face model lives in `models/`.

```bash
# 1. Measure time, cuts, motion, sound and colour
python3 scripts/watch.py in.mp4 --out watch/

# 2. Add voice, pan/zoom, beat, OCR and faces
python3 scripts/senses.py in.mp4 --out watch/ --ocr --faces --lang eng

# 3. Write watch/reading.md from templates/reading.md, then gate it
python3 checks/verify.py watch/reading.md --watch watch/ --spot 3
```

Compare two cuts of the same edit:

```bash
python3 scripts/senses.py cut-a.mp4 --compare cut-b.mp4
```

## Calibration bench

Five synthetic clips with known answers (static, pan, cut-on-beat, speech,
flash card). Current version passes 5/5.

```bash
cd bench && bash make-bench.sh && cd ..
python3 scripts/senses.py --bench bench/
python3 scripts/senses.py --selftest   # pan sign/confidence calibration
```

## The gate idea

`senses.json` carries `gates` (`ocr`, `faces`, `pan`, `voice`). A false gate
forbids a whole class of sentence: no quoted word without OCR, no person
count without face detection, no pan direction below confidence, no
words-per-minute stated as a measurement. `checks/verify.py` enforces this
plus the failure traps in `references/traps.md`.

## Layout

| Path | What |
| --- | --- |
| `SKILL.md` | Agent skill instructions (the reading procedure) |
| `scripts/watch.py` | Core measurement: timeline, stills, contact sheets |
| `scripts/senses.py` | Voice, motion, beat, OCR, faces, craft, bench, compare |
| `checks/verify.py` | Delivery gate for a reading |
| `templates/reading.md` | Reading template with evidence tags |
| `references/` | Measurement, voice, pan, traps and schema notes |
| `bench/` | Synthetic calibration clips + expected answers |
| `examples/` | Example reading |

## Honest limits

Speech share is a heuristic (sung vocals and dense music can fool it);
speaker counts are pause-separated runs, not people; flat cartoon faces are
missed by the face detector; OCR garbles emoji and heavily stylised text;
beat fraction is only meaningful for grid-edited cuts. The reading format
requires these gaps to be named, not hidden.

## Version

v1.5 — cut detection, speech labelling, loudness, OCR/faces and the verify
gate were rebuilt and bench-proven (2/5 → 5/5) against synthetic clips and
real short-form videos.
