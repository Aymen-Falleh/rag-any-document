// Turns the three ndemo recordings into docs-with-proof.mp4. Waiting time is shortened and labelled
// on screen; everything else plays at recorded speed. Usage: node compose.mjs [workdir] [--still t,t,...] [--recut] [--resume]
import { execFileSync as run } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const here = import.meta.dirname, work = path.resolve(process.argv[2] ?? ".work"), FPS = 30;
const ndemo = process.env.HOME + "/tools/ndemo";
process.env.PLAYWRIGHT_BROWSERS_PATH ??= ndemo + "/.browsers";
process.env.PLAYWRIGHT_HOST_PLATFORM_OVERRIDE ??= "ubuntu24.04-x64";
const { chromium } = await import(ndemo + "/node_modules/playwright/index.mjs");

// where each ndemo segment sits in its recording
function segments(name) {
  const file = `${here}/${name}/${name}.mp4`;
  const list = [...readFileSync(`${here}/${name}/render.log`, "utf8").matchAll(/^ {2}([a-z][a-z-]*)\.\.\. ([\d.]+)s$/gm)].map((m) => [m[1], +m[2]]);
  let at = +run("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", file]) - list.reduce((s, [, d]) => s + d, 0);
  return Object.fromEntries(list.map(([id, d]) => [id, { file, from: at, to: (at += d) }]));
}
const S = { ...segments("upload"), ...segments("ask"), ...segments("french") };

// [segment, seconds on screen (null = recorded speed)], trims in seconds
const EDIT = [
  ["empty", null, { head: 0.2 }], ["choose", null], ["reading", 5],
  ["cats-type", null], ["cats-think", 2.4], ["cats-answer", null], ["cats-proof", null],
  ["bees-type", null], ["bees-think", 1.6], ["bees-answer", null],
  ["french-type", null], ["french-think", 1.6], ["french-answer", null], ["french-proof", null],
  ["dna-type", null], ["dna-think", 1.6], ["dna-answer", null],
];
const intro = 4.6, outro = 7;
let at = intro - 0.6;
const shots = EDIT.map(([id, secs, o = {}]) => {
  const s = S[id], from = s.from + (o.head ?? 0);
  const natural = s.to - from, speed = secs ? Math.max(1, natural / secs) : 1;
  const len = Math.round((natural / speed) * FPS) / FPS;
  const shot = { id, file: s.file, from, speed, len, at, to: at + len };
  at += len;
  return shot;
});
const T = Object.fromEntries(shots.map((s) => [s.id, s])), end = at, total = end + outro;

const say = [
  ["empty", "Bring a book. *All of it.*"],
  ["reading", "All 556 pages, read and indexed."],
  ["cats-type", "Ask it something odd."],
  ["cats-answer", "Darwin’s answer, with its sources."],
  ["cats-proof", "Click a number. *See the exact lines.*"],
  ["bees-type", "Follow up. It remembers."],
  ["french-type", "Ask in French, about an English book."],
  ["french-proof", "The proof is still *Darwin’s own words.*"],
  ["dna-type", "Now ask what the book can’t know."],
  ["dna-answer", "No proof, *no answer.*"],
];
const caps = say.map(([id, text], i) => ({ at: T[id].at, to: say[i + 1] ? T[say[i + 1][0]].at : end, text }));
// camera focus in 2560x1440 recording pixels; `cam.json` sits next to this file so it can be tuned alone
const cam = JSON.parse(readFileSync(here + "/cam.json")).map(({ on, after = 0, ...k }) => ({ dur: 1.1, ...k, at: T[on].at + after }));

const frames = work + "/cut";
if (!existsSync(frames) || process.argv.includes("--recut")) {
  rmSync(frames, { recursive: true, force: true });
  mkdirSync(frames, { recursive: true });
  let n = 0;
  for (const s of shots) {
    const count = Math.round(s.len * FPS);
    run("ffmpeg", ["-v", "error", "-y", "-ss", s.from.toFixed(3), "-i", s.file, "-vf", `setpts=(PTS-STARTPTS)/${s.speed},fps=${FPS},tpad=stop_mode=clone:stop_duration=2`,
      "-frames:v", String(count), "-q:v", "3", "-start_number", String(n), `${frames}/%05d.jpg`]);
    n += count;
  }
}
const count = Math.round((end - shots[0].at) * FPS);
const src = (t) => pathToFileURL(`${frames}/${String(Math.min(count - 1, Math.max(0, Math.round((t - shots[0].at) * FPS)))).padStart(5, "0")}.jpg`).href;

const browser = await chromium.launch({ args: ["--allow-file-access-from-files"] });
const open = async () => {
  const p = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  p.on("pageerror", (e) => console.log("stage:", e.message));
  await p.goto(pathToFileURL(here + "/stage.html").href);
  await p.evaluate((e) => load(e), { intro, end, total, shots, caps, cam });
  return p;
};
const grab = async (p, t, opt = {}) => {
  await p.evaluate(([t, s]) => seek(t, s), [t, src(t)]);
  return p.screenshot({ type: "jpeg", quality: 96, ...opt });
};

console.log(shots.map((s) => `${s.at.toFixed(1)} ${s.id} ${s.len.toFixed(1)}s x${s.speed.toFixed(1)}`).join("\n"), `\nend ${end.toFixed(1)} total ${total.toFixed(1)}`);
const still = process.argv.indexOf("--still");
if (still > 0) {
  const p = await open();
  for (const t of process.argv[still + 1].split(",")) await grab(p, +t, { path: `${work}/still-${t}.jpg` });
} else {
  // finished frames stay on disk, so an interrupted render continues where it stopped
  const N = Math.round(total * FPS), done = work + "/out", file = (i) => `${done}/${String(i).padStart(5, "0")}.jpg`;
  if (!process.argv.includes("--resume")) rmSync(done, { recursive: true, force: true });
  mkdirSync(done, { recursive: true });
  const todo = Array.from({ length: N }, (_, i) => i).filter((i) => !existsSync(file(i)));
  const left = todo.length, pages = await Promise.all([open(), open()]);
  await Promise.all(pages.map(async (p) => {
    for (let i; (i = todo.shift()) !== undefined; ) {
      const shot = await grab(p, i / FPS);
      writeFileSync(file(i) + ".part", shot);
      renameSync(file(i) + ".part", file(i));
      if (i % 200 === 0) console.log(`frame ${i}/${N}`);
    }
  }));
  await browser.close();
  console.log(`rendered ${left} of ${N} frames`);
  run("ffmpeg", ["-v", "error", "-y", "-framerate", String(FPS), "-i", `${done}/%05d.jpg`, "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-threads", "4",
    "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", here + "/docs-with-proof.mp4"]);
}
await browser.close();
