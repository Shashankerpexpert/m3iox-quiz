"""Score the quiz from the Google Form answers and rebuild the players list.

scores.json holds:
  "form":          link people press to lock in an answer
  "responses_csv": the form's response sheet, published to the web as CSV
Each form row: Timestamp, name (as on LinkedIn), quiz day, answer letter, why.

Rules (same as the page):
  - only quizzes whose answer has been revealed are scored
  - an answer counts if it was locked in between that quiz going live
    (13:00 Central on its day) and the next quiz going live (24h later)
  - first correct answer 3 points, other correct answers 1, +1 if "why" has
    at least 20 characters; opinion quizzes (no options) give 1 point for a
    "why" of 20+ characters
  - one scored answer per person per quiz (their first)
Players are rebuilt from scratch on every run, so running it twice is safe.
"""
import csv
import io
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
SCORES = ROOT / "scores.json"
TZ = ZoneInfo("America/Chicago")
DAY1 = datetime(2026, 12, 2, 13, 0, tzinfo=TZ)


def col(headers, *words):
    for i, h in enumerate(headers):
        if any(w in h.lower() for w in words):
            return i
    return None


def parse_ts(s):
    s = s.strip()
    for fmt in ("%m/%d/%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=TZ)
        except ValueError:
            pass
    return None


def norm(name):
    return re.sub(r"\s+", " ", name).strip().lower()


def main():
    data = json.loads(SCORES.read_text(encoding="utf-8"))
    url = data.get("responses_csv", "").strip()
    if not url:
        print("No responses_csv set yet; nothing to score.")
        return
    with urllib.request.urlopen(url, timeout=60) as r:
        rows = list(csv.reader(io.StringIO(r.read().decode("utf-8-sig"))))
    if not rows:
        print("Response sheet is empty.")
        return
    head, rows = rows[0], rows[1:]
    c_ts, c_name = col(head, "timestamp"), col(head, "name")
    c_day, c_ans, c_why = col(head, "day", "quiz"), col(head, "answer", "letter"), col(head, "why", "explain")
    if None in (c_ts, c_name, c_day, c_ans):
        sys.exit(f"Could not find the expected columns in: {head}")

    entries = []
    for r in rows:
        r += [""] * (len(head) - len(r))
        ts, name = parse_ts(r[c_ts]), r[c_name].strip()
        m = re.search(r"\d+", r[c_day])
        if not (ts and name and m):
            continue
        letter = (re.search(r"[A-Da-d]", r[c_ans]) or [""])[0].upper()
        why = r[c_why].strip() if c_why is not None else ""
        entries.append((ts, int(m.group()), name, letter, why))
    entries.sort()

    players = {}
    for q in data.get("quizzes", []):
        key = (q.get("answer") or "").strip()
        if not key:
            continue
        day = int(q["day"])
        opens = DAY1 + timedelta(days=day - 1)
        closes = opens + timedelta(days=1)
        opinion = not q.get("options") or key.lower().startswith("open")
        right = key[:1].upper()
        seen, first_given = set(), False
        for ts, d, name, letter, why in entries:
            if d != day or not (opens <= ts < closes) or norm(name) in seen:
                continue
            seen.add(norm(name))
            p = players.setdefault(norm(name), {"name": name, "points": 0, "correct": 0, "firsts": 0})
            if opinion:
                if len(why) >= 20:
                    p["points"] += 1
                    p["correct"] += 1
                continue
            if letter == right:
                p["correct"] += 1
                if not first_given:
                    p["points"] += 3
                    p["firsts"] += 1
                    first_given = True
                else:
                    p["points"] += 1
                if len(why) >= 20:
                    p["points"] += 1

    data["players"] = sorted(players.values(), key=lambda p: (-p["points"], -p["firsts"], p["name"].lower()))
    data["updated"] = datetime.now(TZ).strftime("%Y-%m-%d")
    SCORES.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Scored {len(entries)} answers; {len(players)} players.")


if __name__ == "__main__":
    main()
