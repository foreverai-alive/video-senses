# What the numbers mean

Every number in `report.md` and `timeline.json` is a measurement of the file,
not a judgement. Use the absolute scale below, then check the video against its
own median. A dark music video and a white product advert have different
"normal" brightness, and both can be right.

## Picture numbers (per shot)

| Field | How it is measured | Read it as |
|---|---|---|
| `motion` | mean absolute luma difference between frames, 0 to 1 | 0 to 0.006 still; 0.006 to 0.018 small; 0.018 to 0.055 clear movement; over 0.055 fast action, camera move or cut residue |
| `motion_level` | `low`, `medium`, `high` from the cut points above | compare shots inside one video first |
| `camera` | from the average and spread of frame-to-frame shift | "near static", "small movement only", "subject moves", "camera moves", "handheld" |
| `pan_px` | mean horizontal and vertical shift, in pixels of a 160 px wide frame, per shot | sign gives direction: positive x = content moves right, positive y = content moves down. The sign is a heuristic: confirm left or right on a `--at` strip. A flat or unrecognisable pair returns 0, 0 |
| `brightness` | mean luma 0 to 1 | under 0.08 near black; 0.2 to 0.35 dark; 0.35 to 0.55 balanced; 0.55 to 0.72 bright; over 0.72 high key |
| `light` | the word for brightness | use as the label in the reading |
| `contrast_sd` | spread of luma inside the shot | above 0.22 hard contrast (harsh or dramatic); below 0.10 flat, foggy or soft |
| `sharpness` | gradient energy, x 1e4 | high = detailed, in focus; very low = blur, fog, darkness, or an out-of-focus shot |
| `edge_density` | share of strong edges | high = busy frame or text; low = plain field, sky, wall |
| `focus_region` | which of 9 cells has the most motion | where attention goes when motion drives the shot. It does not see faces; your eye read wins. It reads `centre` when nothing moves |
| `flash_cut` | shot under 0.4 s | a flash cut: name it. A person feels it more than sees it |
| `hue`, `hue_name` | median dominant hue of the shot, in degrees | neutral means little colour (grey, black, white, brownish) |
| `saturation` | mean colour strength 0 to 1 | under 0.12 near monochrome; 0.12 to 0.3 muted; 0.3 to 0.5 normal; over 0.5 vivid or stylised |

Two extra numbers appear once per video, in `report.md` section 6:
`colourfulness` and the per-second brightness list. A colour that appears for
under 2 s is an accent, not a palette.

## Editing numbers (per video)

| Field | Meaning | Quick read |
|---|---|---|
| cuts per minute | shots per 60 s | under 6 slow; 6 to 15 documentary; 15 to 30 normal; 30 to 60 fast; over 60 montage |
| median shot | typical hold | see table in `human-eye.md` section 5 |
| shortest / longest | extremes | a shot under 0.4 s is a flash cut: name what is in it |
| `cut_on_sound` | a cut within 0.14 s of a detected onset | true = the edit follows the sound; if almost none are true, the rhythm is visual only |
| fast shots under 1 s | count | many = montage or hype |
| holds over 3 s | count | many = talk, observation, or slowness |
| chapters | runs of shots with similar light, hue and loudness | each chapter is one part of the story to summarise |
| `events` | fades to black and back, frozen pictures, one-frame flashes | read them in time order: they are the punctuation of the edit. A freeze or a fade is a deliberate stop, and a flash is a shock |

## Sound numbers

| Field | Meaning | Quick read |
|---|---|---|
| `peak_db`, `median_db` | loudest 10 ms and typical level | peak near 0 = hot master; peak under -12 = quiet file |
| `dynamics_db` | 95th minus 5th percentile of loudness | under 6 squashed, loud all the way; 10 to 20 natural; over 25 uneven (a file with long silences and loud moments) |
| `bed_guess` | a heuristic label for the sound | treat as a hint only. Voice and music can fool it. Confirm with what you hear described in captions, music credits or the picture |
| `speech_like_ratio` | share of time where 300 to 3400 Hz holds the energy | over 0.55 is speech-like; singing and some music also land here |
| `bpm_guess` | beat period from the onset pattern, folded into 70 to 200 | a guess. Use it to check a felt pulse, not to declare a song |
| `onsets_per_min` | sharp energy jumps per minute | over 20 = beat or edited hits; under 5 = smooth or sparse |
| `silences` | gaps of 0.4 s or more, 32 dB or more below the peak | any silence is a strong attention grab. List them in the reading |
| `spectral_balance` | energy share by band: sub-bass under 120 Hz, bass 120 to 300, voice 300 to 3400, presence 3.4 to 8k, air over 8k | voice band dominant = talk or a mid-heavy tone; sub-bass high = rumble, impact, music; air high = hiss, cymbal, sparkle |
| `spectral_centroid_hz` | brightness of the sound | under 800 dark or muffled; 800 to 2500 normal; over 3500 bright, thin, hissy or full of cymbal |
| `clipping_ratio` | share of samples at full scale | over 0.001 (0.1%) = audible distortion, an intentional loud master or a bad encode |

## How to turn numbers into a sentence

Bad: "The average loudness is -21 dB and the shot length is 3 seconds."

Good: "The video cuts every 3 seconds on a steady pulse. The sound stays flat
within 2 dB the whole time, so the pace comes from the cuts and the movement,
not from the sound."

Bad: "Brightness is 0.1."

Good: "Most of the video sits in the dark range. The one jump in brightness is
at 0:41, so something bright arrives there and the eye must look."

## When not to trust a number

- `bed_guess`, `bpm_guess` and `speech_like_ratio` are estimates from the
  spectrum. They cannot tell speech from singing, or a drum from a knock.
- `focus_region` follows motion, not faces or text.
- `camera` can be fooled by a large object crossing the frame, which looks
  like a pan.
- `hue_name` goes wrong on very dark or grey footage, where noise decides it.
- A cut can hide inside fast motion, and fast motion can be read as a cut.
  If cut count looks odd, run `--at` around the suspect time.
- A fade that never reaches black, a dissolve, and a white flash are only
  partly caught. Check a slow change with `--at` before you call it.
- The engine has no OCR and no face finder. Words, script, names and
  expressions come only from stills you open yourself.
