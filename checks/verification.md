# Check before you deliver a reading

Run this list after you write. Fix what fails. Do not deliver a reading that
fails a hard rule.

## Hard rules

- [ ] Every timecode exists in `shots` or `notice`, and uses the format `0:12.4`.
- [ ] Every visual claim can be pointed at a still file or a measured field.
- [ ] Nothing is invented: no brand, name, place, language or song that no still
      shows and no measurement supports.
- [ ] `coverage.percent_visible` is over 90, or the gaps are named in section 7.
- [ ] If `sound.has_audio` is false, the reading contains no sound claims.
- [ ] The word "probably" marks every guess, and the guess has a reason.
- [ ] No still is described that you did not open.
- [ ] The reading has the gist first. The shot table is evidence, not the report.

## Sanity checks on the measurement itself

- [ ] `shots` count looks plausible for the duration (a 30 s talking head is not
      40 shots). If not, rerun `--at` around a suspect cut.
- [ ] Median brightness and the darkest/brightest stills agree with the words
      `light` in the table.
- [ ] `bed_guess` agrees with what the sound actually contains. If it says
      "speech" but there is no mouth moving and no caption changing, say
      "voice over" or "unclear" instead.
- [ ] `bpm_guess` is within 70 to 200. Treat it as a hint only.
- [ ] A run of `cut_on_sound: true` matches a visible rhyme in the edit.

## Style checks (a person's reading, not a database dump)

- [ ] First sentence is one sentence. It names the thing, not the codec.
- [ ] The order section reads as a story: "first ... then ... until ...".
- [ ] Each paragraph has at least one detail only this video has.
- [ ] No paragraph is a copy of a table row.
- [ ] Under 700 words for a video under 2 minutes. Long is not the same as careful.
- [ ] Section 7 is honest. It costs nothing to say what you could not see.

## Time budget

| Video length | Stills to open | Minutes of work |
|---|---|---|
| under 30 s | all shots + first/last | 5 |
| 30 s to 3 min | all shots, plus 3 to 6 look strips | 10 |
| 3 to 15 min | all shots via contact sheets, strips on the peak | 15 |
| over 15 min | sample by chapter, strips on the top 10 notice items | 20 |

If the budget is smaller, cut the detail, not the honesty: say which parts you
sampled and which you skipped.
