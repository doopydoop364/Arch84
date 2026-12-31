/* wall.c: the firewall (docs/NETWORK_PLAN.md, 3). Every packet comes through here, between lwIP and the signed frames, and no function of Python gets around it.
 * It sees addresses and ports, no names and no programs. What is not allowed here does not go:
 *   out  to public addresses: TCP, UDP, ping. To the computer (10.84.0.1): ping and its services. Nowhere else, so not to other machines at home
 *   in   answers to what went out (remembered in T), and pings of the computer
 * a84link.py has the same list of closed addresses for the computer's side; test_link.py compares both with Python's own. */
#include "link.h"

#define MANY 16u                /* more than lwIP can have open at once (lwipopts.h). The longest unused one makes room */
#define UDP_MS 120000u          /* how long an answer to UDP and ping may take. (TCP: as long as it is in T) */
static struct { uint32_t to, ms; uint16_t port, own; uint8_t proto; } T[MANY];
/* 10.84.0.2 and 10.84.0.1. Fixed here: with others from Python, any machine at home could be called the computer */
static const uint32_t me = 0x0A540002, host = 0x0A540001;
enum { ICMP = 1, TCP = 6, UDP = 17 };

static uint32_t r32(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }

int wall_up(const uint8_t *own, const uint8_t *computer) {
    wipe(T, sizeof T);
    return r32(own) == me && r32(computer) == host;
}

static uint16_t r16(const uint8_t *p) { return (uint16_t)(p[0] << 8 | p[1]); }

int wall_public(uint32_t a) {
    static const struct { uint32_t net; uint8_t bits; } shut[] = {
        { 0x00000000, 8 },      /* this network */
        { 0x0A000000, 8 },      /* private */
        { 0x64400000, 10 },     /* 100.64: the provider's, and Tailscale */
        { 0x7F000000, 8 },      /* the machine itself */
        { 0xA9FE0000, 16 },     /* 169.254: link-local */
        { 0xAC100000, 12 },     /* 172.16: private */
        { 0xC0000000, 24 },     /* 192.0.0: protocols */
        { 0xC0000200, 24 },     /* 192.0.2, 198.51.100, 203.0.113: for books */
        { 0xC0586300, 24 },     /* 192.88.99: old relays */
        { 0xC0A80000, 16 },     /* 192.168: private */
        { 0xC6120000, 15 },     /* 198.18: measurements */
        { 0xC6336400, 24 },
        { 0xCB007100, 24 },
        { 0xE0000000, 3 }       /* 224 and up: to many at once, reserved, to all */
    };
    for (uint32_t i = 0; i < sizeof shut / sizeof *shut; i++) if (!((a ^ shut[i].net) >> (32 - shut[i].bits))) return 0;
    return 1;
}

static int find(uint8_t proto, uint32_t to, uint16_t port, uint16_t own, uint32_t now) {
    for (uint32_t i = 0; i < MANY; i++)
        if (T[i].proto == proto && T[i].to == to && T[i].port == port && T[i].own == own) return proto == TCP || now - T[i].ms <= UDP_MS ? (int)i : -1;
    return -1;
}

static void keep(uint8_t proto, uint32_t to, uint16_t port, uint16_t own, uint32_t now) {
    uint32_t old = 0;
    for (uint32_t i = 0; i < MANY; i++) {
        if (T[i].proto == proto && T[i].to == to && T[i].port == port && T[i].own == own) { old = i; break; }
        if (T[old].proto && (!T[i].proto || now - T[i].ms > now - T[old].ms)) old = i;
    }
    T[old].proto = proto; T[old].to = to; T[old].port = port; T[old].own = own; T[old].ms = now;
}

/* a whole IPv4 packet without options, not a piece of one. -> length of what is behind the head, 0: no */
static uint32_t whole(const uint8_t *p, uint32_t n) {
    if (n < 28 || p[0] != 0x45 || r16(p + 2) != n || (r16(p + 6) & 0xBFFF)) return 0;     /* (0x4000: "not in pieces", may be set) */
    if (p[9] == TCP && n < 40) return 0;
    return n - 20;
}

int wall_tcp(uint32_t to, uint16_t port) { return to == host ? port == 84 : wall_public(to); }       /* 84: what the bridge offers */

/* p: the first bytes of a packet of n (at least 40, or all) */
int wall_out(const uint8_t *p, uint32_t n, uint32_t now) {
    if (!whole(p, n) || r32(p + 12) != me) return 0;
    uint32_t to = r32(p + 16);
    uint8_t proto = p[9];
    const uint8_t *b = p + 20;
    if (proto == ICMP) {
        if (b[1] || (b[0] != 8 && !(b[0] == 0 && to == host))) return 0;
        if (to != host && !wall_public(to)) return 0;
        if (b[0] == 8) keep(ICMP, to, 0, r16(b + 4), now);
        return 1;
    }
    if (proto != TCP && proto != UDP) return 0;
    uint16_t own = r16(b), port = r16(b + 2);
    if (proto == TCP ? !wall_tcp(to, port) : to == host ? port != 53 : !wall_public(to)) return 0;      /* 53: names */
    keep(proto, to, port, own, now);
    return 1;
}

int wall_in(const uint8_t *p, uint32_t n, uint32_t now) {
    if (!whole(p, n) || r32(p + 16) != me) return 0;
    uint32_t from = r32(p + 12);
    uint8_t proto = p[9];
    const uint8_t *b = p + 20;
    if (from != host && !wall_public(from)) return 0;
    if (proto == ICMP) {
        if (b[0] == 8) return from == host;
        if (b[0] == 0) return find(ICMP, from, 0, r16(b + 4), now) >= 0;
        if ((b[0] != 3 && b[0] != 11) || n < 56) return 0;          /* it could not be delivered: with the beginning of what we sent */
        const uint8_t *q = b + 8;
        if (q[0] != 0x45 || r32(q + 12) != me) return 0;
        if (q[9] == ICMP) return find(ICMP, r32(q + 16), 0, r16(q + 24), now) >= 0;
        return (q[9] == TCP || q[9] == UDP) && find(q[9], r32(q + 16), r16(q + 22), r16(q + 20), now) >= 0;
    }
    if (proto == TCP && (b[13] & 0x12) == 2) return 0;              /* somebody wants to begin a connection to us */
    return (proto == TCP || proto == UDP) && find(proto, from, r16(b), r16(b + 2), now) >= 0;
}
