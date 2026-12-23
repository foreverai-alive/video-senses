# timeline.json

One file, written by `scripts/watch.py`. Read it with a JSON reader, not by
guessing. Times are seconds from the start of the file.

```json
{
  "meta": {
    "file": "clip.mp4", "path": "/abs/clip.mp4",
    "duration": 12.0, "width": 640, "height": 360, "fps": 25.0,
    "video_codec": "h264", "audio_codec": "aac",
    "sample_rate": 44100, "channels": 2, "size_mb": 0.41
  },
  "sight": {
    "analysis_fps": 25.0,
    "brightness_median": 0.46,
    "sharpness_median": 120.4,
    "note": "per-frame arrays are not stored; rerun with --at to re-look"
  },
  "sound": {
    "has_audio": true,
    "duration": 12.0, "peak_db": -17.6, "median_db": -20.7, "dynamics_db": 2.5,
    "silences": [{"start": 4.0, "end": 5.2}],
    "onsets_count": 16, "onsets_per_min": 80.0, "bpm_guess": 121.0,
    "loudness_curve": [{"t": 0.0, "db": -21.0}],
    "spectral_balance": {"sub_bass_pct": 1.6, "bass_pct": 3.7,
      "voice_band_pct": 93.2, "presence_pct": 1.6, "air_pct": 0.0},
    "spectral_centroid_hz": 600, "speech_like_ratio": 0.22,
    "clipping_ratio": 0.0, "bed_guess": "tone, ambience or room noise, no clear voice or beat"
  },
  "cuts": [3.0, 6.0, 9.0],
  "shots": [
    {
      "id": 1, "in": 0.0, "out": 3.0, "dur": 3.0,
      "motion": 0.0113, "motion_level": "low", "camera": "small movement only",
      "pan_px": [0.3, 0.7], "brightness": 0.463, "light": "mid / balanced",
      "contrast_sd": 0.19, "sharpness": 210.5, "edge_density": 0.28,
      "focus_region": "centre", "hue": 30, "hue_name": "orange",
      "saturation": 0.62, "loud_db": -21.1, "cut_on_sound": false,
      "flash_cut": false, "still_at": 0.75
    }
  ],
  "chapters": [
    {"id": 1, "in": 0.0, "out": 6.0, "shots": 2, "cut_rate_per_min": 20.0,
     "median_shot": 3.0, "avg_motion": 0.0075, "light": "mid / balanced",
     "hue_name": "red", "avg_loud_db": -21.1}
  ],
  "events": [
    {"t": 3.0, "kind": "fade to black", "detail": "picture goes black for 1.00 s"},
    {"t": 4.0, "kind": "fade from black", "detail": "picture returns after 1.00 s of black"}
  ],
  "notice": [
    {"t": 0.0, "shot": 1, "why": "first frame (the hook)", "weight": 3.0}
  ],
  "colour": {"per_second": [
    {"t": 0, "brightness": 0.42, "saturation": 0.7, "dominant_hue": 30,
     "colourfulness": 0.31}
  ]},
  "stills": [
    {"file": "frames/shot-01.jpg", "t": 0.75, "shot": 1},
    {"file": "frames/notice-00.jpg", "t": 0.75, "shot": 1, "notice": true},
    {"file": "frames/event-00.jpg", "t": 3.0, "shot": 0, "event": "fade to black"}
  ],
  "sheets": ["sheet-01.jpg"],
  "coverage": {"percent_visible": 100.0, "max_gap_s": 1.5, "gaps": []}
}
```

## Field groups and how to use them

| Group | Use |
|---|---|
| `meta` | state the technical facts in the report header. Check `fps` and `duration` before you timecode anything |
| `sight` | one-line sanity check on exposure and focus across the file |
| `sound` | read with the picture, shot by shot. `bed_guess` is a hint |
| `cuts` | the exact edit points. Use them as timecodes for your reading |
| `shots` | the main table. `still_at` tells you where the still came from |
| `chapters` | summarise the story part by part, not shot by shot |
| `notice` | the ranked list of moments a person would mention. Start your reading here. The top 8 have a still (`frames/notice-NN.jpg`) |
| `events` | fades to black, frozen pictures and one-frame flashes, in time order. The first 6 have a still (`frames/event-NN.jpg`) |
| `colour.per_second` | one row per second: brightness, saturation, dominant hue, colourfulness |
| `stills` | relative paths under `--out`. Open each one before you write. A long shot gives `shot-03a.jpg`, `shot-03b.jpg` and so on. `notice: true` marks a noticed moment, `event` names a fade, freeze or flash |
| `sheets` | contact sheets: 4 columns, 16 shots per image, timestamp under each tile |
| `coverage` | the share of running time that has a still less than 20 s away. It counts every still, including `notice` and `event` stills. `max_gap_s` is the worst gap. Runs of 20 s or more with no still are listed in `gaps` |

## Rules for using the file

1. Quote times from `shots` or `notice`, never from memory. Format `m:ss.s`.
2. If `coverage.percent_visible` is under 90, run `--at` on the gaps before you
   write anything about them, or say that part was not seen.
3. If `sound.has_audio` is false, do not describe sound at all. Read it as a
   silent film.
4. `shots[].id` is 1-based and matches the still file name `shot-NN.jpg`.
