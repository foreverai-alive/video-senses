# Video Senses: watch a whole video the way a person does

Version 1.2 · any video file · ffmpeg + python3 + numpy · no GPU

A model cannot stream a video. This skill gives it the next best thing: a full
measurement of the file, the frames a person's eye would land on, and a fixed
procedure that turns those into one honest, continuous reading. The result is
not a frame-by-frame caption. It is what a person says after watching once:
the gist, the order of events, the pace, the sound, the peak, and the end.

MUST = no choice. SHOULD = default.

## 1. Setup

```bash
python3 -c "import numpy" || pip install numpy
ffmpeg -version || echo "install ffmpeg"
```

No ffmpeg and no root? `pip install imageio-ffmpeg`, then
`export FFMPEG=$(python3 -c "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())")`.
The script reads `$FFMPEG` and behaves the same. `ffprobe` is optional.
Pillow is optional and only labels contact sheets.

## 2. The watch, step by step

```bash
python3 scripts/watch.py VIDEO.mp4 --out watch/
```

Writes `watch/report.md`, `watch/timeline.json`, `watch/frames/shot-NN.jpg`,
`frames/notice-NN.jpg` (one per top noticed moment), `frames/event-NN.jpg` (one
per fade, freeze or flash), `frames/first.jpg`, `frames/last.jpg` and
`watch/sheet-01.jpg` and up.

1. **Read the header and section 1 of the report.** Length, picture, sound, cut
   rate, median hold. Describe nothing yet.
2. **Open the contact sheets in order, like a flip book.** This is your playback
   substitute. Get the gist of each shot from the tiles first.
3. **Read section 4 (sound) and the pace table, and the events line.** Sound is
   half of a video, and it is the half a frame-based model always misses. A
   fade, a freeze or a flash is a stop or a shock: read it with the shot around
   it, and open `frames/event-NN.jpg`.
4. **Read the notice list (section 5).** It is the ranked guess at what a person
   would mention. Verify each item on a still or a strip; do not trust it blind.
5. **Open the stills that matter**: first shot, last shot, `notice-NN.jpg`,
   `event-NN.jpg`, every chapter turn, and any shot with on-screen text. Use the
   nine slots.
6. **Re-look where it matters.** For fast action, faces, text and impacts, pull
   a quarter-second strip:

   ```bash
   python3 scripts/watch.py VIDEO.mp4 --at 42.5 --span 3 --out watch/
   ```

   It writes `watch/look/look-sheet.jpg` and prints local motion, brightness,
   pan and loudness. This is the closest thing to playback you have.
7. **Build the change map.** For each turn: what was, what becomes, and what
   that does to a viewer. A shot list says "cut at 3 s". The change map says
   "the crowd disappears and one face arrives, so the video gets personal."
8. **Write the reading** in the shape of section 9. Gist first, then chapters,
   then noticed moments, then craft, then honest gaps.
9. **Run the checks in section 8.** Fix failures before you send.

## 3. The six senses, and the rule for each

The engine measures; you sense. Each sense has a replacement rule, not a guess.

| Sense | Human version | Your version | Rule |
|---|---|---|---|
| Sight | continuous image | stills + light, colour, sharpness | gist on the first still, detail on the second look. Never describe a still you did not open |
| Motion | flow, direction, speed | `motion`, `camera`, `pan_px`, `focus_region`, strips | say who moves and which way. Never call a video "dynamic" without a number or a strip |
| Time | rhythm, acceleration | cut list, median hold, pace per 10 s, chapters | read pace changes, not pace alone: compare first third, middle, end |
| Sound | voice, music, impact, room | loudness curve, onsets, BPM guess, silences, bands | read sound with the picture. A silence and a cut must be read together |
| Attention | saccades, salience | `notice`, focus region, brightness and hue jumps | name where the eye lands first, and what the video hides |
| Memory | peak and end | first shot, last shot, loudest point, longest hold | the first and last 2 s carry more meaning than the middle. Spend looks there |

## 4. What makes a reading feel human

1. It starts with meaning: "A man tries to sell a fridge to a child", not
   "the file is 1920x1080, h264, 25 fps".
