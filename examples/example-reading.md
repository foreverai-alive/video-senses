# Worked example

The file here is a synthetic 12 s test clip (four generated scenes, tone then
noise). It is used because it has known cuts at 3, 6 and 9 s. The point of the
example is the method, not the content.

## 1. The command

```bash
python3 scripts/watch.py test.mp4 --out watch/
```

Output:

```
watching test.mp4: 0:12.000, 640x360 @ 25.0 fps
  decoded 300 frames at 25.0 fps
  shots: 4  chapters: 3  onsets: 1
  stills: 6  sheets: 1
  coverage: {"percent_visible": 100.0, "max_gap_s": 3.0, "gaps": []}
```

## 2. What the measurement said (excerpt)

| # | In | Dur | Motion | Camera | Light | Colour | Focus | Sound |
|---|---|---|---|---|---|---|---|---|
| 1 | 0:00.0 | 3.00 | low 0.011 | small movement only | mid | orange | centre | -21.1 dB |
| 2 | 0:03.0 | 3.00 | low 0.004 | near static | mid | red | bottom right | -21.1 dB |
| 3 | 0:06.0 | 3.00 | low 0.003 | near static | mid | green | bottom right | -19.3 dB |
| 4 | 0:09.0 | 3.00 | low 0.006 | near static | mid | red | bottom centre | -19.3 dB |

- Cut rate 20 per minute, median shot 3.0 s, every cut exactly 3 s apart.
- Sound: flat at about -21 dB for 12 s, dynamics 2.5 dB, no silences of 0.4 s,
  no clear beat, no voice-like structure. This is a steady tone, not speech.
- Cuts on a sound: none. The rhythm is entirely visual.
- Colour: amber and red, one green section; saturation high in every scene.

## 3. The reading a person would give

> **Gist:** a 12 second technical test pattern clip. Four flat, bright scenes
> change on a strict three second clock while a steady tone plays under them.
>
> **What the eye and ear did:** the first scene is a moving set of colour bars,
> and the eye follows the diagonal line that crosses frame. At 0:03 the frame
> becomes a still colour-bar chart, so the movement stops but the colour gets
> louder. At 0:06 a flat green field removes every detail at once, which reads
> as a reset. At 0:09 the bars return with a number counter, and motion comes
> back with them.
>
> **Moments a person would mention:** 0:03, the movement stops; 0:06, the green
> reset; 0:09, the count starts again.
>
> **How it is put together:** the cut rate is a metronome, 20 cuts per minute,
> with no sound support. The light never changes and the tone never changes, so
> there is nothing for a viewer to feel except the colour change. As a viewing
> experience it is flat. As a test signal it is exact.
>
> **Change map:** movement to stillness at 0:03; detail to plain field at 0:06;
> plain field back to busy frame at 0:09.
>
> **Honest gaps:** the numbers in the top left corner of the test pattern are
> too small to read in the stills. There is no real subject, so nothing is said
> about people, place or intent, because none exist.

## 4. What the example shows about the method

- The measured cut list and the stills agreed, so the reading needed no
  correction. When they disagree, the stills win and you say so.
- The engine said "tone, ambience or room noise, no clear voice or beat". The
  reading used that to avoid inventing a narrator or a song.
- The script did not say "flat and exact". That sentence came from comparing the
  numbers (equal shot lengths, equal loudness, no onsets) with the stills.
- The colours named in the reading come from the stills, not from `hue_name`.
  `hue_name` said orange and red; the picture showed full colour bars.

## 5. The same loop on real footage

1. Sheets, in order, for gist.
2. Chapter table for parts.
3. Notice list for candidates.
4. Stills, nine slots each, for detail.
5. `--at` strips on the peak, the first 2 s and the last 2 s.
6. Change map, then reading, then `checks/verification.md`.
