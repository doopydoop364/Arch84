// The page: starts worker.js with Arch84 in it, shows its picture, gives it keys and keeps its files.
import { WAKE, PUT, GOT, DRAWN, DOWN, RING, KEYS, PICTURE, SIZE } from "./shared.js";
const $ = id => document.getElementById(id);
const screen = $("screen"), pen = screen.getContext("2d");
const get = async (url, how) => { const r = await fetch(url, { cache: "no-cache" }); if (!r.ok) throw new Error(url + ": " + r.status); return r[how](); };

function say(text, button) {
    $("over").hidden = !text;
    $("said").textContent = text || "";
    $("again").hidden = !button;
    if (button) $("again").textContent = button;
}

/* ---- the files: each list of numbers that Arch84 stores, by its name. IndexedDB does what it is asked in the order it was asked. */
let db = null;
const done = r => new Promise((yes, no) => { r.onsuccess = () => yes(r.result); r.onerror = () => no(r.error); });
const store = how => db.transaction("lists", how).objectStore("lists");
async function openFiles() {
    try {
        const r = indexedDB.open("arch84", 1);
        r.onupgradeneeded = () => r.result.createObjectStore("lists");
        db = await done(r);
    } catch { $("note").textContent = "This browser keeps no files for this page (a private window?). They are gone when you close it."; }
}
function keep(name, v) {
    if (!db) return;
    const t = db.transaction("lists", "readwrite"), s = t.objectStore("lists");
    if (v) s.put(v, name); else s.delete(name);
    t.onabort = () => { $("note").textContent = "The browser could not save: " + t.error; };
}
async function files(first) {
    if (!db) return first;
    const names = await done(store("readonly").getAllKeys());
    if (!names.length) {
        for (const [name, v] of first) keep(name, v);
        return first;
    }
    const all = await done(store("readonly").getAll());
    return names.map((name, i) => [name, all[i]]);
}

/* ---- Arch84 */
let parts, worker, n, picture;
async function start() {
    say("Starting…");
    if (worker) worker.terminate();
    const saved = await files(parts.first);
    const shared = new SharedArrayBuffer(SIZE);
    n = new Int32Array(shared, 0, PICTURE / 4);
    picture = new Uint16Array(shared, PICTURE);
    shown = 0;
    worker = new Worker("worker.js", { type: "module" });
    worker.onerror = e => say("It could not start: " + (e.message || "the browser stopped it"), "Try again");
    worker.onmessage = ({ data }) => {
        if (data.name) keep(data.name, data.v);
        else if (data.ended === 1) start();
        else if (data.ended === 0) say("Arch84 has ended.", "Start again");
        else say("Arch84 stopped unexpectedly" + (data.failed ? ": " + data.failed : "") + ".", "Start again");
    };
    worker.postMessage({ shared, wasm: parts.wasm, packs: parts.packs, saved });
}

const image = pen.createImageData(320, 240), pixels = new Uint32Array(image.data.buffer);
const colours = Uint32Array.from({ length: 65536 }, (_, c) => {
    const r = c >> 11, g = c >> 5 & 63, b = c & 31;
    return (255 << 24 | (b << 3 | b >> 2) << 16 | (g << 2 | g >> 4) << 8 | r << 3 | r >> 2) >>> 0;
});
let shown = 0;
function paint() {
    requestAnimationFrame(paint);
    const now = n ? Atomics.load(n, DRAWN) : 0;
    if (now === shown) return;
    if (!shown) say("");
    shown = now;
    for (let i = 0; i < pixels.length; i++) pixels[i] = colours[picture[i]];
    pen.putImageData(image, 0, 0);
}