2. It reads change. Human vision sees deltas. Every paragraph names one change:
   light, place, who, pace, sound.
3. It has a body in it: "the cuts tighten to one per second as the music rises"
   beats "the average shot length is 1.1 s".
4. It notices sound: voice, silence, a hit, room tone, a stray noise.
5. It has expectation: "you expect the door to open; instead the frame holds on
   the empty chair". Prediction is the most human sense.
6. It has limits: "the last three shots are dark; I cannot tell who is there".
7. It is short. One viewing gives a gist, a few turns, a peak, an ending.

## 5. Reading one shot: the nine slots

1. **Gist** - one sentence. What this is.
2. **Eye lands on** - the first thing a person looks at, and why.
3. **Who and what** - people (number, dress, expression, gaze), objects, text.
4. **Place and frame** - in or out, day or night, wide or close, layout.
5. **Light and colour** - source and direction, hard or soft, warm or cold, the
   one accent colour. Use `light` and `hue_name` as a check, not as the answer.
6. **Motion** - what moves: subject, camera, or nothing. Direction and speed.
7. **Sound** - what plays under the shot, what arrives at its start.
8. **What changed from the last shot** - the delta. Readers value this most.
9. **Why the cut is here** - new information, reaction, time skip, emphasis,
   rhythm, a punchline.

Read in this order: gist of the whole video, then chapters, then each part,
then turns, then peak and end, then details, then gaps. A detail read before
the gist is a guess, and guesses read as errors.

## 6. Text, language and faces

- Read every visible word: captions, titles, signs, logos, phone screens,
  watermarks. Give the language and script (Latin, Devanagari, Tamil, Telugu,
  Bengali, Arabic, Han, and so on). If a caption does not match the mouth, it
  may be a translation; say so.
- Text that shows for under 0.3 s is a flash card. Quote what you can read; if
  not, say "a caption flashes at 0:12, not legible in the still".
- Face: gaze (at camera, at another person, off frame), brows, mouth, tension.
  Say what the face does, then what it suggests. Not "happy" but "a small
  closed-mouth smile, eyes down".
- Body: posture, hands, weight, distance, who is higher or larger, who is
  looked at. Reaction shots exist to tell you how to feel.

## 7. Numbers: what they mean

Picture (per shot). Use the absolute scale, then check the video against its own
median: a dark music video and a white advert have different "normal".

| Field | Read it as |
|---|---|
| `motion` 0-1 | under 0.006 still; 0.006-0.018 small; 0.018-0.055 clear movement; over 0.055 fast action or camera move |
| `camera` | near static, small movement only, subject moves, camera moves, handheld |
| `pan_px` | mean shift in pixels of a 160 px wide frame; positive x = content moves right |
| `brightness` | under 0.08 near black; 0.2-0.35 dark; 0.35-0.55 balanced; 0.55-0.72 bright; over 0.72 high key |
| `contrast_sd` | over 0.22 hard contrast; under 0.10 flat, foggy or soft |
| `sharpness`, `edge_density` | high = detailed or busy; very low = blur, fog, darkness |
| `focus_region` | motion focus, not faces. Your eye read wins |
| `saturation` | under 0.12 near monochrome; 0.12-0.3 muted; 0.3-0.5 normal; over 0.5 vivid |
| `cut_on_sound` | cut within 0.14 s of an onset. Few true = the rhythm is visual only |
| `flash_cut` | shot under 0.4 s. Name it: a flash cut is felt, not seen |
| `events` | fades to black, frozen pictures, one-frame flashes. Read them in order: they are the punctuation of the edit |

Editing (per video): under 6 cuts/min slow; 6-15 documentary; 15-30 normal;
30-60 fast; over 60 montage. A shot under 0.4 s is a flash cut: name it.
Many holds over 3 s = talk, observation or slowness.

Sound: `dynamics_db` under 6 = squashed, 10-20 natural, over 25 uneven. Any
silence of 0.4 s or more is a strong attention grab: list it. `voice_band_pct`
high = talk or a mid-heavy tone; `sub_bass_pct` high = rumble or impact;
`spectral_centroid_hz` under 800 dark, over 3500 bright or hissy.
`bed_guess`, `bpm_guess`, `focus_region` and `camera` are heuristics: they
cannot tell a cello from a motorbike, or speech from singing.

