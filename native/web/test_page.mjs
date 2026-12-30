// The page in a real browser without a window: node native/web/test_page.mjs chromium|firefox [URL] [PICTURE.png]
// types, clicks every button, loads the page again and reads what is on the screen. The profile is a new one each time. PHONE=1: as on a phone (Chromium).
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { read } from "./read.mjs";
const [kind, url = "http://localhost:8484/demo/", picture] = process.argv.slice(2);
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "arch84-page-")), port = 9300 + process.pid % 500, fox = kind === "firefox";
const p = spawn(kind, fox ? ["--headless", "--no-remote", "--profile", dir, "--remote-debugging-port", port, "--width", 1100, "--height", 1000]
    : ["--headless=new", "--user-data-dir=" + dir, "--remote-debugging-port=" + port, "--window-size=1100,1000", "about:blank"], { stdio: "ignore" });
const nap = ms => new Promise(r => setTimeout(r, ms));
async function until(what, f, s = 30) {
    let last;
    for (const end = Date.now() + s * 1000; Date.now() < end; await nap(150)) try { const v = await f(); if (v) return v; } catch (e) { last = e; }
    throw new Error("never: " + what + (last ? " (" + last.message + ")" : ""));
}
let id = 0, ws;
const open = {};
const call = (method, params = {}) => new Promise((yes, no) => { open[++id] = [yes, no]; ws.send(JSON.stringify({ id, method, params })); });
async function connect(at) {
    ws = new WebSocket(at);
    await new Promise((yes, no) => { ws.onopen = yes; ws.onerror = () => no(new Error("no answer")); });
    ws.onmessage = m => {
        const d = JSON.parse(m.data);
        if (d.id && open[d.id]) { open[d.id][d.error ? 1 : 0](d.error ? new Error(JSON.stringify(d.error) + (d.message || "")) : d.result); delete open[d.id]; }
    };
}
let context, js, go, keys, shot, click, second;
const ESC = fox ? "\uE00C" : "Escape", ENTER = fox ? "\uE007" : "Enter";
if (fox) {
    js = async code => { const r = await call("script.evaluate", { expression: `(async () => JSON.stringify(await (${code})))()`, target: { context }, awaitPromise: true });
        if (r.type !== "success") throw new Error(r.exceptionDetails.text); return r.result.value === undefined ? undefined : JSON.parse(r.result.value); };
    go = to => call("browsingContext.navigate", { context, url: to, wait: "complete" });
    keys = list => call("input.performActions", { context, actions: [{ type: "key", id: "k", actions: list.flatMap(value => ["keyDown", "keyUp"].map(type => ({ type, value }))) }] });
    click = (x, y) => call("input.performActions", { context, actions: [{ type: "pointer", id: "m", actions: [{ type: "pointerMove", x, y }, { type: "pointerDown", button: 0 }, { type: "pointerUp", button: 0 }] }] });
    shot = async () => (await call("browsingContext.captureScreenshot", { context, origin: "document" })).data;
    second = async () => { context = (await call("browsingContext.create", { type: "tab" })).context; };
} else {
    js = async code => { const r = await call("Runtime.evaluate", { expression: `(async () => JSON.stringify(await (${code})))()`, awaitPromise: true });
        if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value === undefined ? undefined : JSON.parse(r.result.value); };
    go = to => call("Page.navigate", { url: to });
    keys = async list => { for (const key of list) for (const type of ["keyDown", "keyUp"])
        await call("Input.dispatchKeyEvent", { type, key, code: "K" + key, ...(type === "keyDown" && key !== ESC ? { text: key === ENTER ? "\r" : key } : {}) }); };
    click = async (x, y) => { for (const type of ["mousePressed", "mouseReleased"]) await call("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }); };
    shot = async () => (await call("Page.captureScreenshot", { captureBeyondViewport: true })).data;
    second = async () => {
        const t = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
        await connect(t.webSocketDebuggerUrl);
    };
}
const LIT = `(() => { const d = document.getElementById("screen").getContext("2d").getImageData(0, 0, 320, 240).data; let s = "";
    for (let i = 0; i < d.length; i += 4) s += Math.max(d[i], d[i + 1], d[i + 2]) > 110 ? 1 : 0; return s; })()`;
const look = async () => { const s = await js(LIT); return read((x, y) => s[y * 320 + x] === "1").join("\n"); };
const over = () => js(`document.getElementById("over").hidden ? "" : document.getElementById("said").textContent`);
const PROMPT = /\]\$ *\??$/;
const prompt = async (what, s) => { let t; await until(what + ": prompt", async () => !await over() && PROMPT.test((t = await look()).trimEnd()), s); return t; };
const see = (what, text, s) => until(what + ": " + text, async () => !await over() && (await look()).replace(/\s/g, "").includes(text.replace(/\s/g, "")), s);    // (lines are cut anywhere)
const line = async text => { await js(`(document.getElementById("screen").focus(), 1)`); await keys([...text, ENTER]); };
const button = async (find, what) => {
    const [x, y] = await until(what || find, () => js(`(() => { const b = ${find}; b.scrollIntoView({ block: "center" }); const r = b.getBoundingClientRect(); return r.width && [Math.round(r.x + r.width / 2), Math.round(r.y + r.height / 2)]; })()`));
    await click(x, y);
};
const named = what => `[...document.querySelectorAll("button")].find(b => (b.querySelector("code") || b).textContent === ${JSON.stringify(what)})`;
const pad = name => `[...document.querySelectorAll("#pad button")].find(b => b.getAttribute("aria-label").split(",")[0] === ${JSON.stringify(name)})`;
const ok = what => console.log("ok   ", what);
try {
    if (fox) {
        await until("Firefox", () => connect(`ws://127.0.0.1:${port}/session`).then(() => true));
        await call("session.new", { capabilities: {} });
        context = (await call("browsingContext.getTree")).contexts[0].context;
    } else {
        const t = await until("Chromium", async () => (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === "page"));
        await connect(t.webSocketDebuggerUrl);
        if (process.env.PHONE) await call("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    }
    await go(url);
    await prompt("start");
    if (picture) fs.writeFileSync(picture, Buffer.from(await shot(), "base64"));
    const [wide, inner] = await js("[document.documentElement.scrollWidth, innerWidth]");
    if (wide > inner) throw new Error(`the page is ${wide} wide, the window ${inner}`);
    ok("starts, and fits " + inner);
    await line("clear");
    await line("echo Kept-$((100+23)) > kept.txt; sync; echo Do$((1))ne");
    await see("typing", "Do1ne");
    await line("clear; echo \"aa''bb//cc))\"");
    await until("the same key twice", async () => ("\n" + await look()).includes("\naa''bb//cc))\n"));
    await go(url + "?2");
    await prompt("loaded again");
    await line("clear; cat kept.txt; date");
    await see("the file", "Kept-123");
    await see("the date", String(new Date().getFullYear()));
    ok("files and date stay");
    await line("clear");
    await line("python -c \"f=lambda n:f(n+1)+1;f(0)\"");
    await see("recursion", "maximum recursion");
    ok("endless recursion");
    await line("clear");
    await line("selftest");
    await see("self-test", "0 lowmem, 0 untested", 90);
    const t = (await look()).match(/(\d+)\/(\d+) passed/);
    if (!t || t[1] !== t[2]) throw new Error(await look());
    ok("self-test " + t[0]);
    await line("clear");
    await prompt("clear");
    await button(pad("7"));
    await see("a key on the page", "]$ 7");
    await button(pad("Backspace"));
    await until("Backspace", async () => !(await look()).includes("]$ 7"));
    ok("keys on the page");
    if (process.env.PHONE) {
        // screen and keys at once, on phones of different heights below the browser's bars
        for (const [width, height] of [[390, 664], [393, 700], [430, 740], [360, 640]]) {
            await call("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 2, mobile: true });
            await nap(300);
            const [top, bottom, wide, key] = await js(`(() => { scrollTo(0, 0); const r = document.querySelector(".device").getBoundingClientRect(); return [r.top, r.bottom, document.documentElement.scrollWidth, document.querySelector("#pad button").offsetHeight]; })()`);
            if (top < 0 || bottom > height || wide > width || key < 32) throw new Error(`${width}x${height}: from ${top} to ${bottom}, ${wide} wide, keys ${key}`);
        }
        ok("screen and keys fit on a phone");
    }
    await line("clear; startx");
    await see("the desktop", "Store");
    await keys(["s", "y", ENTER]);
    await see("System", "S save");
    await keys(["s"]);
    await see("saves", "synced", 10);
    await see("System again, without a key", "S save", 10);
    await keys([ESC]);
    await see("the desktop again", "Store");
    await keys([ESC]);
    await prompt("the desktop left");
    ok("the desktop comes back by itself");
    for (const [what, sign, leave] of [["neofetch", "TI-84"], ["ls -l /", "usr/"], ["edit hello.txt", "hello.txt 1:1", ["q", ENTER]], ["python -c \"print(2**100)\"", "1267650600228229401496703205376"],
        ["cas -s 'x^2-5x+6=0'", "x = 3"], ["startx", "Quit", []], ["sudo pacman -Sy --noconfirm snake", "installed snake"], ["man ls", "usage: ls"], ["selftest", "0 untested"], ["help", "xargs yes"]]) {
        await line("clear");
        await prompt("before " + what);
        await button(named(what));
        await see(what, sign, 60);
        if (leave) await keys([ESC, ...leave]);
        await prompt("after " + what);
        ok("button: " + what);
    }
    await line("clear; echo unsaved > u.txt");
    await button(named("Save files"));
    await see("Save files", "sync");
    await prompt("Save files");
    await line("clear; python -c \"while 1: pass\"");
    await nap(500);
    await keys(Array(30).fill(ESC));
    await nap(1500);
    if (await over()) throw new Error("30 times CLEAR ended it: " + await over());
    await button(named("Restart"));
    await nap(300);
    await prompt("Restart");
    await line("clear; cat u.txt");
    await see("saved before the restart", "unsaved");
    ok("Save files, Restart out of an endless loop, CLEAR many times");
    await line("reboot");
    await until("reboot", async () => (await look()).includes("OK") || await over());
    await prompt("reboot");
    ok("reboot");
    await line("exit");
    await until("exit", async () => (await over()).includes("ended"));
    await button(named("Start again"));
    await prompt("Start again");
    ok("exit, Start again");
    await js("(window.confirm = () => true, 1)");
    await button(named("Erase everything"));
    await nap(500);
    await prompt("Erase everything");
    await line("clear; ls");
    await see("the first files", "hello.txt");
    if ((await look()).includes("u.txt")) throw new Error("not erased");
    ok("Erase everything");
    if (!process.env.PHONE) {
        await second();
        await go(url);
        await until("a second tab", async () => (await over()).includes("another tab"));
        ok("a second tab");
    }
    console.log("ALL OK", kind);
} catch (e) {
    console.log("FAIL", kind, e.message, "| page says:", js && await over().catch(() => ""));
    console.log(js && await look().catch(() => ""));
    if (picture && shot) fs.writeFileSync(picture, Buffer.from(await shot().catch(() => ""), "base64"));
    process.exitCode = 1;
} finally {
    ws?.close();
    p.kill();
    await nap(800);
    fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 });
}
