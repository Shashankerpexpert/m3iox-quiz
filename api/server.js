// M3IOX quiz answers API. Plain Node, no dependencies.
//   POST /answer   {name, day, letter, why}  -> stores one locked-in answer
//   GET  /answers  -> answers for quizzes that have CLOSED (next quiz is live),
//                     so nobody can copy today's letters before the reveal
//   GET  /health
// Answers live in an append-only JSON-lines file on a volume (DATA_DIR, default /data).
const http = require("http");
const fs = require("fs");
const path = require("path");

const PORT = process.env.PORT || 8080;
const DATA_DIR = process.env.DATA_DIR || "/data";
const FILE = path.join(DATA_DIR, "answers.jsonl");
const ORIGINS = (process.env.ALLOWED_ORIGINS ||
  "https://shashankerpexpert.github.io,https://www.m3iox.com,https://quiz.m3iox.com").split(",").map(s => s.trim());
const DAY1_OPEN = Date.parse("2026-12-02T13:00:00-06:00"); // quiz day 1 goes live 1 PM Central
const DAY_MS = 24 * 3600 * 1000;
const MAX_DAY = Number(process.env.MAX_DAY || 30);

fs.mkdirSync(DATA_DIR, { recursive: true });

function readAll() {
  if (!fs.existsSync(FILE)) return [];
  return fs.readFileSync(FILE, "utf8").split("\n").filter(Boolean).map(l => {
    try { return JSON.parse(l); } catch { return null; }
  }).filter(Boolean);
}

const hits = new Map(); // simple per-IP rate limit: 20 submissions per hour
function limited(ip) {
  const now = Date.now(), list = (hits.get(ip) || []).filter(t => now - t < 3600e3);
  list.push(now); hits.set(ip, list);
  return list.length > 20;
}

function send(res, code, body, origin) {
  const h = { "Content-Type": "application/json", "Cache-Control": "no-store" };
  if (origin && ORIGINS.includes(origin)) {
    h["Access-Control-Allow-Origin"] = origin;
    h["Vary"] = "Origin";
  }
  res.writeHead(code, h);
  res.end(JSON.stringify(body));
}

http.createServer((req, res) => {
  const origin = req.headers.origin;
  const url = new URL(req.url, "http://x");
  if (req.method === "OPTIONS") {
    res.writeHead(204, {
      "Access-Control-Allow-Origin": ORIGINS.includes(origin) ? origin : ORIGINS[0],
      "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
      "Access-Control-Max-Age": "86400", "Vary": "Origin",
    });
    return res.end();
  }
  if (url.pathname === "/health") return send(res, 200, { ok: true }, origin);

  if (url.pathname === "/answers" && req.method === "GET") {
    const now = Date.now();
    const closed = readAll().filter(a => now >= DAY1_OPEN + a.day * DAY_MS);
    return send(res, 200, { now: new Date(now).toISOString(), answers: closed }, origin);
  }

  if (url.pathname === "/answer" && req.method === "POST") {
    if (!ORIGINS.includes(origin)) return send(res, 403, { error: "Please answer from the leaderboard page." }, origin);
    const ip = (req.headers["x-forwarded-for"] || req.socket.remoteAddress || "").split(",")[0].trim();
    if (limited(ip)) return send(res, 429, { error: "Too many answers from here. Try again later." }, origin);
    let raw = "";
    req.on("data", c => { raw += c; if (raw.length > 4000) req.destroy(); });
    req.on("end", () => {
      let b;
      try { b = JSON.parse(raw); } catch { return send(res, 400, { error: "Bad request." }, origin); }
      const name = String(b.name || "").replace(/\s+/g, " ").trim().slice(0, 80);
      const day = Number(b.day);
      const letter = String(b.letter || "").trim().toUpperCase().slice(0, 1);
      const why = String(b.why || "").trim().slice(0, 1000);
      if (name.length < 2) return send(res, 400, { error: "Please enter the name on your LinkedIn profile." }, origin);
      if (!Number.isInteger(day) || day < 1 || day > MAX_DAY) return send(res, 400, { error: "Unknown quiz." }, origin);
      const now = Date.now(), opens = DAY1_OPEN + (day - 1) * DAY_MS;
      if (now < opens) return send(res, 400, { error: "This quiz isn't open yet." }, origin);
      if (now >= opens + DAY_MS) return send(res, 400, { error: "This quiz has closed. Try today's quiz." }, origin);
      if (!/^[ABCD]$/.test(letter) && why.length < 20)
        return send(res, 400, { error: "Pick A, B, C or D." }, origin);
      const key = name.toLowerCase();
      if (readAll().some(a => a.day === day && a.name.toLowerCase() === key))
        return send(res, 409, { error: "You already locked in an answer for this quiz." }, origin);
      fs.appendFileSync(FILE, JSON.stringify({ ts: new Date(now).toISOString(), name, day, letter, why }) + "\n");
      send(res, 200, { ok: true, message: `Locked in, ${name}. Points show up after the answer is revealed tomorrow.` }, origin);
    });
    return;
  }
  send(res, 404, { error: "Not found" }, origin);
}).listen(PORT, () => console.log("quiz api on", PORT));
