/* BubbleNet - libreria di presenza. Vedi include/bubblenet.h */
#include "bubblenet.h"

#include <string.h>

/* Etichette diverse: anche con la stessa chiave i due segnali non si collegano. */
#define LABEL_LEN 16
static const char TOKEN_LABEL[BN_SIGNALS][LABEL_LEN + 1] = {"bubblenet-luogo1", "bubblenet-nucleo"};

/* ---- utilita' ---------------------------------------------------------- */

static void put_u32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

static int is_signal(int s) { return s == BN_SIGNAL_PLACE || s == BN_SIGNAL_CORE; }

static int is_on(const bn_node *n, int s)
{
    return n->cfg.sig[s].enabled && (s == BN_SIGNAL_PLACE || n->n_peers > 0);
}

static void push_event(bn_node *n, int32_t type, int32_t arg, int64_t now)
{
    uint32_t i;
    if (n->ev_count == BN_MAX_EVENTS) { /* si perde il piu' vecchio */
        n->ev_head = (n->ev_head + 1) % BN_MAX_EVENTS;
        n->ev_count--;
    }
    i = (n->ev_head + n->ev_count) % BN_MAX_EVENTS;
    n->events[i].type = type;
    n->events[i].arg = arg;
    n->events[i].at_ms = now;
    n->ev_count++;
}

static void set_state(bn_node *n, int32_t s, int64_t now)
{
    if (n->state != s) {
        n->state = s;
        n->state_since_ms = now;
    }
}

static int tag_is_mine(const bn_node *n, const uint8_t tag[BN_TAG_LEN])
{
    return memcmp(tag, n->tag, BN_TAG_LEN) == 0 ||
           memcmp(tag, n->prev_tag, BN_TAG_LEN) == 0;
}

/* ---- token ------------------------------------------------------------- */

int bn_token_derive(const bn_platform *plat, const uint8_t key[BN_KEY_LEN],
                    int signal, uint32_t period, uint8_t out[BN_TOKEN_LEN])
{
    uint8_t msg[LABEL_LEN + 4];
    uint8_t mac[32];
    if (!plat || !plat->hmac_sha256 || !key || !out || !is_signal(signal)) return BN_ERR_ARG;
    memcpy(msg, TOKEN_LABEL[signal], LABEL_LEN);
    put_u32(msg + LABEL_LEN, period);
    if (plat->hmac_sha256(plat->user, key, BN_KEY_LEN, msg, sizeof(msg), mac) != 0)
        return BN_ERR_CRYPTO;
    memcpy(out, mac, BN_TOKEN_LEN);
    return BN_OK;
}

static uint32_t period_at(const bn_node *n, int64_t now)
{
    return (uint32_t)((now + n->unix_offset_ms) / 1000 / n->cfg.token_period_s);
}

static int refresh_tokens(bn_node *n, int64_t now)
{
    uint32_t period, i, k;
    int rc;
    if (!n->time_set) return BN_ERR_NO_TIME;
    period = period_at(n, now);
    for (i = 0; i < BN_SIGNALS; i++) {
        bn_channel *c = &n->ch[i];
        if (c->valid && c->period == period) continue;
        rc = bn_token_derive(&n->plat, c->key, (int)i, period, c->token);
        if (rc != BN_OK) return rc;
        c->period = period;
        c->valid = 1;
    }
    for (i = 0; i < n->n_peers; i++) {
        bn_peer *p = &n->peers[i];
        if (p->valid && p->period == period) continue;
        for (k = 0; k < 3; k++) {
            rc = bn_token_derive(&n->plat, p->key, BN_SIGNAL_CORE, period + k - 1, p->token[k]);
            if (rc != BN_OK) return rc;
        }
        p->period = period;
        p->valid = 1;
    }
    return BN_OK;
}

