# Reading one shot

A shot is one unbroken camera take. You get its still, its numbers, and the
numbers of the shot before it. Read it in the order a person would.

## The nine slots

Write these nine lines for every shot you describe. Skip a slot only if the
shot is under 0.5 s and use "too short to read" instead.

1. **Gist** - one sentence. What this is: "a man walks into a bright kitchen".
2. **Eye lands on** - the first thing a person looks at, and why (face, motion,
   text, light). Example: "his hands on the cup, the brightest thing in frame".
3. **Who and what** - people (number, age range, dress, expression, where they
   look), objects that matter, animals, text on screen.
4. **Place and frame** - inside or outside, day or night, wide or close, the
   layout (left, right, centre), how much of the body is in frame.
5. **Light and colour** - main light source and direction, hard or soft, warm or
   cold, the one accent colour. Use the measured `light` and `hue_name` as a
   check, not as the answer.
6. **Motion** - what moves: the subject, the camera, or nothing. Direction and
   speed in plain words. Use `motion_level`, `camera`, `pan_px`.
7. **Sound** - what plays under this shot, and what comes in at its start.
   Use `loud_db`, `cut_on_sound`, the loudness curve, silence list, bed guess.
8. **What changed from the last shot** - the delta: place, subject, light,
   colour, pace, sound. This line is the one readers value most.
9. **Why the cut is here** - the editor's job: new information, reaction,
   time skip, emphasis, rhythm, a punchline.

## Text on screen and language

- Read every word you can see: captions, subtitles, titles, signs, logos, phone
  screens, slates, watermarks, licence plates.
- Give the language and the script (Latin, Devanagari, Tamil, Telugu, Bengali,
  Arabic, Han, and so on). If a caption is present, say if it matches the
  likely spoken language or is a translation.
- Text that appears for under 0.3 s is a flash card. Say "flashes for one or
  two frames" and quote what you can read. If you cannot read it, say so.
- If text is cut by the frame edge or blurred by motion, write only the part
  that is legible and mark the rest `[...]`.

## Reading faces and bodies (the empathy channel)

- Face: gaze direction (at camera, at another person, off frame), brows, mouth,
  tension. Say what the face does, then what it suggests. Do not stop at
  "happy": say "a small closed-mouth smile, eyes down".
- Body: posture, hands, weight, distance to the other person, who has power in
  the frame (who is higher, who is larger, who is looked at).
- Reaction shots exist to tell you how to feel. Read the reaction to the event
  it follows.

## Motion in words

| Measured | Say |
|---|---|
| `near static` + high sharpness | "a held shot, nothing moves" |
| `subject moves, camera holds` | "the camera waits, the subject crosses frame" |
| `camera moves (pan or tilt)` | "the camera follows / sweeps left to right" |
| `handheld or shaking camera` | "the camera is handheld, the frame shakes with the step" |
| high `motion` without pan | "cut inside a cut, or a very fast action beat" |
| sudden bright frame with high motion | "flash, explosion or light hit" |

## What invalidates a reading

- Saying what usually happens in this kind of video instead of what this still
  shows. This is the most common failure. Check every claim against a pixel.
- Naming a brand, a person, a place or a song that is not readable. Say
  "a red can with a white ribbon" if the label is not clear.
- Calling static text "talking". If no mouth moves and no caption changes, it
  may be a voice over or on-screen text only.
- Turning the shot list into the report. The shot list is evidence. The report
  is the event.

## Worked example (still, then numbers)

Still: a close shot of a woman in a grey coat on the left third of the frame,
looking down at a phone that lights her face. The background is a wet street at
night, out of focus. A red bus sign glows in the top right corner.

Measured: `light` dark, `hue_name` azure with a red accent, `motion` low,
`camera` near static, `focus_region` centre-left, `loud_db` -31, silence
before the shot, `cut_on_sound` false.

Reading:

> **Gist:** a woman alone at a night bus stop, reading her phone.
> **Eye lands on:** the lit phone and her face.
> **Who and what:** one woman, about thirty, grey coat, frown of
> concentration, phone in both hands.
> **Place and frame:** street at night, close shot, subject left, background
> blurred, street light reflections on wet ground.
> **Light and colour:** blue night light, one warm face light from the phone,
> one red accent from the sign. Cold and quiet.
> **Motion:** almost none; her thumbs move; camera is steady.
> **Sound:** the last two seconds of silence, then a soft street hum.
> **Change:** from the wide street shot before it, the frame closes from a
> crowd of lights to one face.
> **Why the cut is here:** to make a big city feel like one person.
