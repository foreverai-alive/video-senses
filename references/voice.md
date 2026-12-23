# Reading the voice numbers

`senses.py` labels every 10 ms frame `speech`, `music`, `silence` or `noise`,
then merges runs shorter than 0.3 s. Read `speech_share` first.

## The numbers

| Field | Meaning | Read it as |
|---|---|---|
| `speech_share` | share of running time labelled speech | under 0.10 sparse; 0.10-0.35 normal; over 0.50 wall-to-wall talk |
| `words_per_min` | syllables / syllables_per_word / speech minutes | **estimate only**, always write "about N wpm" |
| `speakers` | runs split on silences longer than 1.2 s | a hint, never a count of people |
| `segments` | label runs in time order | the shape of the soundtrack |

## Syllables per word

The constant is per language: `eng` 1.40, `hin` 1.85, `tam` 1.90, `cmn` 1.45,
`jpn` 1.65, `ara` 1.90, `default` 1.55. Pass `--lang` to set it. Wrong language,
wrong number. Always state wpm as a range, not a point.

## What this cannot hear

Sung vocals read as speech. Speech over a music bed splits wrongly. Whispered or
shouted speech falls outside 300-3400 Hz. Tonal languages break the ZCR and
flatness thresholds. Diarization is energy-based, not speaker identity.

## v1.5 labelling (2026-12-23)

Each active 10 ms frame scores speech points: spectral flatness
0.015-0.50, zero-crossing rate 0.015-0.30, normalised spectral flux
> 0.035, 300-3400 Hz band power ratio > 0.06, spectral centroid > 220 Hz.
Score >= 4 is speech, unless the frame is tone-like (flatness < 0.015 and
flux_norm < 0.02), which is music outright. Labels are smoothed over
0.31 s; segments fill gaps up to 0.4 s and drop fragments under 0.25 s.

Measured: flite bench speech_share 0.647 (expected ~0.7), INKPULSE prompt
17 (Kokoro over funk) 0.912 at about 151 wpm, Rankers cat narration 0.482,
synthetic bass/chord/hat music 0.0, 440 Hz tone 0.0. v1.4 reported 0.0 for
all narrated files because its music rule overrode speech and its merge
dropped every run under 0.3 s.

`speakers` is still pause-separated speech runs, not people: the cat video
reports 6 runs for one narrator. Never read it as a headcount.