static int find_peer(const bn_node *n, const uint8_t token[BN_TOKEN_LEN])
{
    uint32_t i, k;
    for (i = 0; i < n->n_peers; i++)
        for (k = 0; k < 3; k++)
            if (n->peers[i].valid &&
                memcmp(n->peers[i].token[k], token, BN_TOKEN_LEN) == 0)
                return (int)i;
    return -1;
}

/* ---- configurazione e avvio -------------------------------------------- */

void bn_config_default(bn_config *c)
{
    bn_signal_config *p, *k;
    if (!c) return;
    p = &c->sig[BN_SIGNAL_PLACE];
    p->enabled = 1;
    p->policy = BN_POLICY_DAVIDE;
    p->c_permille = 500;
    p->t_min_ms = 1000;
    p->t_max_ms = 15000;
    p->enter_rssi = -88;
    p->stay_rssi = -94;
    p->confirm_scans = 2;
    p->exit_cycles = 3;
    p->exit_min_ms = 20000;
    /* Il nucleo e' tollerante. Basta un annuncio, perche' un token che combacia
     * su 64 bit non e' un caso. Per incontrarsi serve un segnale appena decente
     * (pensato per +8 dBm), altrimenti ci si "incontra" a centinaia di metri; da
     * li' in poi qualsiasi segnale vale, e si aspetta a lungo prima di salutare. */
    k = &c->sig[BN_SIGNAL_CORE];
    k->enabled = 1;
    k->policy = BN_POLICY_TRICKLE;
    k->c_permille = 500;
    k->t_min_ms = 1000;
    k->t_max_ms = 15000;
    k->enter_rssi = -90;
    k->stay_rssi = -127;
    k->confirm_scans = 1;
    k->exit_cycles = 3;
    k->exit_min_ms = 90000;
    c->token_period_s = 900;
    c->align_ms = 3000;
    c->verdict_timeout_ms = 10000;
    c->keepalive_ms = 60000;
}

size_t bn_node_size(void) { return sizeof(bn_node); }

int bn_init(bn_node *n, const bn_config *cfg, const bn_platform *plat,
            const uint8_t place_key[BN_KEY_LEN], const uint8_t core_key[BN_KEY_LEN],
            int64_t now)
{
    int i;
    if (!n || !cfg || !plat || !place_key || !core_key || !plat->hmac_sha256 ||
        !plat->sign || cfg->token_period_s == 0)
        return BN_ERR_ARG;
    for (i = 0; i < BN_SIGNALS; i++) {
        const bn_signal_config *s = &cfg->sig[i];
        if (s->t_min_ms == 0 || s->t_max_ms < s->t_min_ms || s->t_max_ms > 3600000u ||
            s->c_permille == 0 || s->c_permille > 900 || s->confirm_scans == 0 ||
            s->policy < BN_POLICY_FIXED || s->policy > BN_POLICY_TRICKLE)
            return BN_ERR_ARG;
    }
    memset(n, 0, sizeof(*n));
    n->cfg = *cfg;
    n->plat = *plat;
    memcpy(n->ch[BN_SIGNAL_PLACE].key, place_key, BN_KEY_LEN);
    memcpy(n->ch[BN_SIGNAL_CORE].key, core_key, BN_KEY_LEN);
    for (i = 0; i < BN_SIGNALS; i++) {
        n->ch[i].t_ms = cfg->sig[i].policy == BN_POLICY_FIXED ? cfg->sig[i].t_max_ms
                                                              : cfg->sig[i].t_min_ms;
        n->ch[i].next_scan_ms = now;
    }
    n->state = BN_SEARCH;
    n->state_since_ms = now;
    n->last_report_ms = now;
    return BN_OK;
}

int bn_set_time(bn_node *n, int64_t now, int64_t unix_ms)
{
    if (!n || unix_ms < now) return BN_ERR_ARG;
    n->unix_offset_ms = unix_ms - now;
    n->time_set = 1;
    return refresh_tokens(n, now);
}

