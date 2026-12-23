#!/usr/bin/env python3
"""verify.py - delivery gate for a Video Senses reading. Version 1.5.

  python3 checks/verify.py watch/reading.md --watch watch/ --spot 3

Exit 0 = pass, 1 = fail. Prints every failure with the trap id it maps to.
"""
import argparse
import json
import random
import re
import sys
from pathlib import Path

TAG = re.compile(r"\[(S\d+|N\d+|L\d+(?:\.\d+)?|M|\?)\]")
TIMECODE = re.compile(r"\b\d+:\d{2}(?:\.\d)?\b")
CHAPTER = re.compile(r"^###\s+(\d+:\d{2})\s*-\s*(\d+:\d{2})", re.M)
QUOTED = re.compile(r"\"([^\"]{2,40})\"|'([^']{2,40})'")
PERSON_WORDS = re.compile(r"\b(one|two|three|four|five|six|seven|eight|nine|ten|"
                          r"\d+)\s+(people|persons?|faces?|men|women)\b", re.I)

def mc(s: str) -> float:
    m, sec = s.split(":")
    return int(m) * 60 + float(sec)

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("reading", type=Path)
    ap.add_argument("--watch", type=Path, default=Path("watch"))
    ap.add_argument("--spot", type=int, default=0)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    text = a.reading.read_text(encoding="utf-8")
    tl_p = a.watch / "timeline.json"
    sn_p = a.watch / "senses.json"
    tl = json.loads(tl_p.read_text(encoding="utf-8")) if tl_p.exists() else {}
    sn = json.loads(sn_p.read_text(encoding="utf-8")) if sn_p.exists() else {}
    gates = sn.get("gates", {})
    fails, warns = [], []

    def fail(trap, msg):
        fails.append(f"[{trap}] {msg}")

    # 1. every timecode exists
    known = set()
    for s in tl.get("shots", []):
        # watch.py v1.2 writes in/out/still_at, not t (patched 2026-12-23)
        for k in ("t", "in", "out", "still_at"):
            if s.get(k) is not None:
                known.add(round(float(s[k]), 1))
    for n in tl.get("notice", []):
        known.add(round(float(n.get("t", 0)), 1))
    for tc in TIMECODE.findall(text):
        if round(mc(tc), 1) not in known and not any(
                abs(round(mc(tc), 1) - k) < 0.3 for k in known):
            fail("T09", f"timecode {tc} not in shots or notice")

    # 2. tags exist and are well formed
    tags = TAG.findall(text)
    if not tags:
        fail("T09", "no evidence tags in the reading")
    if "[?]" in text.split("## 7")[0] and text.count("[?]") > 2:
        fail("T09", "more than two [?] outside section 7")

    # 3. gates
    if not gates.get("ocr", False):
        for q in QUOTED.findall(text):
            word = q[0] or q[1]
            if not re.search(r"(part|chapter|section|shot|sense)", word, re.I):
                fail("T01", f"quoted text \"{word}\" with ocr gate false")
                break
    if not gates.get("faces", False):
        m = PERSON_WORDS.search(text)
        if m:
            fail("T02", f"person count \"{m.group(0)}\" with faces gate false")

    # 4. pan direction
    if not gates.get("pan", True):
        if re.search(r"\b(pan(s|ned|ning)?|tilt(s|ed|ing)?)\s+(left|right|up|down)\b",
                     text, re.I):
            fail("T03", "pan direction stated with pan gate false")

    # 5. wpm must be called an estimate
    if sn.get("voice", {}).get("words_per_min"):
        if re.search(r"\b\d+\s*(wpm|words per minute)\b", text, re.I) and \
           not re.search(r"estim|rough|approx|about", text, re.I):
            fail("T04", "wpm stated as a measurement")

    # 6. beat
    beat = sn.get("beat", {})
    if not beat.get("available", False):
        if re.search(r"\b(on|to)\s+the\s+beat\b", text, re.I):
            fail("T05", "cut-on-beat claimed with no music")

    # 7. chapter floor
    for m in CHAPTER.finditer(text):
        if mc(m.group(2)) - mc(m.group(1)) < 8.0:
            fail("T10", f"chapter {m.group(1)}-{m.group(2)} under 8 s")

    # 8. coverage
    cov = tl.get("coverage", {})
    if cov.get("percent_visible", 100) < 90:
        if "## 7" not in text and "gap" not in text.lower():
            fail("T08", "coverage under 90 and no gaps named")

    # 8b. T06 speaker split: naming a second voice needs >= 2 speaker runs
    speakers = sn.get("voice", {}).get("speakers", [])
    if len(speakers) <= 1 and re.search(
            r"\b(second|another|other)\s+(speaker|voice|narrator)\b"
            r"|\btwo\s+(speakers|voices|narrators)\b"
            r"|\bspeaker\s*(2|two)\b|\bthey\s+(argue|debate|converse)\b",
            text, re.I):
        fail("T06", f"second speaker claimed but speakers={len(speakers)}")

    # 8c. T07 grade continuity: claim needs skin-drift data with no warnings
    if re.search(r"\b(grade|grading|colou?r)\b[^.]{0,40}"
                 r"\b(consistent|continuous|continuity|unchanged|same|stable)\b"
                 r"|\bconsistent\b[^.]{0,40}\b(grade|grading|colou?r)\b",
                 text, re.I):
        drift = sn.get("craft", {}).get("skin_drift", [])
        if not drift:
            fail("T07", "grade continuity claimed with no skin_drift data")
        elif any(d.get("warn") for d in drift):
            worst = max(d.get("drift", 0) for d in drift)
            fail("T07", f"grade continuity claimed but skin drift warns "
                        f"(worst {worst})")

    # 8d. T08 flash claim on a long file must sit inside a dense window
    duration = sn.get("meta", {}).get("duration") or tl.get("meta", {}).get("duration", 0)
    dense = sn.get("dense_windows", [])
    if duration and duration > 300 and dense:
        for m in re.finditer(r"flash[^.]{0,60}?(\d+:\d{2}(?:\.\d)?)",
                             text, re.I):
            t = mc(m.group(1))
            if not any(w[0] - 0.3 <= t <= w[1] + 0.3 for w in dense):
                fail("T08", f"flash at {m.group(1)} outside dense windows "
                            f"on a {duration:.0f}s file")

    # 8e. cross-checks (warnings, not failures): quoted words should appear
    # in OCR text; person counts should not exceed detected faces. OCR and
    # YuNet both miss things, so these warn rather than block.
    if gates.get("ocr"):
        ocr_text = " ".join(t.get("text", "")
                             for t in sn.get("ocr", {}).get("text", [])).lower()
        for q in QUOTED.findall(text):
            word = (q[0] or q[1]).strip()
            if len(word) >= 3 and word.lower() not in ocr_text and \
                    not re.search(r"(part|chapter|section|shot|sense)", word, re.I):
                warns.append(f"quoted \"{word}\" not found in OCR text "
                             f"(check the still)")
                break
    if gates.get("faces"):
        max_faces = max([f.get("count", 0)
                         for f in sn.get("faces", {}).get("faces", [])],
                        default=0)
        m = PERSON_WORDS.search(text)
        if m:
            num_word = m.group(1).lower()
            nums = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
            claimed = nums.get(num_word, int(num_word) if num_word.isdigit() else 0)
            if claimed > max_faces:
                warns.append(f"person count {claimed} exceeds max faces "
                             f"detected in any still ({max_faces})")

    # 9. spot check
    if a.spot and tags:
        random.seed(a.seed)
        picks = random.sample(tags, min(a.spot, len(tags)))
        print("\n--- spot check ---")
        for t in picks:
            print(f"tag {t}: confirm the sentence against the still or field")
        print("--- end spot check ---\n")

    # 10. traps listed in senses.json must not be triggered
    for tid, desc in sn.get("traps", {}).items():
        for f in fails:
            if f.startswith(f"[{tid}]"):
                warns.append(f"trap {tid}: {desc}")

    if fails:
        print("FAIL")
        for f in fails:
            print("  " + f)
        if warns:
            print("traps hit:")
            for w in warns:
                print("  " + w)
        return 1
    for w in warns:
        print("  warn: " + w)
    print("PASS")
    return 0

if __name__ == "__main__":
    sys.exit(main())
