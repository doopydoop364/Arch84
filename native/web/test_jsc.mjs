// node has another engine than Safari, so test_web.py runs this one with WebKit's own shell: jsc -m native/web/test_jsc.mjs -- OUT "command"... (as test.mjs)
import { machine } from "../../progress/demo/machine.js";
const [out, ...lines] = arguments;
if (typeof TextDecoder === "undefined") globalThis.TextDecoder = class { decode(b) { return String.fromCharCode(...b); } };
if (typeof TextEncoder === "undefined") globalThis.TextEncoder = class { encode(s) { return Uint8Array.from([...s].map(c => c.charCodeAt(0))); } };
const CHARS = JSON.parse(readFile(out + "/info.json")).keys;
const keys = lines.flatMap(l => l[0] === "[" ? JSON.parse(l) : [...[...l].flatMap(c => CHARS[c]), 9]);
class Done extends Error {}
let t = 0, last = 0; const now = () => preciseTime() * 1000 + t;
const host = { key(wait) { if (wait || now() - last > 300) { if (keys.length) { last = now(); return keys.shift(); } if (wait || now() - last > 3000) throw new Done(); } t += 5; return 0; },
  down: () => false, rows() { last = now(); }, ms: now, clock: () => Date.now() / 1000, sleep(ms) { t += ms; }, random: n => Uint8Array.from({ length: n }, () => Math.random() * 256),
  list() {}, get() { throw new Error("no network"); }, log: s => print(s) };
const packs = []; for (let i = 0; i < 8; i++) { let f = out + "/pack" + i + ".bin"; packs.push(new Uint8Array(readFile(f, "binary"))); }
const m = await machine(new Uint8Array(readFile(out + "/arch84.wasm", "binary")), packs, host, []);
let s; try { s = m.start(32768 * 1024); } catch (e) { s = e instanceof Done ? "waits for a key" : e + "\n" + String(e.stack).split("\n").slice(0, 4).join("\n"); }
print("status: " + s);