int bn_peer_add(bn_node *n, const uint8_t key[BN_KEY_LEN])
{
    if (!n || !key) return BN_ERR_ARG;
    if (n->n_peers == BN_MAX_PEERS) return BN_ERR_FULL;
    memset(&n->peers[n->n_peers], 0, sizeof(bn_peer));
    memcpy(n->peers[n->n_peers].key, key, BN_KEY_LEN);
    return (int)n->n_peers++;
}

/* ---- annuncio ---------------------------------------------------------- */

int bn_beacon_build(bn_node *n, int signal, int64_t now, uint8_t out[BN_BEACON_MAX_LEN])
{
    int rc;
    if (!n || !out || !is_signal(signal)) return BN_ERR_ARG;
    if (!is_on(n, signal)) return 0;
    rc = refresh_tokens(n, now);
    if (rc != BN_OK) return rc;
    out[0] = (uint8_t)((BN_PROTOCOL_VERSION << 3) | (signal << 2));
    memcpy(out + 1, n->ch[signal].token, BN_TOKEN_LEN);
    if (signal == BN_SIGNAL_CORE) return BN_BEACON_CORE_LEN;
    out[0] |= (uint8_t)(n->state & 3);
    if (n->state == BN_BUBBLE) {
        memcpy(out + 9, n->tag, BN_TAG_LEN);
        out[13] = n->members;
    } else {
        memset(out + 9, 0, BN_TAG_LEN);
        out[13] = 0; /* quanti ne vedo non va detto a tutti */
    }
    return BN_BEACON_PLACE_LEN;
}

/* ---- ascolto ----------------------------------------------------------- */

static bn_neighbor *find_neighbor(bn_node *n, const uint8_t token[BN_TOKEN_LEN])
{
    uint32_t i;
    for (i = 0; i < BN_MAX_NEIGHBORS; i++)
        if (n->nb[i].used && memcmp(n->nb[i].token, token, BN_TOKEN_LEN) == 0)
            return &n->nb[i];
    return NULL;
}

/* Posto libero, o quello del candidato piu' debole se il nuovo e' piu' forte.
 * Un vicino gia' confermato non viene mai sfrattato. */
static bn_neighbor *take_slot(bn_node *n, int rssi)
{
    uint32_t i;
    bn_neighbor *weak = NULL;
    for (i = 0; i < BN_MAX_NEIGHBORS; i++) {
        bn_neighbor *b = &n->nb[i];
        if (!b->used) return b;
        if (!b->confirmed && (!weak || b->rssi < weak->rssi)) weak = b;
    }
    return (weak && weak->rssi < rssi) ? weak : NULL;
}

/* Chi non e' del mio nucleo qui non lascia traccia: il suo token non mi dice niente. */
static int on_core_beacon(bn_node *n, int64_t now, int rssi, const uint8_t *d)
{
    const bn_signal_config *c = &n->cfg.sig[BN_SIGNAL_CORE];
    int i = find_peer(n, d + 1);
    bn_peer *p;
    if (i < 0) return BN_OK;
    p = &n->peers[i];
    if (rssi < (p->present ? c->stay_rssi : c->enter_rssi)) return BN_OK;
    p->rssi = (int16_t)(p->scans_heard ? (3 * p->rssi + rssi) / 4 : rssi);
    p->last_heard_ms = now;
    p->heard_now = 1;
    return BN_OK;
}

