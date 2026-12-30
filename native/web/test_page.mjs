// The page in a real browser without a window: node native/web/test_page.mjs chromium|firefox [URL] [PICTURE.png]
// types a command, saves, loads the page again and looks if the file is still there. The profile is a new one each time.
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
const [kind, url = "http://localhost:8484/demo/", picture] = process.argv.slice(2);
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "arch84-page-")), port = 9300 + process.pid % 500, fox = kind === "firefox";
const size = process.env.SIZE || "1100,900";
const p = spawn(kind, fox ? ["--headless", "--no-remote", "--profile", dir, "--remote-debugging-port", port, "--width", size.split(",")[0], "--height", size.split(",")[1]]
    : ["--headless=new", "--user-data-dir=" + dir, "--remote-debugging-port=" + port, "--window-size=" + size, "about:blank"], { stdio: "ignore" });
const nap = ms => new Promise(r => setTimeout(r, ms));
async function until(what, f, s = 30) {
    for (const end = Date.now() + s * 1000; Date.now() < end; await nap(200)) try { const v = await f(); if (v) return v; } catch { }
    throw new Error("never: " + what);
}
let id = 0, ws;
const open = {};
const call = (method, params = {}) => new Promise((yes, no) => { open[++id] = [yes, no]; ws.send(JSON.stringify({ id, method, params })); });
async function connect(at) {
    ws = new WebSocket(at);
    await new Promise((yes, no) => { ws.onopen = yes; ws.onerror = no; });
    ws.onmessage = m => {
        const d = JSON.parse(m.data);
        if (d.id && open[d.id]) { open[d.id][d.error ? 1 : 0](d.error ? new Error(JSON.stringify(d.error) + (d.message || "")) : d.result); delete open[d.id]; }
    };
}
let js, go, keys, shot, context;
try {
    if (fox) {
        await until("Firefox", () => connect(`ws://127.0.0.1:${port}/session`).then(() => true));
        await call("session.new", { capabilities: {} });
        context = (await call("browsingContext.getTree")).contexts[0].context;
        go = to => call("browsingContext.navigate", { context, url: to, wait: "complete" });
        js = async code => { const r = await call("script.evaluate", { expression: `(async () => JSON.stringify(await (${code})))()`, target: { context }, awaitPromise: true });
            if (r.type !== "success") throw new Error(JSON.stringify(r.exceptionDetails.text)); return r.result.value === undefined ? undefined : JSON.parse(r.result.value); };
        const code = { Enter: "\uE007" };
        keys = list => call("input.performActions", { context, actions: [{ type: "key", id: "k", actions: list.flatMap(k => ["keyDown", "keyUp"].map(type => ({ type, value: code[k] || k }))) }] });
        shot = async () => (await call("browsingContext.captureScreenshot", { context, origin: "document" })).data;
    } else {
        const list = await until("Chromium", async () => (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === "page"));
        await connect(list.webSocketDebuggerUrl);
        go = to => call("Page.navigate", { url: to });
        js = async code => { const r = await call("Runtime.evaluate", { expression: `(async () => JSON.stringify(await (${code})))()`, awaitPromise: true });
            if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails)); return r.result.value === undefined ? undefined : JSON.parse(r.result.value); };
        keys = async list => { for (const key of list) for (const type of ["keyDown", "keyUp"])
            await call("Input.dispatchKeyEvent", { type, key, code: "K" + key, ...(type === "keyDown" ? { text: key === "Enter" ? "\r" : key } : {}) }); };
        shot = async () => (await call("Page.captureScreenshot", { captureBeyondViewport: true })).data;
    }
    const screen = `(() => { const c = document.getElementById("screen"); return [...c.getContext("2d").getImageData(0, 0, 320, 240).data]; })()`;
    let last;
    const still = (what, s) => until(what, async () => {           // the picture is there, and stays as it is for a second
        if (!await js(`document.getElementById("over").hidden`)) return false;
        const a = JSON.stringify(await js(screen));
        await nap(1000);
        return a === JSON.stringify(await js(screen)) && a !== last && (last = a);
    }, s);
    const line = async (text, s) => { await js(`document.getElementById("screen").focus()`); await keys([...text, "Enter"]); await still(text, s); };
    await go(url);
    await still("the prompt");
    console.log("starts:", await js("crossOriginIsolated"));
    await line("echo Kept-123 > kept.txt; sync");
    await line("clear");
    await line("python -c \"f=lambda n:f(n+1)+1;f(0)\"");
    // the keys on the page, with the mouse: 7 * 6 of Python's, by the names that a screen reader hears
    await js(`(document.getElementById("pad").scrollIntoView({ block: "end" }), 1)`);
    const click = async name => {
        const [x, y] = await js(`(() => { const r = [...document.querySelectorAll("#pad button")].find(b => b.getAttribute("aria-label").split(",")[0] === ${JSON.stringify(name)}).getBoundingClientRect(); return [Math.round(r.x + r.width / 2), Math.round(r.y + r.height / 2)]; })()`);
        if (fox) await call("input.performActions", { context, actions: [{ type: "pointer", id: "m", actions: [{ type: "pointerMove", x, y }, { type: "pointerDown", button: 0 }, { type: "pointerUp", button: 0 }] }] });
        else for (const type of ["mousePressed", "mouseReleased"]) await call("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
    };
    await click("7");
    await still("a 7 by the mouse");
    await click("Backspace");
    await still("and it is gone");
    if (process.env.LINE) await line(process.env.LINE, 90);
    if (picture) fs.writeFileSync(picture.replace(".png", "-1.png"), Buffer.from(await shot(), "base64"));
    await go(url + "?2");
    await still("the prompt again");
    await line("clear");
    await line("cat kept.txt; date");
    if (picture) fs.writeFileSync(picture, Buffer.from(await shot(), "base64"));
    const count = await js(`new Promise(r => { const q = indexedDB.open("arch84", 1); q.onsuccess = () => { const a = q.result.transaction("lists").objectStore("lists").count(); a.onsuccess = () => r(a.result); }; })`);
    console.log("lists kept:", count);
} catch (e) {
    console.log("FAIL", e.message, js && await js(`document.getElementById("said").textContent`).catch(() => ""));
    process.exitCode = 1;
} finally {
    ws?.close();
    p.kill();
    await nap(500);
    fs.rmSync(dir, { recursive: true, force: true });
}
