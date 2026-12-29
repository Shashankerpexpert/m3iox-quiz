# m3iox-quiz
- Visitors to shashankerpexpert.github.io/m3iox-quiz are sent to www.m3iox.com (quiz page to /quiz/daily, which leads to the season that is open, Brief issues to /jobs).
- www.m3iox.com copies `index.html` and the newest `brief/issue-N.html` from here when it publishes (Monday 7:35 and 10:35 PM, Tuesday 2:35 and 6:35 AM Central, and with every website change). So keep editing them here.
- New Brief issues: copy the last issue's layout, including the two lines above `<title>`, and keep the "Week of Month D, YYYY" line.
- `scores.json`, scoring and the answer service in `api/` stay here.
- Seasons: day numbers go on (Jan 1, 2027 = day 31), points restart. Append quizzes to `scores.json` exactly as before; `scripts/score.py` splits them into `seasons/`. A new season needs a line in SEASONS there, a higher MAX_DAY in `api/server.js`, and an entry in quizzes/quizzes.json in the m3iox-SEOAEO repo.