int bn_on_beacon(bn_node *n, int64_t now, int rssi, const uint8_t *d, size_t len)
{
    const bn_signal_config *c;
    bn_neighbor *b;
    int signal, rc;
    if (!n || !d || len == 0) return BN_ERR_ARG;
    if ((d[0] >> 3) != BN_PROTOCOL_VERSION) return BN_ERR_FORMAT;
    signal = (d[0] >> 2) & 1;
    if (len != (signal == BN_SIGNAL_CORE ? BN_BEACON_CORE_LEN : BN_BEACON_PLACE_LEN))
        return BN_ERR_FORMAT;
    if (!is_on(n, signal)) return BN_OK;
    rc = refresh_tokens(n, now);
    if (rc != BN_OK) return rc;
    if (memcmp(d + 1, n->ch[signal].token, BN_TOKEN_LEN) == 0) return BN_OK; /* sono io */
    if (signal == BN_SIGNAL_CORE) return on_core_beacon(n, now, rssi, d);

    c = &n->cfg.sig[BN_SIGNAL_PLACE];
    b = find_neighbor(n, d + 1);
    if (!b) {
        if (rssi < c->enter_rssi) return BN_OK;
        b = take_slot(n, rssi);
        if (!b) {
            n->dropped++;
            return BN_ERR_FULL;
        }
        memset(b, 0, sizeof(*b));
        b->used = 1;
        b->rssi = (int16_t)rssi;
        n->ch[BN_SIGNAL_PLACE].changed = 1;
    } else {
        if (rssi < c->stay_rssi) return BN_OK;
        b->rssi = (int16_t)((3 * b->rssi + rssi) / 4);
    }
    memcpy(b->token, d + 1, BN_TOKEN_LEN);
    memcpy(b->tag, d + 9, BN_TAG_LEN);
    b->state = d[0] & 3;
    b->last_heard_ms = now;
    b->heard_now = 1;
    return BN_OK;
}

/* Sceglie il prossimo T del segnale: qui vive la formula (a). */
static void schedule(bn_node *n, int signal, int64_t now)
{
    const bn_signal_config *s = &n->cfg.sig[signal];
    bn_channel *ch = &n->ch[signal];
    uint64_t t = ch->t_ms;
    uint32_t c = s->c_permille;
    switch (s->policy) {
    case BN_POLICY_DAVIDE:
        t = ch->changed ? t * 1000 / (1000 + c) : t * 1000 / (1000 - c);
        break;
    case BN_POLICY_TRICKLE:
        t = ch->changed ? s->t_min_ms : t * 2;
        break;
    default:
        t = s->t_max_ms;
        break;
    }
    if (t < s->t_min_ms) t = s->t_min_ms;
    if (t > s->t_max_ms) t = s->t_max_ms;
    ch->t_ms = (uint32_t)t;
    ch->changed = 0;
    ch->next_scan_ms = now + ch->t_ms;
}

static void core_scan_end(bn_node *n, int64_t now)
{
    const bn_signal_config *c = &n->cfg.sig[BN_SIGNAL_CORE];
    bn_channel *ch = &n->ch[BN_SIGNAL_CORE];
    uint32_t i;
    for (i = 0; i < n->n_peers; i++) {
        bn_peer *p = &n->peers[i];
        if (p->heard_now) {
            p->heard_now = 0;
            p->scans_missed = 0;
            p->scans_heard++;
            if (!p->present) {
                ch->changed = 1;
                if (p->scans_heard >= c->confirm_scans) {
                    p->present = 1;
                    push_event(n, BN_EV_PEER_MET, (int32_t)i, now);
                }
            }
        } else if (p->scans_heard) {
            /* al primo silenzio si torna ad ascoltare spesso, prima di arrendersi */
            if (++p->scans_missed == 1) ch->changed = 1;
            if (p->scans_missed >= c->exit_cycles &&
                now - p->last_heard_ms >= (int64_t)c->exit_min_ms) {
                if (p->present) push_event(n, BN_EV_PEER_LEFT, (int32_t)i, now);
                p->present = 0;
                p->scans_heard = 0;
                p->scans_missed = 0;
                ch->changed = 1;
            }
        }
    }
    schedule(n, BN_SIGNAL_CORE, now);
}

static void leave_bubble(bn_node *n, int64_t now)
{
    set_state(n, BN_SEARCH, now);
    memset(n->tag, 0, BN_TAG_LEN);
    memset(n->prev_tag, 0, BN_TAG_LEN);
    n->members = 0;
    push_event(n, BN_EV_BUBBLE_LEFT, 0, now);
}

