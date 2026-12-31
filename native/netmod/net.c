/* net.c: lwIP in the module: one wire without hardware addresses. link.c puts its packets into frames and takes them out. */
#include "mod.h"
#include "link.h"
#include "lwip/icmp.h"
#include "lwip/inet_chksum.h"
#include "lwip/init.h"
#include "lwip/ip.h"
#include "lwip/netif.h"
#include "lwip/raw.h"
#include "lwip/timeouts.h"
#include <string.h>

static const mod_api *A;            /* of the call that runs now */
static struct netif wire;
static uint8_t up;

uint32_t sys_now(void) { return A->ms(A); }
uint32_t mod_rand(void) { uint32_t x; return A->random(A, &x, 4) ? x : A->ms(A) * 1103515245u; }

/* waiting to go out. Full: lost, as on every wire (TCP sends it again) */
#define QUEUE 8
static struct pbuf *out[QUEUE];
static uint8_t first, many;

int link_get(int i, uint8_t *to, uint32_t room) {
    if (i >= many) return 0;
    struct pbuf *p = out[(first + i) % QUEUE];
    return p->tot_len > room ? -1 : pbuf_copy_partial(p, to, p->tot_len, 0);
}

void link_done(int n) {
    for (; n-- && many; many--) {
        pbuf_free(out[first]);
        first = (first + 1) % QUEUE;
    }
}

static err_t send_(struct netif *n, struct pbuf *p, const ip4_addr_t *to) {
    (void)n; (void)to;
    uint8_t head[40];
    pbuf_copy_partial(p, head, sizeof head, 0);
    if (!wall_out(head, p->tot_len, sys_now())) return ERR_RTE;
    if (many == QUEUE) return ERR_MEM;
    struct pbuf *q = pbuf_clone(PBUF_RAW, PBUF_RAM, p);     /* (TCP keeps p and changes it for the next time) */
    if (!q) return ERR_MEM;
    out[(first + many++) % QUEUE] = q;
    return ERR_OK;
}

static err_t begin(struct netif *n) {
    n->name[0] = 'a'; n->name[1] = '8';
    n->output = send_;
    n->mtu = 1200;
    return ERR_OK;
}

void link_take(uint8_t *b, uint32_t n) {
    struct pbuf *p = n <= 1500 && wall_in(b, n, sys_now()) ? pbuf_alloc(PBUF_RAW, (uint16_t)n, PBUF_POOL) : NULL;
    if (!p) return;
    pbuf_take(p, b, (uint16_t)n);
    if (wire.input(p, &wire)) pbuf_free(p);
}

int link_random(uint8_t *to, uint32_t n) { return A->random(A, to, n); }
int link_sha(const uint8_t *p, uint32_t n, uint8_t *to) { return A->sha256(A, p, n, to); }
int link_keys(int what, mod_pair *p) { return A->keys(A, what, p); }
typedef struct { mod_pair p; uint8_t me[8]; } pair_me;
int link_id(uint8_t *to) {
    pair_me x;
    int r = link_keys(KEYS_ID, &x.p);
    memcpy(to, x.me, 8);
    return r;
}
int link_key(const uint8_t *who, uint8_t *to) {
    pair_me x;
    memcpy(x.p.who, who, 8);
    int r = link_keys(KEYS_GET, &x.p);
    if (r) memcpy(to, x.p.key, 32);
    wipe(&x, sizeof x);
    return r;
}
int link_ask(int what, char *code, const char *who) { return A->ask(A, what, code, who); }
static int ask(const char *number, const char *who) { return link_ask(ASK_PAIR, (char *)(uintptr_t)number, who); }

static int pairing(int what) {
    if (what == 0) { if (!pair_begin()) return NET_BAD; link_say(); return 0; }
    if (what == 1) return pair_step();
    int r = pair_ask(ask);
    link_again();                       /* (a new pair counts at once) */
    return r;
}

/* ping: one at a time */
static struct raw_pcb *ping;
static ip_addr_t whom;
static uint16_t id, seq;
static uint32_t since;
static int32_t took;