**Text and faces.** The engine has no OCR and no face finder. Language, script,
names and expressions come only from the stills you open. If a sign or a
caption is not legible in a still, write "illegible" and give the time. Do not
guess. `pan_px` direction is a heuristic: check left or right on a `--at` strip
before you say it.

Turn numbers into sentences. Not "loudness -21 dB, shot length 3 s", but "the
video cuts every 3 seconds on a steady pulse, and the sound stays flat within
2 dB, so the pace comes from the cuts and the movement".

## 8. Checks before you deliver

Hard rules:

- [ ] Every timecode exists in `shots` or `notice`, format `0:12.4`.
- [ ] Every visual claim points at a still or a measured field.
- [ ] Nothing invented: no brand, name, place or song that no still supports.
- [ ] `coverage.percent_visible` over 90, or the gaps are named in the reading.
- [ ] If `sound.has_audio` is false, the reading has no sound claims.
- [ ] Every guess carries "probably" and a reason.
- [ ] Every top `notice` item has a still within 0.6 s (`frames/notice-NN.jpg`).
- [ ] Every fade, freeze or flash in `events` is either read or called unread.
- [ ] The reading has the gist first. The shot table is evidence, not the report.
- [ ] Under 700 words for a video under 2 minutes. Long is not careful.

Sanity checks on the measurement:

- [ ] Shot count looks plausible for the duration. If not, re-look with `--at`.
- [ ] `light` words agree with the stills you opened.
- [ ] `bed_guess` agrees with the picture (mouths moving, captions, credits).
- [ ] A run of `cut_on_sound: true` matches a visible rhyme in the edit.

## 9. The deliverable

```markdown
# [File]: what this video is, in one viewing

**Facts:** length · picture · sound · shots · cuts/min · median shot
**Confidence:** high / medium / low, and why

## 1. The gist
Three sentences a person would say after one watch.

## 2. What the eye and ear did, in order
One paragraph per chapter: place, who, what changes, light, colour, sound, pace.
Give timecode ranges.

## 3. The moments a person would mention
Ranked, with timecodes, one line each. Take the top of `notice`.

## 4. How it is put together
Rhythm, picture, sound, attention, text on screen.

## 5. The change map
| At | What was | What becomes | Effect |

## 6. Predictions and turns
What a person expects after 10 s, and where the video meets or breaks it.

## 7. Honest gaps
What you could not see or hear, and what would settle each gap.
```

## 10. Limits and how to name them

- **Between stills.** Events shorter than the gap can be missed. Strips on
  important moments are the fix. Say when you used one.
- **Sound is measured, not heard.** The engine gives curves and bands, not
  instruments or words.
- **Identity.** No name, place or language unless the picture or text says so.
- **Sprinkle of error.** Fast motion can read as a cut, and a cut inside motion
  can hide. Check with `--at` before making a claim.
- **No words, no faces.** The engine cannot read text or find a face. All text
  and identity claims rest on stills you opened yourself.
- **Pan sign.** `pan_px` may point the wrong way; confirm on a strip.
- **Speed.** Auto fps is 25 up to 5 min, 12 up to 20 min, 6 above. Measured:
  60 s of 720p took 15 s (about 0.25 x realtime). For a long file use
  `--fps 4 --every 20` for the overview, then strips on the peak.

## 11. Quick reference

```bash
python3 scripts/watch.py in.mp4 --out watch/          # full watch
python3 scripts/watch.py in.mp4 --at 42.5 --span 3    # re-look at a moment (fast)
python3 scripts/watch.py in.mp4 --every 10            # overview stills only
python3 scripts/watch.py in.mp4 --fps 4 --width 640   # long file, fast
```

- Stills: one per shot at 25% into it, then one every 3 s or a quarter of the
  shot, whichever is longer. A long single take gets 4 or more looks.
- `report.md`: 1 rhythm, 2 shot list, 3 chapters, 4 sound, 5 noticed moments,
  6 colour, 7 stills, 8 your notes. `timeline.json`: the same, machine readable.