int bn_scan_end(bn_node *n, int signal, int64_t now)
{
    const bn_signal_config *c;
    bn_channel *ch;
    uint32_t i;
    int news = 0, bubble_near = 0, mine_heard = 0, any = 0;
    if (!n || !is_signal(signal)) return BN_ERR_ARG;
    if (!is_on(n, signal)) return BN_OK;
    if (signal == BN_SIGNAL_CORE) {
        core_scan_end(n, now);
        return BN_OK;
    }
    c = &n->cfg.sig[BN_SIGNAL_PLACE];
    ch = &n->ch[BN_SIGNAL_PLACE];

    for (i = 0; i < BN_MAX_NEIGHBORS; i++) {
        bn_neighbor *b = &n->nb[i];
        if (!b->used) continue;
        if (b->heard_now) {
            b->heard_now = 0;
            b->scans_missed = 0;
            b->scans_heard++;
            if (!b->confirmed && b->scans_heard >= c->confirm_scans) {
                b->confirmed = 1;
                ch->changed = 1;
                news = 1;
                if (b->state == BN_BUBBLE) bubble_near = 1;
            }
            if (b->confirmed && b->state == BN_BUBBLE && tag_is_mine(n, b->tag))
                mine_heard = 1;
        } else {
            b->scans_missed++;
            if (b->scans_missed >= c->exit_cycles &&
                now - b->last_heard_ms >= (int64_t)c->exit_min_ms) {
                if (b->confirmed) {
                    ch->changed = 1;
                    news = 1;
                }
                b->used = 0;
                continue;
            }
        }
        if (b->confirmed) any = 1;
    }

    if (n->state == BN_BUBBLE) {
        if (mine_heard) {
            n->bubble_missed = 0;
            n->bubble_heard_ms = now;
        } else if (++n->bubble_missed >= c->exit_cycles &&
                   now - n->bubble_heard_ms >= (int64_t)c->exit_min_ms) {
            leave_bubble(n, now);
            news = 1;
        }
        if (news) n->report_due = 1;
    } else {
        if (n->state == BN_SEARCH && news) set_state(n, BN_ALIGN, now);
        if (n->state == BN_ALIGN) {
            /* vicino a una bolla gia' nata non c'e' niente da allineare */
            if (bubble_near || now - n->state_since_ms >= (int64_t)n->cfg.align_ms)
                n->report_due = 1;
        } else if (n->state == BN_CONFIRM) {
            if (news) {
                set_state(n, BN_ALIGN, now);
            } else if (now - n->state_since_ms >= (int64_t)n->cfg.verdict_timeout_ms) {
                set_state(n, BN_SEARCH, now);
            }
        }
    }
    if ((any || n->state == BN_BUBBLE) &&
        now - n->last_report_ms >= (int64_t)n->cfg.keepalive_ms)
        n->report_due = 1;

    schedule(n, BN_SIGNAL_PLACE, now);
    /* in allineamento non si aspetta il prossimo T lungo */
    if (n->state == BN_ALIGN && !n->report_due &&
        ch->next_scan_ms > n->state_since_ms + (int64_t)n->cfg.align_ms)
        ch->next_scan_ms = n->state_since_ms + (int64_t)n->cfg.align_ms;
    if (ch->next_scan_ms <= now) ch->next_scan_ms = now + 1;
    return BN_OK;
}

int64_t bn_next_scan_ms(const bn_node *n, int signal)
{
    return n && is_signal(signal) && is_on(n, signal) ? n->ch[signal].next_scan_ms : -1;
}

/* ---- rapporti e verdetti ----------------------------------------------- */

