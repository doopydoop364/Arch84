// The calculator that arch84.wasm runs on, without a page: worker.js and test.mjs give it a `host` with
//   key(wait) -> scancode or 0, down(scancode), rows(from, n), ms(), clock() (seconds, as on the wall), sleep(ms), random(bytes), list(name, Float64Array or null), log(text),
//   get(url) -> { status, body } (net.js)
import { net } from "./net.js";
export async function machine(wasm, packs, host, saved = []) {
    let x;
    const bytes = (at, n) => new Uint8Array(x.memory.buffer, at, n);
    const text = (at, n) => new TextDecoder().decode(bytes(at, n).slice());
    const frame = net({ picture: () => new Uint16Array(x.memory.buffer, x.screen(), 320 * 240), get: host.get, clock: host.clock });
    const env = {
        __c_longjmp: new WebAssembly.Tag({ parameters: ["i32"] }),
        host_key: wait => host.key(wait),
        host_down: k => host.down(k) ? 1 : 0,
        host_rows: (from, n) => host.rows(from, n),
        host_ms: () => host.ms() >>> 0,
        host_clock: () => host.clock() >>> 0,
        host_sleep: ms => host.sleep(ms),
        host_random: (at, n) => bytes(at, n).set(host.random(n)),
        host_list: (name, len, at, n) => host.list(text(name, len), n ? new Float64Array(x.memory.buffer.slice(at, at + 8 * n)) : null),
        host_net: (at, n) => frame(bytes(at, n)),
        host_log: (at, n) => host.log(text(at, n)),
        host_die: () => { throw new Error("Arch84 stopped"); },
    };
    x = (await WebAssembly.instantiate(wasm, { env })).instance.exports;
    packs.forEach((p, i) => { const at = x.pack(i, p.length); bytes(at, p.length).set(p); });
    for (const [name, v] of saved) {
        const at = x.give(0);
        bytes(at, 8).set(new TextEncoder().encode(name.padEnd(8, "\0")));
        const to = x.give(v.length);
        new Float64Array(x.memory.buffer, to, v.length).set(v);
    }
    const sha = b => {                   // (only for the tests: over the picture)
        const at = x.screen();
        bytes(at, b.length).set(b);
        x.sha(at, b.length, at + 1024);
        return [...bytes(at + 1024, 32)].map(v => v.toString(16).padStart(2, "0")).join("");
    };
    return { sha, stress: () => x.stress(), start: heap => x.start(heap), screen: () => new Uint16Array(x.memory.buffer, x.screen(), 320 * 240) };
}
