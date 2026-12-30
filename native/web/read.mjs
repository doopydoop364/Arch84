// What is written on Arch84's screen: read(lit) -> lines. lit(x, y): is there something bright? It knows our font (include/font.h), nothing else.
import fs from "node:fs";
const font = fs.readFileSync(new URL("include/font.h", import.meta.url), "utf8").split("{")[1].split("}")[0].split(",").map(Number);
const known = new Map([["0".repeat(150), " "]]);
for (let c = 0; c < 94; c++) known.set(Array.from({ length: 150 }, (_, i) => font[(c * 150 + i) >> 3] >> ((c * 150 + i) & 7) & 1).join(""), String.fromCharCode(33 + c));
export function read(lit) {
    let best = [], most = -1;
    for (let top = 30; top < 48; top++) {           // (where the first line is differs between programs)
        const lines = [];
        let n = 0;
        for (let y = top; y + 15 <= 240; y += 18) {
            let line = "";
            for (let x = 0; x < 320; x += 10) {
                let s = "";
                for (let i = 0; i < 150; i++) s += lit(x + i % 10, y + (i / 10 | 0)) ? 1 : 0;
                const c = known.get(s);
                line += c || "?";
                if (c && c !== " ") n++;
            }
            lines.push(line.trimEnd());
        }
        if (n > most) { most = n; best = lines; }
    }
    return best;
}