int bn_report_build(bn_node *n, int64_t now, uint8_t *out, size_t cap)
{
    uint32_t i, count = 0;
    uint8_t *p;
    size_t len;
    int rc;
    if (!n || !out) return BN_ERR_ARG;
    if (!n->report_due) return 0;
    rc = refresh_tokens(n, now);
    if (rc != BN_OK) return rc;
    for (i = 0; i < BN_MAX_NEIGHBORS; i++)
        if (n->nb[i].used && n->nb[i].confirmed) count++;
    len = BN_REPORT_HEAD_LEN + count * BN_REPORT_ENTRY_LEN;
    if (cap < len + BN_SIG_LEN) return BN_ERR_FULL;

    out[0] = (uint8_t)((BN_PROTOCOL_VERSION << 3) | (n->state & 3));
    memcpy(out + 1, n->ch[BN_SIGNAL_PLACE].token, BN_TOKEN_LEN);
    put_u32(out + 9, (uint32_t)((now + n->unix_offset_ms) / 1000));
    put_u32(out + 13, n->seq);
    out[17] = (uint8_t)count;
    out[18] = 0; /* riservato */
    p = out + BN_REPORT_HEAD_LEN;
    for (i = 0; i < BN_MAX_NEIGHBORS; i++) {
        const bn_neighbor *b = &n->nb[i];
        int64_t age = (now - b->last_heard_ms) / 1000;
        int rssi = b->rssi;
        if (!b->used || !b->confirmed) continue;
        if (rssi < -127) rssi = -127;
        if (rssi > 0) rssi = 0;
        memcpy(p, b->token, BN_TOKEN_LEN);
        p[8] = (uint8_t)(-rssi);
        p[9] = (uint8_t)(age > 255 ? 255 : age);
        p += BN_REPORT_ENTRY_LEN;
    }
    if (n->plat.sign(n->plat.user, out, len, out + len) != 0) return BN_ERR_CRYPTO;

    n->seq++;
    n->report_due = 0;
    n->last_report_ms = now;
    if (n->state == BN_ALIGN) set_state(n, BN_CONFIRM, now);
    return (int)(len + BN_SIG_LEN);
}

/* Verdetto: versione 1, dentro 1, etichetta 4, presenti 1. */
int bn_on_verdict(bn_node *n, int64_t now, const uint8_t *d, size_t len)
{
    if (!n || !d) return BN_ERR_ARG;
    if (len != BN_VERDICT_LEN || d[0] != BN_PROTOCOL_VERSION || d[1] > 1)
        return BN_ERR_FORMAT;
    if (d[1]) {
        if (n->state != BN_BUBBLE) {
            set_state(n, BN_BUBBLE, now);
            memcpy(n->prev_tag, d + 2, BN_TAG_LEN);
            n->bubble_missed = 0;
            n->bubble_heard_ms = now;
            push_event(n, BN_EV_BUBBLE_JOINED, d[6], now);
        } else if (memcmp(n->tag, d + 2, BN_TAG_LEN) != 0) {
            memcpy(n->prev_tag, n->tag, BN_TAG_LEN);
        }
        memcpy(n->tag, d + 2, BN_TAG_LEN);
        n->members = d[6];
    } else if (n->state == BN_BUBBLE) {
        leave_bubble(n, now);
    } else if (n->state == BN_CONFIRM) {
        set_state(n, BN_SEARCH, now);
    }
    return BN_OK;
}

/* ---- lettura ----------------------------------------------------------- */

int bn_event_pop(bn_node *n, bn_event *out)
{
    if (!n || !out || n->ev_count == 0) return 0;
    *out = n->events[n->ev_head];
    n->ev_head = (n->ev_head + 1) % BN_MAX_EVENTS;
    n->ev_count--;
    return 1;
}

int bn_get_state(const bn_node *n) { return n->state; }
int bn_get_members(const bn_node *n) { return n->members; }
uint32_t bn_get_interval_ms(const bn_node *n, int signal)
{
    return is_signal(signal) ? n->ch[signal].t_ms : 0;
}
uint32_t bn_get_dropped(const bn_node *n) { return n->dropped; }

int bn_neighbor_count(const bn_node *n)
{
    uint32_t i;
    int c = 0;
    for (i = 0; i < BN_MAX_NEIGHBORS; i++)
        if (n->nb[i].used && n->nb[i].confirmed) c++;
    return c;
}
