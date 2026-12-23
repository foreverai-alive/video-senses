# Failure traps and their countermeasures

Each trap has an id. `verify.py` fails a reading that triggers one.

| id | Trap | Countermeasure |
|---|---|---|
| T01 | Quoted word with `ocr` gate false | install tesseract + pack, or remove the quote |
| T02 | Person count with `faces` gate false | install opencv, or write "a person" without a number |
| T03 | Pan direction below `PAN_CONF_MIN` | write "camera moves", not "pans left" |
| T04 | wpm stated as a measurement | write "about N wpm" |
| T05 | cut-on-beat with no music | say "cuts are regular", not "on the beat" |
| T06 | speaker split on single-speaker file | check `speakers` length before naming a second voice |
| T07 | grade continuity across a scene change | check `skin_drift` between adjacent stills only |
| T08 | long-file flash claimed outside a dense window | check `dense_windows` covers the timecode |
| T09 | name or place with no `[S]`/`[N]`/`[L]` | open the still, tag it |
| T10 | chapter under 8 s used to buy `[?]` budget | merge short chapters |

Enforcement (v1.5, 2026-12-23): T01-T10 are all checked in verify.py.
T06 fails a second-speaker claim when `voice.speakers` has <= 1 run; T07
fails a grade/colour continuity claim when skin_drift is missing or warns;
T08 fails a flash timecode outside `dense_windows` on files over 300 s
(plus the older coverage check). Two warnings were added: a quoted word
absent from OCR text, and a person count above the max faces detected in
any still. Warnings do not fail the gate — OCR and YuNet both miss things —
but they must be resolved against the still before delivery.