static uint8_t pong(void *x, struct raw_pcb *r, struct pbuf *p, const ip_addr_t *from) {
    (void)x; (void)r;
    struct icmp_echo_hdr h;
    if (pbuf_copy_partial(p, &h, sizeof h, IP_HLEN) != sizeof h || ICMPH_TYPE(&h) != ICMP_ER || h.id != id || h.seqno != seq || !ip_addr_cmp(from, &whom)) return 0;
    if (took == NET_WAIT) took = (int32_t)(sys_now() - since);
    pbuf_free(p);
    return 1;
}

static int echo(const uint8_t *arg, uint32_t n) {
    if (n < 4 || n > 68) return NET_BAD;
    if (!ping) {
        if (!(ping = raw_new(IP_PROTO_ICMP))) return NET_BAD;
        raw_recv(ping, pong, NULL);
        raw_bind(ping, IP_ADDR_ANY);
        id = (uint16_t)mod_rand();
    }
    struct pbuf *p = pbuf_alloc(PBUF_IP, (uint16_t)(sizeof(struct icmp_echo_hdr) + n - 4), PBUF_RAM);
    if (!p) return NET_BAD;
    struct icmp_echo_hdr *h = p->payload;
    IP4_ADDR(&whom, arg[0], arg[1], arg[2], arg[3]);
    seq++;
    ICMPH_TYPE_SET(h, ICMP_ECHO);
    ICMPH_CODE_SET(h, 0);
    h->chksum = 0;
    h->id = id;
    h->seqno = seq;
    for (uint32_t i = 4; i < n; i++) ((uint8_t *)(h + 1))[i - 4] = arg[i];
    h->chksum = inet_chksum(h, p->len);
    since = sys_now();
    took = NET_WAIT;
    err_t e = raw_sendto(ping, p, &whom);
    pbuf_free(p);
    return e == ERR_RTE ? NET_SHUT : e ? NET_BAD : 0;
}

int net_main(const mod_api *api, int what, uint8_t *arg, uint32_t n) {
    A = api;
    if (what == NET_UP) {
        if (n < 8 || up || !wall_up(arg, arg + 4)) return NET_BAD;
        ip4_addr_t a, m, g;
        IP4_ADDR(&a, arg[0], arg[1], arg[2], arg[3]);
        IP4_ADDR(&g, arg[4], arg[5], arg[6], arg[7]);
        IP4_ADDR(&m, 255, 255, 255, 0);
        lwip_init();
        if (!netif_add(&wire, &a, &m, &g, NULL, begin, ip_input)) return NET_BAD;
        netif_set_default(&wire);
        netif_set_link_up(&wire);
        netif_set_up(&wire);
        if (!link_up()) return NET_BAD;
        took = NET_WAIT;
        up = 1;
        return 0;
    }
    if (what == NET_WHO || what == NET_FORGET) {
        pair_me x;
        if (n < 24) return NET_BAD;
        memcpy(x.p.who, arg, 8);
        int r = link_keys(what == NET_WHO ? KEYS_NTH + (arg[0] & 15) : KEYS_DROP, &x.p);
        if (r && what == NET_WHO) { memcpy(arg, x.p.who, 8); memcpy(arg + 8, x.p.name, 16); }
        if (r && up && what == NET_FORGET) link_again();
        return r ? 0 : NET_BAD;
    }
    if (what == NET_SSH && n && arg[0] == SSH_FORGET) return remote_forget(arg, n);
    if (what == NET_SSH && n && arg[0] == SSH_MINE) return remote_mine(arg, n);
    if (!up) return NET_DOWN;
    int r = NET_BAD;
    if (what == NET_IN) r = link_in(arg, n);
    else if (what == NET_OUT) {
        netif_poll(&wire);              /* (first what the last packets and the clock bring) */
        sys_check_timeouts();
        return link_out(arg, n, sys_now());
    } else if (what == NET_STATE) r = link_state();
    else if (what == NET_PAIR) r = n ? pairing(arg[0]) : NET_BAD;
    else if (what == NET_PING) r = echo(arg, n);
    else if (what == NET_PONG) { netif_poll(&wire); return took; }
    else if (what == NET_SSH) r = remote(arg, n);
    else if (what >= NET_LOOK && what <= NET_LEFT) r = talk(what, arg, n);
    netif_poll(&wire);                  /* what went to ourselves */
    sys_check_timeouts();
    return r;
}