- One-line test of a good reading: a person who has not seen the video could
  describe it back, and a person who has seen it says "yes, that is what it was".

## Local amendment (installed 2026-12-23, S Reyan supplied files)

The v1.4 senses layer is installed alongside v1.2 watch.py: `scripts/senses.py`,
`checks/verify.py`, `bench/make-bench.sh` + `bench/expected.json`, and
`references/{senses-layer,traps,voice,pan}.md` + `references/commands.txt`.
Run order: watch.py, then senses.py (`--ocr --faces --lang eng`), write the
reading from `templates/reading.md`, gate with
`python3 checks/verify.py watch/reading.md --watch watch/ --spot 3`.
Read `gates` first; a false gate forbids that class of claim (see traps.md).
On this machine ffmpeg/numpy/Pillow are present; tesseract, pytesseract and
OpenCV are NOT, so OCR/faces gates stay false until installed — never quote
on-screen text or count people from senses output while those gates are false.
Use for INKPULSE/Rankers pre-upload QA, A/B cut comparison, and competitor
video readings. Bench clips are synthetic; build them only inside `bench/`.

### v1.5 improvement pass (2026-12-23, measured)

Bench went 2/5 -> 5/5. Changes, all in `scripts/senses.py` unless noted:

- **Cuts** now come from colour frame-difference + brightness spikes (was
  pan magnitude, which missed flashes and colour-only cuts). Prompt 17:
  22 -> 49 cuts (watch.py: 48). Rankers cat video: 11 (watch.py: 10).
  Bench: flash 0 -> 2, cut-on-beat 0 -> 8. The bench clip itself was also
  broken (0.32 s, no beat); `bench/make-bench.sh` now builds 9 x 0.5 s
  colour segments with a 120 bpm beep train, beat_fraction 1.0.
- **Voice**: score-based speech labelling + 0.31 s smoothing + gap-filling
  merge. Prompt 17 speech_share 0.0 -> 0.912 (about 151 wpm estimate);
  cat video 0.482; flite bench 0.0 -> 0.647; synthetic music-only and
  440 Hz tone controls stay 0.0. See references/voice.md.
- **Loudness**: ffmpeg loudnorm BS.1770 gated measurement (was a waveform
  diff pretending to be K-weighting). Prompt 17: -25.0/+1.5 -> -14.2 LUFS /
  -1.1 dBTP (ffmpeg reference -14.24/-1.09). Cat: -15.9/-1.0 (ref
  -15.87/-1.02). `accessibility.lufs_method` says which method ran; the
  fallback is a labelled RMS estimate. Freeze/black now measure actual
  near-identical/dark frames, not cut gaps.
- **OCR works**: PP-OCRv4 det/rec models run directly on onnxruntime
  (vendored, 95 MB total; the rapidocr package needs cv2, its models do
  not). Reads the HELLO flash card, INKPULSE karaoke captions (22 stills
  on prompt 17) and Rankers title/rank labels. ~1 s per still, capped at
  24 stills, blank/duplicate stills skipped.
- **Faces work**: YuNet ONNX (228 KB in `models/`) via onnxruntime, Haar
  fallback if OpenCV exists. Verified: 4 human faces on a chess contact
  sheet (cats not counted), 0 on prompt 17 / cat video / flat cartoon.
- **Stills**: watch.py relative still paths are resolved against the watch
  dir (v1.4 silently found none from another cwd); standalone senses
  extracts its own stills when no timeline exists.
- **Bench checker** enforces every expected field, including
  `beat_fraction_min` and `ocr_texts_min` (v1.4 ignored them).
- **verify.py** enforces T06 (second speaker), T07 (grade continuity vs
  skin_drift) and T08 (flash outside dense windows on long files), and
  warns when a quoted word is absent from OCR text or a person count
  exceeds detected faces.

Gates semantics unchanged: `ocr`/`faces` true only when the engine actually
ran on stills; false also when not requested (`--compare` runs neither).
Honest limits: speech_share is a heuristic (sung vocals and dense music
can still fool it; `speakers` counts pause-separated runs, not people);
YuNet misses flat cartoon faces; OCR garbles emoji/stylised text; beat
fraction is only meaningful when cuts were edited to a grid.
