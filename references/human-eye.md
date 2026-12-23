# How a person watches a video (and how to copy it without playback)

A person does not see "frames". A person gets one continuous flow of light and
sound, and the body does most of the work before the mind writes a sentence.
This file lists what a person actually gets, what is lost when a model only
sees separated frames, and the rule that replaces each loss.

Numbers below are approximate, taken from eye-tracking and attention research
on film viewing. They are guidelines, not measurements of your file. The
script measures the real numbers for your file.

## 1. The six channels a person watches with

| Channel | What a person gets in playback | What a frame dump loses | What to do instead |
|---|---|---|---|
| Gist | Scene type, place, number of people, mood in about 300 ms, before any detail | Nothing, a still has this | Read the first still of each shot for gist alone. Write one sentence. Then look again for detail |
| Change | You notice what changes, not what is there | Everything that happens between frames | Compare shot N with shot N-1, and the first frame of a shot with its last |
| Motion | Direction, speed, who starts moving, who reacts; a moving thing wins attention | Frozen poses, no vector | Use `motion`, `pan_px`, `camera`, `focus_region` from `timeline.json`, then confirm on a `--at` strip |
| Sound | Voice, music, silence, impact; sound tells you what is off screen and what to feel | Nothing at all | Read the loudness curve, onsets, silences and bed guess. Sound and picture must be read together, shot by shot |
| Rhythm | Cut spacing, speed of movement, beat; the body feels pace | Only per-shot durations, if measured | Read cut rate, median hold, pace table per 10 s |
| Prediction | You guess the next beat, then feel right or wrong | No prediction possible | Say what you expected at each turn, then what the video did |

## 2. Where the eyes go

- Saccades about 3 to 4 per second. Each fixation lasts about 200 to 350 ms.
- At a cut, the eyes land near the centre first, then go to the strongest
  thing: a face, a moving object, the brightest area, on-screen text, a hand.
- Motion onset and a new object beat brightness and colour in the competition
  for attention.
- Faces win over everything. Eyes and hands carry intent. If a still shows a
  face, read the face before the background.
- People look at what the camera pushes toward: a pan, a zoom, a shallow focus.

Rule for the model: in each still, name the one place your eye lands first,
then the second, then the rest. The script's `focus_region` is the measured
guess at that place. If your eye and `focus_region` disagree, say so and keep
your own read, because you are the one looking at the picture.

## 3. What a person does NOT do

- A person does not describe every frame. Most of the flow is skipped.
- A person does not read a shot as a list of objects. A person reads an event.
- A person does not remember details after one viewing. A person remembers the
  gist, the peak, and the last thing seen (peak-end rule, primacy and recency).
- A person cannot see a detail that was never in frame. Never invent one.

## 4. The change model: read the delta, not the state

Human vision is built for change. Use this rule on every pair of shots:

1. What stayed the same? (place, colour, subject, camera)
2. What changed? (who, where, light, colour, speed, sound, text)
3. Did the change match what you expected? If not, that is the video's effect.

A video with no change is a still picture with a clock on it. Say so.

## 5. The rhythm model: time as a sense

The body reads the cut spacing like a heartbeat.

| Median shot | What it feels like | Typical content |
|---|---|---|
| over 8 s | slow, observational, tense or calm | slow cinema, nature, a single take |
| 4 to 8 s | steady, documentary | interview, tutorial, explainer |
| 2.5 to 4 s | normal, "invisible" editing | vlogs, news, most YouTube |
| 1.2 to 2.5 s | quick, energetic | music video, sport, advert |
| under 1.2 s | fast, aggressive, montage | action, trailer, hype edit |

Acceleration (cuts getting shorter) reads as rising tension. A single very long
hold after fast cuts reads as a landing, a shock, or a real-time moment.

## 6. The sound model: what a person hears

- Voice: about 4 to 6 syllables per second in normal speech. Loudness moves
  with emotion. A pause before a word makes that word important.
- Music: a steady beat between 70 and 140 BPM feels like a pulse. Onsets on the
  cut make the edit feel tight.
- Silence: a sudden drop of 15 dB or more grabs attention harder than a loud
  moment. Check silences before you call a video calm.
- Ambience: room tone and wind place the scene. No room tone makes a scene
  feel dead or artificial.
- Off-screen sound makes a person turn attention to the edge of the frame. Note
  any sound with no visible source.

## 7. The memory model: what to report

A person who watched once reports:

1. Gist and feeling.
2. The order of the few big turns.
3. The peak moment.
4. The last moment.
5. What they expected and got.

That is the shape of a good "watch report". A shot-by-shot inventory is not a
watch. It is a transcript.

## 8. The honest limits of sparse looking

A model that reads stills is missing:

- sub-frame motion (a blink, a muzzle flash, a ball leaving frame)
- speed and direction of small objects
- sound that is not loud enough to move the curve
- events inside a shot that do not change the light or the frame much

Name these limits in the report. Then spend `--at` passes on the moments where
they matter: impacts, gestures, text, faces, and the peak.

## 9. Sampling budget (how many looks a person's attention buys)

A person's attention is not uniform. Spend looks the same way:

- 1 still per shot is the minimum, taken at about 25% into the shot.
- Add 1 more in shots over 3 s, at about 70% (the "second beat").
- Add a `--at` strip (0.25 s steps) for any shot with fast action, a face
  close-up, on-screen text, or a cut on sound.
- Add a strip for the first 2 s and the last 2 s: those are the two moments
  people remember.
- Never spend more than about 40 stills on a 60 s video. The eye does not.
