// The network of Arch84 here. It asks as on the calculator, with dots in the lowest 12 lines of the picture (docs/NETWORK.md, A84NU.py), where
// the bridge on the computer sees them; the answer comes back in frames. This is the bridge: net(...) -> what ti_system.usb_frame gives.
//   get(url) -> { status, body: Uint8Array }, at once (nothing else can run meanwhile anyway)
const SITE = "https://doopydoop364.github.io/arch84/", MOST = 1200;
const text = s => new TextEncoder().encode(s);
const answer = (status, body) => { const a = new Uint8Array(1 + body.length); a[0] = status; a.set(body, 1); return a; };
const OK = 0, DENIED = 2, FAILED = 3, HTTP = 4, UNKNOWN = 6;

function sum(data) {                    // (as Adler-32, written as the bridge does: what the calculator has already)
    let a = 1, b = 0;
    for (const c of data) { a = (a + c) % 65521; b = (b + a) % 65521; }
    return [b >> 8, b & 255, a >> 8, a & 255];
}

export function net({ picture, get, clock }) {
    let last = -1, frames = [];
    const strip = () => {
        const at = 228 * 320, p = picture(), byte = i => { let v = 0; for (let k = 0; k < 8; k++) v = v << 1 | (p[at + 8 * i + k] ? 1 : 0); return v; };
        if (byte(0) !== 0xA8) return null;
        const f = Uint8Array.from({ length: 480 }, (_, i) => byte(i)), n = f[5] << 8 | f[6];
        if (n > 469 || sum(f.subarray(0, 7 + n)).some((v, i) => v !== f[7 + n + i])) return null;
        return { type: f[1], seq: f[2] << 16 | f[3] << 8 | f[4], body: f.subarray(7, 7 + n) };
    };
    const handle = (op, args) => {
        const s = new TextDecoder().decode(args);
        if (op === 1) return answer(OK, text("pong browser " + Math.floor(Date.now() / 1000)));
        if (op === 2) {
            const now = Math.floor(Date.now() / 1000);
            return answer(OK, text(now + " " + (Math.floor(clock()) - now) + " "));
        }
        if (op === 4) return answer(OK, args);
        if (op !== 3) return answer(UNKNOWN, text("not in a browser"));
        const url = s.split("#")[0];
        if (url.startsWith(SITE + "sys/")) return answer(DENIED, text("here, Arch84 itself comes with the page"));
        if (!url.startsWith(SITE)) return answer(DENIED, text("a browser may only ask Arch84's own site"));
        try {
            const r = get(url);
            return r.status === 200 ? answer(OK, r.body) : answer(HTTP, text(String(r.status)));
        } catch { return answer(FAILED, text("no connection")); }
    };
    return to => {
        const f = strip();
        if (!f) { frames = []; last = -1; return 0; }
        if (f.type === 5 && f.seq !== last) {
            last = f.seq;
            const all = handle(f.body[0], f.body.slice(1));
            for (let i = 0, k = 0; i < all.length; i += MOST, k++) {
                const part = all.subarray(i, i + MOST), n = part.length, d = new Uint8Array(16 + n);
                d.set([0xA8, 3, last >> 16, last >> 8 & 255, last & 255, n + 5 >> 8, n + 5 & 255, k >> 8, k & 255, i + MOST >= all.length ? 64 : 0, n >> 8, n & 255]);
                d.set(part, 12);
                d.set(sum(d.subarray(0, 12 + n)), 12 + n);
                frames.push(d);
            }
        }
        const d = frames.shift();
        if (!d || d.length > to.length) return 0;
        to.set(d);
        return d.length;
    };
}
