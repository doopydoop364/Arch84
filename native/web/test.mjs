// (TEXT=1: and what is written there) node native/web/test.mjs [--stress] OUT "command" "command" ... -> what Arch84 shows after them: OUT/screen.ppm. A command may be an array of scancodes: [1,1,9]
import fs from "node:fs";
import crypto from "node:crypto";
import { read } from "./read.mjs";
import { machine } from "../../progress/demo/machine.js";
const args = process.argv.slice(2), stress = args[0] === "--stress" && args.shift();
const [out, ...lines] = args, to = process.env.TO || out;       // (TO: where to write, if not there)
const CHARS = JSON.parse(fs.readFileSync(out + "/info.json")).keys;
const keys = lines.flatMap(l => l[0] === "[" ? JSON.parse(l) : [...[...l].flatMap(c => CHARS[c]), 9]);
class Done extends Error {}
const kept = fs.existsSync(to + "/lists.json") ? new Map(JSON.parse(fs.readFileSync(to + "/lists.json"))) : new Map();
let m, t = 0, last = 0;               // (t: how much time was slept, without sleeping. last: when it was last given a key, or drew something)
const now = () => performance.now() + t;
const QUIET = +(process.env.QUIET || 3000);
const host = {
    key(wait) {
        // it only gets a key when it has waited for one: what comes while it starts or works would be read by something else
        if (wait || now() - last > 300) {
            if (keys.length) { last = now(); return keys.shift(); }
            if (wait || now() - last > QUIET) throw new Done();
        }
        t += 5;
        return 0;
    },
    down: () => false,
    rows() { last = now(); },
    ms: now,
    clock: () => Date.now() / 1000 - new Date().getTimezoneOffset() * 60 - (process.env.EARLIER || 0),
    sleep(ms) { t += ms; },             // (time flies)
    random: n => crypto.randomBytes(n),
    list: (name, v) => v ? kept.set(name, [...v]) : kept.delete(name),
    get(url) {                          // (SITE: a folder with what is online, for the tests; without it there is no network)
        if (!process.env.SITE) throw new Error("no network");
        const f = process.env.SITE + "/" + url.split("/arch84/")[1];
        return fs.existsSync(f) ? { status: 200, body: new Uint8Array(fs.readFileSync(f)) } : { status: 404, body: new Uint8Array() };
    },
    log: s => process.stdout.write(s),
};
const at = fs.existsSync(out + "/p") ? out + "/p/" : out + "/";             // (a build, or progress/demo)
const packs = fs.readdirSync(at).filter(f => /^pack\d\.bin$/.test(f)).sort().map(f => fs.readFileSync(at + f));
m = await machine(fs.readFileSync(out + "/arch84.wasm"), packs, host, [...kept]);
if (stress) m.stress();
const began = performance.now();
let status = "waits for a key";
try { status = m.start(+(process.env.HEAP || (stress ? 1024 : 32768)) * 1024); } catch (e) { if (!(e instanceof Done)) { console.log(e.stack.split("\n").slice(0, 25).join("\n")); process.exitCode = 1; } }
const fb = m.screen();
if (process.env.TEXT) console.log(read((x, y) => { const c = fb[y * 320 + x]; return Math.max(c >> 8, c >> 3 & 255, c << 3 & 255) > 110; }).join("\n"));
const rgb = Buffer.alloc(320 * 240 * 3);
fb.forEach((c, i) => { rgb[3 * i] = (c >> 11) << 3; rgb[3 * i + 1] = (c >> 5 & 63) << 2; rgb[3 * i + 2] = (c & 31) << 3; });
fs.writeFileSync(to + "/screen.ppm", Buffer.concat([Buffer.from("P6 320 240 255\n"), rgb]));
fs.writeFileSync(to + "/lists.json", JSON.stringify([...kept]));
if (process.env.SHA) {                 // the sums of 0 to 200 letters a, for test_web.py
    const sums = [];
    for (let i = 0; i <= 200; i++) sums.push(m.sha(new Uint8Array(i).fill(97)));
    fs.writeFileSync(to + "/sha.json", JSON.stringify(sums));
}
console.log("status:", status, "in", Math.round(performance.now() - began), "ms;", kept.size, "lists");
