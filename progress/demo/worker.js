// Arch84 runs here, and never returns while it runs: so nothing that needs this thread's events works in here (IndexedDB, timers).
import { machine } from "./machine.js";
import { WAKE, PUT, GOT, DRAWN, DOWN, RING, KEYS, PICTURE } from "./shared.js";

onmessage = async ({ data: { shared, wasm, packs, saved } }) => {
    const n = new Int32Array(shared, 0, PICTURE / 4), picture = new Uint16Array(shared, PICTURE);
    const zone = new Date().getTimezoneOffset() * 60;
    let m, idle = 0;
    const next = () => {
        const got = Atomics.load(n, GOT);
        if (got === Atomics.load(n, PUT)) return 0;
        const k = n[RING + got % KEYS];
        Atomics.store(n, GOT, got + 1);
        return k;
    };
    const host = {
        key(wait) {
            for (;;) {
                const wake = Atomics.load(n, WAKE), k = next();
                if (k) { idle = 0; return k; }
                if (!wait) {
                    if (++idle > 50) Atomics.wait(n, WAKE, wake, 2);     // (a program that only looks: not a whole processor for that)
                    return 0;
                }
                Atomics.wait(n, WAKE, wake);
            }
        },
        down: k => Atomics.load(n, DOWN + (k >> 5)) >>> (k & 31) & 1,
        rows(from, rows) {
            const a = from * 320, b = a + rows * 320;
            picture.set(m.screen().subarray(a, b), a);
            Atomics.add(n, DRAWN, 1);
            idle = 0;
        },
        ms: () => performance.now(),
        clock: () => Date.now() / 1000 - zone,
        sleep(ms) { idle = 0; if (ms) Atomics.wait(n, DOWN + 2, 0, ms); },        // (a place that nobody writes to)
        random: k => crypto.getRandomValues(new Uint8Array(k)),
        list: (name, v) => postMessage({ name, v }),
        log: s => console.log(s),
    };
    try {
        m = await machine(wasm, packs, host, saved);
        postMessage({ ended: m.start(32 << 20) });
    } catch (e) {
        postMessage({ failed: String(e) });
    }
};
