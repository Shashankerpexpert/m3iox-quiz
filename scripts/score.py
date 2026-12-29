"""Score the quiz from the answers people lock in on the leaderboard page and
rebuild the players list. scores.json "answers_api" points at the quiz API
(api/server.js), whose /answers only returns answers for closed quizzes.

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
# Day numbers never restart: Dec 2, 2026 is day 1, Jan 1, 2027 is day 31.
# Points start from zero in each season. Every season keeps its own file in
# seasons/, which its page on www.m3iox.com reads. scores.json holds all quizzes
# and the players of the newest season.
SEASONS = [("2026", 1, 30), ("2027-01", 31, 61)]


def norm(name):
    return re.sub(r"\s+", " ", name).strip().lower()


def main():
    data = json.loads(SCORES.read_text(encoding="utf-8"))
    api = data.get("answers_api", "").strip()
    entries = []
    # Answers read from the LinkedIn quiz comments (comments.json, written by
    # the daily comment-reading task). Same fields as the API answers.
    cfile = ROOT / "comments.json"
    if cfile.exists():
        for x in json.loads(cfile.read_text(encoding="utf-8")):
            ts = datetime.fromisoformat(x["ts"].replace("Z", "+00:00")).astimezone(TZ)
            entries.append((ts, int(x["day"]), x["name"], (x.get("letter") or "")[:1].upper(), x.get("why", ""), x.get("profile", "")))
    if api:
      with urllib.request.urlopen(api.rstrip("/") + "/answers", timeout=60) as r:
        for x in json.loads(r.read().decode())["answers"]:
            ts = datetime.fromisoformat(x["ts"].replace("Z", "+00:00")).astimezone(TZ)
            entries.append((ts, int(x["day"]), x["name"], (x.get("letter") or "")[:1].upper(), x.get("why", ""), ""))
    entries.sort()

    profiles = {}
    for e in entries:
        if e[5].startswith("https://www.linkedin.com/in/"):
            profiles.setdefault(norm(e[2]), e[5])

    now = datetime.now(TZ).strftime("%Y-%m-%d")
    newest = max((int(q["day"]) for q in data.get("quizzes", [])), default=1)
    (ROOT / "seasons").mkdir(exist_ok=True)
    for slug, first, last in SEASONS:
        quizzes = [q for q in data.get("quizzes", []) if first <= int(q["day"]) <= last]
        ranked = rank(quizzes, entries, profiles)
        write(ROOT / "seasons" / f"{slug}.json", {"season": slug, "first_day": first, "updated": now, "answers_api": api, "quizzes": quizzes, "players": ranked})
        if first <= newest <= last or (newest > last and slug == SEASONS[-1][0]):
            data["players"] = ranked
        print(f"{slug}: {len(quizzes)} quizzes, {len(ranked)} players.")
    data["updated"] = now
    write(SCORES, data)
    print(f"Scored {len(entries)} answers.")


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def rank(quizzes, entries, profiles):
    players = {}
    for q in quizzes:
        key = (q.get("answer") or "").strip()
        if not key:
            continue
        day = int(q["day"])
        opens = DAY1 + timedelta(days=day - 1)
        closes = opens + timedelta(days=1)
        opinion = not q.get("options") or key.lower().startswith("open")
        right = key[:1].upper()
        seen, first_given = set(), False
        for ts, d, name, letter, why, _ in entries:
            if d != day or not (opens <= ts < closes) or norm(name) in seen:
                continue
            seen.add(norm(name))
            p = players.setdefault(norm(name), {"name": name, "points": 0, "correct": 0, "firsts": 0})
            if profiles.get(norm(name)):
                p["profile"] = profiles[norm(name)]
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

    return sorted(players.values(), key=lambda p: (-p["points"], -p["firsts"], p["name"].lower()))


if __name__ == "__main__":
    main()
