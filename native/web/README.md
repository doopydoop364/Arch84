# Arch84 in a browser

The page is in `progress/demo`: https://doopydoop364.github.io/Arch84/demo/. It is the native build once more, as WebAssembly: MicroPython,
the C of `native/mpflash/port` and the packs with all modules. `web.c` stands in for EVOKER, TI's OS and the chip.

    KEY_INPUT=1 bash native/mpflash/tools/build_flash.sh --no-emu     # first: the names and the modules come from there
    DEMO=1 bash native/web/build.sh /some/folder                      # -> progress/demo (without DEMO only the folder)
    node native/web/test.mjs /some/folder "ls -l /" "selftest"        # runs it without a page; screen.ppm is what it shows
    node native/web/test_page.mjs firefox                             # and chromium: the page itself, served on port 8484

`progress/demo` is what is published, with the next push to `main` that has it. Make it again after a release; it needs Clang with WebAssembly and
wasm-ld. `test_web.py` runs what is there.

How it works:

- **Two threads.** Python waits for keys in the middle of its work, which a page may not do. So it runs in a worker (`worker.js`) and sleeps on
  shared memory (`Atomics.wait`); the page (`app.js`) puts keys there and draws the picture. Browsers give shared memory only to pages with two
  headers that GitHub Pages does not send: `sw.js`, a service worker for this folder only, adds them. That is why the first visit loads twice.
- **Files.** Each list that Arch84 writes to the Archive goes to IndexedDB, in the same order: if the page is closed in between, it is as if the
  calculator had lost its power there.
- **Memory.** Nobody can look into WebAssembly's local variables, so the garbage collection could free what is still used. See `collect()` in
  `web.c`; `test.mjs --stress` proves it (self-test 265/265 with a collection every 16 steps, and everything free overwritten).
- **Network.** `net.js` is the bridge: it reads the requests that Arch84 draws at the bottom of the picture, fetches from the update site, which is on
  the same host as the page, and answers in the same frames. Nothing else may be asked. The bridge also checks the index's signature; here it is
  only as safe as the page itself, which comes from the same place.
- **Exceptions** (`setjmp`): `jump.c`, with LLVM's `-wasm-enable-sjlj`.
- **The font** is our own (`mk_font.py`), drawn from lines. TI's (`port/ti_font.h`) must not be on the page.

Left out: background jobs and the app switcher (they change stacks), other EVOKER programs, updates of itself.