/* ---- keys: the calculator's scancodes. For a character, what to press on it (keys.json) */
const waiting = () => Atomics.load(n, PUT) - Atomics.load(n, GOT);
function press(codes) {
    if (!n || waiting() + codes.length > KEYS) return;
    let put = Atomics.load(n, PUT);
    // CLEAR over and over while it is busy: many at once would mean 2ND + ON, which ends Arch84
    if (codes[0] === 15 && waiting() > 1 && n[RING + (put - 1) % KEYS] === 15 && n[RING + (put - 2) % KEYS] === 15) return;
    for (const k of codes) n[RING + put++ % KEYS] = k;
    Atomics.store(n, PUT, put);
    Atomics.add(n, WAKE, 1);
    Atomics.notify(n, WAKE);
}
function hold(k, on) {
    if (!n) return;
    if (on) Atomics.or(n, DOWN + (k >> 5), 1 << (k & 31)); else Atomics.and(n, DOWN + (k >> 5), ~(1 << (k & 31)));
}
const write = text => press([...text.replace(/\r\n?/g, "\n")].flatMap(c => c === "\n" ? [9] : parts.keys[c] || []));
function run(line) { press([15]); write(line + "\n"); screen.focus({ preventScroll: true }); }

const NAMED = { Enter: [9], Backspace: [56], Escape: [15], Tab: [55], ArrowDown: [1], ArrowLeft: [2], ArrowRight: [3], ArrowUp: [4],
    Delete: [54, 56], Home: [54, 2], End: [54, 3], PageUp: [54, 4], PageDown: [54, 1], F1: [54], F2: [48] };
const held = new Map();
screen.addEventListener("keydown", e => {
    if (e.key === "Tab" && e.shiftKey || !parts) return;
    let codes = NAMED[e.key] || (e.key.length === 1 ? parts.keys[e.key] : null);
    if (e.ctrlKey && !e.altKey) codes = e.key === "c" ? [15] : null;
    if (!codes || e.metaKey || (e.altKey && !e.ctrlKey)) return;
    e.preventDefault();
    if (held.has(e.code) && waiting() > 2) return;     // (held down: not more than it can take)
    const k = codes[codes.length - 1];
    if (!held.has(e.code)) { held.set(e.code, k); hold(k, true); }
    press(codes);
});
const release = e => { if (held.has(e.code)) { hold(held.get(e.code), false); held.delete(e.code); } };
window.addEventListener("keyup", release);
window.addEventListener("blur", () => { for (const k of held.values()) hold(k, false); held.clear(); });
document.addEventListener("paste", e => { if (document.activeElement === screen) { write(e.clipboardData.getData("text")); e.preventDefault(); } });
screen.addEventListener("pointerdown", () => screen.focus({ preventScroll: true }));

/* the keys on the page, by the numbers that A84UI.py has for them. keys.json says what each writes: alone, after ALPHA, after 2ND */
const PAD = [11, 12, 13, 14, 15, 21, 22, 23, 25, 45, 31, 33, 24, 34, 26, 41, 42, 43, 44, 104, 51, 52, 53, 54, 55, 61, 62, 63, 64, 65,
    71, 72, 73, 74, 75, 81, 82, 83, 84, 85, 91, 92, 93, 94, 95, 102, 103, 105];
const WORDS = { 21: ["2ND", "word k2"], 22: ["TAB", "word"], 23: ["⌫", "word", "Backspace"], 24: ["◀", "word", "Left"], 25: ["▲", "word", "Up"],
    26: ["▶", "word", "Right"], 31: ["ALPHA", "word ka"], 34: ["▼", "word", "Down"], 45: ["CLEAR", "word"], 105: ["ENTER", "word enter"] };
