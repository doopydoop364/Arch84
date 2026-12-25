/* mem: a native memory + speed probe for Arch84 on the jailbroken Evo.
 * Shows how much contiguous RAM a native app can touch (no MicroPython object
 * tax, no GC, no fragmentation) and how fast it runs, next to the ~45 KB the
 * Python shell has. Direct AppAPI; CLEAR exits. No libc, float or malloc. */
#include "evo_api.h"
#include "evo_lib.h"

#define BUFBYTES 50000u          /* a single contiguous native buffer, in BSS */
static unsigned char buf[BUFBYTES];

EVO_ENTRY {
    /* touch every byte so the region is really ours, and keep a checksum so the
     * compiler cannot optimise the walk away */
    unsigned int sum = 0;
    for (unsigned int i = 0; i < BUFBYTES; i++) buf[i] = (unsigned char)(i * 7u + 1u);
    for (unsigned int i = 0; i < BUFBYTES; i++) sum += buf[i];

    /* speed: how many adds in ~500 ms of native ARM */
    unsigned int t0 = api->ticks();
    unsigned int ops = 0, acc = 0;
    while (api->ticks() - t0 < 500u) {
        for (int k = 0; k < 20000; k++) acc += k ^ ops;
        ops += 20000u;
    }
    unsigned int ms = api->ticks() - t0;

    for (;;) {
        api->clear(C_CREAM);
        draw_app_header(api, "ARCH84 NATIVE", C_BLUE);
        api->draw_text_center(160, 40, "memory + speed probe", C_DGRAY, 1);

        api->draw_text(16, 70, "contiguous buffer", C_DARK, 1);
        draw_int(api, 210, 70, (int)BUFBYTES, C_BLUE, 1);
        api->draw_text(250, 70, "bytes", C_DARK, 1);

        api->draw_text(16, 92, "touched, checksum", C_DARK, 1);
        draw_int(api, 210, 92, (int)sum, C_BLUE, 1);

        api->draw_text(16, 114, "native adds", C_DARK, 1);
        draw_int(api, 210, 114, (int)ops, C_RED, 2);
        api->draw_text(16, 136, "in milliseconds", C_DARK, 1);
        draw_int(api, 210, 136, (int)ms, C_BLUE, 1);

        api->draw_text(16, 160, "(python shell: ~20-45 KB heap, far slower)", C_DGRAY, 1);
        draw_app_footer(api, "CLEAR  EXIT");
        api->present();
        if (api->wait_key() == K_CLEAR) break;
    }
    (void)acc;
    return 0;
}
