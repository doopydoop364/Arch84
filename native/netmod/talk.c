/* talk.c: names and TCP connections for Python (A84IP.py). lwIP does the work; here are the numbers Python knows a connection by, and what came and is not read yet.
 * That is copied out of lwIP's few packet buffers at once: a connection nobody reads must not take them from the others. Its window is as large as `b`, so all fits. */
#include "mod.h"
#include "link.h"
#include "lwip/dns.h"
#include "lwip/priv/tcp_priv.h"
#include "lwip/tcp.h"
#include <string.h>

#define TALKS 3
static struct talk {
    struct tcp_pcb *p;                      /* NULL: lwIP has it no more, or goes on alone */
    uint8_t used, open, ended, shut, broken, held;      /* held: remote.c has it; ended: nothing more comes; shut: we send nothing more */
    uint16_t at, many;
    uint8_t b[TCP_WND];
} C[TALKS];

static void alone(struct talk *c) {
    tcp_arg(c->p, NULL);
    tcp_recv(c->p, NULL);
    tcp_err(c->p, NULL);
    c->p = NULL;
}

static err_t came(void *x, struct tcp_pcb *p, struct pbuf *q, err_t e) {
    struct talk *c = x;
    (void)p; (void)e;
    if (!q) {
        c->ended = 1;
        if (c->shut) alone(c);              /* (lwIP frees it some time later and says nothing) */
        return ERR_OK;
    }
    if (q->tot_len > sizeof c->b - c->many) return ERR_MEM;
    for (struct pbuf *r = q; r; r = r->next)
        for (uint32_t i = 0; i < r->len; ) {
            uint32_t to = (c->at + c->many) % sizeof c->b, k = r->len - i;
            if (k > sizeof c->b - to) k = sizeof c->b - to;
            memcpy(c->b + to, (uint8_t *)r->payload + i, k);
            c->many = (uint16_t)(c->many + k);
            i += k;
        }
    pbuf_free(q);
    return ERR_OK;
}

static void gone(void *x, err_t e) {        /* (lwIP has freed it already) */
    struct talk *c = x;
    c->p = NULL;
    if (e != ERR_CLSD) c->broken = 1;
}

static err_t there(void *x, struct tcp_pcb *p, err_t e) {
    (void)p; (void)e;
    ((struct talk *)x)->open = 1;
    return ERR_OK;
}

static int open_(const uint8_t *arg, uint32_t n) {
    if (n < 6) return NET_BAD;
    uint16_t port = (uint16_t)(arg[4] << 8 | arg[5]);
    ip_addr_t to;
    IP4_ADDR(&to, arg[0], arg[1], arg[2], arg[3]);
    if (!port || !wall_tcp(lwip_ntohl(ip4_addr_get_u32(&to)), port)) return NET_SHUT;
    int i = 0;
    while (C[i].used) if (++i == TALKS) return NET_BAD;
    struct talk *c = &C[i];
    memset(c, 0, offsetof(struct talk, b));
    if (!(c->p = tcp_new())) return NET_BAD;
    tcp_arg(c->p, c);
    tcp_recv(c->p, came);
    tcp_err(c->p, gone);
    if (tcp_connect(c->p, &to, port, there)) {
        struct tcp_pcb *p = c->p;
        alone(c);
        tcp_abort(p);
        return NET_BAD;
    }
    c->used = 1;
    return i;
}

static int write_(struct talk *c, const uint8_t *b, uint32_t n) {
    if (c->broken || !c->p || c->shut) return NET_CUT;
    if (!c->open) return NET_WAIT;
    if (n > tcp_sndbuf(c->p)) n = tcp_sndbuf(c->p);
    if (!n || tcp_write(c->p, b, (uint16_t)n, TCP_WRITE_FLAG_COPY)) return 0;
    tcp_output(c->p);
    return (int)n;
}

static int read_(struct talk *c, uint8_t *to, uint32_t n) {
    uint32_t got = 0;
    while (got < n && c->many) {
        uint32_t k = n - got;
        if (k > c->many) k = c->many;
        if (k > sizeof c->b - c->at) k = sizeof c->b - c->at;
        memcpy(to + got, c->b + c->at, k);
        c->at = (uint16_t)((c->at + k) % sizeof c->b);
        c->many = (uint16_t)(c->many - k);
        got += k;
    }
    if (got) {
        if (c->p) tcp_recved(c->p, (uint16_t)got);
        return (int)got;
    }
    return c->broken ? NET_CUT : c->ended ? 0 : NET_WAIT;
}

/* all: Python forgets it; else: only our side ends, what the other one says still comes */
static int end(struct talk *c, int all) {
    if (c->p && all) {
        struct tcp_pcb *p = c->p;
        alone(c);
        if (tcp_close(p)) tcp_abort(p);
    } else if (c->p && !c->shut) {
        if (!c->open || tcp_shutdown(c->p, 0, 1)) return NET_BAD;
        c->shut = 1;
        if (c->ended) alone(c);
    }
    if (all) c->used = 0;
    return 0;
}

static int left(void) {
    int n = 0;
    for (struct tcp_pcb *p = tcp_active_pcbs; p; p = p->next) n += p->unsent || p->unacked;
    return n;
}

/* names: one at a time. The number tells the answer to an earlier question */
static uint32_t question;
static int32_t state;
static ip_addr_t found;

static void answer(const char *name, const ip_addr_t *a, void *x) {
    (void)name;
    if ((uint32_t)(uintptr_t)x != question || state != NET_WAIT) return;
    state = a ? 0 : NET_BAD;
    if (a) found = *a;
}

static int look(const uint8_t *arg, uint32_t n) {
    char name[DNS_MAX_NAME_LENGTH];
    if (!n || n >= sizeof name) return NET_BAD;
    memcpy(name, arg, n);
    name[n] = 0;
    ip_addr_t dns, a;
    IP4_ADDR(&dns, 10, 84, 0, 1);
    dns_setserver(0, &dns);
    question++;
    state = NET_WAIT;
    err_t e = dns_gethostbyname(name, &a, answer, (void *)(uintptr_t)question);
    if (e == ERR_OK) { found = a; state = 0; }
    else if (e != ERR_INPROGRESS) state = NET_BAD;
    return 0;
}

int talk_hold(int i) { return i < TALKS && C[i].used && !C[i].held && (C[i].held = 1); }
int talk_read(int i, uint8_t *to, uint32_t n) { return read_(&C[i], to, n); }
int talk_write(int i, const uint8_t *b, uint32_t n) { return write_(&C[i], b, n); }

int talk(int what, uint8_t *arg, uint32_t n) {
    if (what == NET_LOOK) return look(arg, n);
    if (what == NET_OPEN) return open_(arg, n);
    if (what == NET_LEFT) return left();
    if (what == NET_FOUND) {
        if (n < 4) return NET_BAD;
        if (question && !state) for (int i = 0; i < 4; i++) arg[i] = ip4_addr_get_byte(&found, i);
        return question ? state : NET_BAD;
    }
    if (n < 4 || arg[0] >= TALKS || !C[arg[0]].used) return NET_BAD;
    struct talk *c = &C[arg[0]];
    if (what == NET_END && arg[1]) remote_end(arg[0]);
    else if (c->held) return NET_BAD;
    if (what == NET_WRITE) return write_(c, arg + 4, n - 4);
    if (what == NET_READ) return read_(c, arg, n);
    if (what == NET_END) return end(c, arg[1]);
    return NET_BAD;
}