function pad() {
    for (const place of PAD) {
        const [code, plain, abc, two] = parts.pad[place], b = document.createElement("button"), [word, kind, name] = WORDS[place] || [];
        b.type = "button";
        b.tabIndex = -1;                // (whoever has a keyboard types on the screen)
        if (word) { b.textContent = word; b.className = kind; } else {
            for (const [text, c] of [[two, "two"], [abc, "abc"]]) if (text) {
                const i = document.createElement("i");
                i.className = c;
                i.textContent = text === " " ? "space" : text;
                b.append(i);
            }
            b.append(plain === " " ? "space" : plain || "\u00a0");
        }
        b.setAttribute("aria-label", name || word || [plain, abc && "ALPHA " + abc, two && "2ND " + two].filter(Boolean).join(", "));
        let timer;
        const up = () => { clearTimeout(timer); hold(code, false); b.classList.remove("on"); };
        b.addEventListener("pointerdown", e => {
            e.preventDefault();
            b.setPointerCapture(e.pointerId);
            b.classList.add("on");
            hold(code, true);
            press([code]);
            const again = () => { if (waiting() < 2) press([code]); timer = setTimeout(again, 70); };
            if ([23, 24, 25, 26, 34].includes(place)) timer = setTimeout(again, 450);
        });
        for (const what of ["pointerup", "pointercancel", "lostpointercapture"]) b.addEventListener(what, up);
        b.addEventListener("click", e => { if (!e.detail) press([code]); });       // (a screen reader's click)
        $("pad").append(b);
    }
}

const TRY = [["neofetch", "what this is"], ["ls -l /", "the filesystem"], ["edit hello.txt", "an editor: CLEAR, then q, leaves it"], ["python -c \"print(2**100)\"", "Python"],
    ["cas -s 'x^2-5x+6=0'", "algebra, with the steps"], ["startx", "the desktop"], ["sudo pacman -Sy --noconfirm snake", "a game from the internet; then type snake"], ["man ls", "the manual"], ["selftest", "265 tests of itself"], ["help", "all commands"]];
for (const [line, what] of TRY) {
    const li = document.createElement("li"), b = document.createElement("button"), c = document.createElement("code"), s = document.createElement("span");
    c.textContent = line;
    s.textContent = what;
    b.append(c, s);
    b.addEventListener("click", () => run(line));
    li.append(b);
    $("try").append(li);
}
$("save").addEventListener("click", () => run("sync"));
$("restart").addEventListener("click", () => start().catch(failed));
$("wipe").addEventListener("click", async () => {
    if (!confirm("Erase all files of Arch84 in this browser and start it anew?")) return;
    if (worker) worker.terminate();
    if (db) await done(store("readwrite").clear());
    start();
});
$("again").addEventListener("click", () => start().catch(failed));

/* ---- */
const failed = e => say("It could not start: " + e.message, "Try again");
async function isolated() {
    if (crossOriginIsolated) return true;
    if (!isSecureContext || !navigator.serviceWorker) return false;
    try { await navigator.serviceWorker.register("sw.js"); } catch { return false; }
    await navigator.serviceWorker.ready;
    if (sessionStorage.getItem("again")) return false;
    sessionStorage.setItem("again", "1");
    location.reload();                  // (now sw.js adds the headers)
    return new Promise(() => {});
}
async function main() {
    if (!await isolated()) return say("This browser does not let the page use shared memory, which Arch84 needs here. A current Firefox, Chrome, Edge or Safari outside of a private window should work.");
    sessionStorage.removeItem("again");
    // two at once would write into each other's files
    if (navigator.locks && !await new Promise(yes => navigator.locks.request("arch84", { ifAvailable: true }, lock => { yes(!!lock); return lock && new Promise(() => {}); })))
        return say("Arch84 is already open in another tab.");
    const info = await get("info.json", "json"), v = "?" + info.build;
    const [wasm, first, ...packs] = await Promise.all([get("arch84.wasm" + v, "arrayBuffer"), get("first.json" + v, "json"),
        ...Array.from({ length: info.packs }, (_, i) => get("pack" + i + ".bin" + v, "arrayBuffer"))]);
    parts = { wasm, first, packs: packs.map(p => new Uint8Array(p)), keys: info.keys, pad: info.pad };
    $("build").textContent = "Build " + info.build + ".";
    pad();
    await openFiles();
    paint();
    await start();
    if (matchMedia("(pointer: fine)").matches) screen.focus({ preventScroll: true });
}
main().catch(failed);
