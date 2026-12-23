## 2.5 The senses layer

`scripts/watch.py` measures time, cuts, motion, sound and colour. `scripts/senses.py`
adds the senses it cannot: labelled voice, signed pan with confidence, zoom,
handheld energy, cut-on-beat, optional OCR and faces, craft numbers, accessibility
QC and cross-modal cut-to-audio alignment. Run it after `watch.py`:

    python3 scripts/watch.py in.mp4 --out watch/
    python3 scripts/senses.py in.mp4 --out watch/ --ocr --faces --lang eng

`senses.json` sits beside `timeline.json`. Read `gates` first. A false gate
forbids a whole class of sentence: `ocr` false means no quoted word, `faces`
false means no person count, `pan` false means no direction, `voice` false means
no sound claims at all.

v1.5 (2026-12-23): cuts from colour frame-difference, score-based voice
labelling, ffmpeg loudnorm loudness, working OCR (PP-OCRv4 direct on
onnxruntime) and faces (YuNet ONNX), still-path resolution and standalone
still extraction, full bench-field enforcement. Bench 5/5. Measured
numbers and limits are in SKILL.md's local amendment.
