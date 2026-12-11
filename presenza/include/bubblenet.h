/*
 * BubbleNet - libreria di presenza (protocollo v1, sperimentale)
 *
 * C99 puro: niente malloc, niente variabili globali, niente virgola mobile,
 * nessuna dipendenza da sistema operativo o radio. Lo stesso file gira nel
 * simulatore sul PC e, piu' avanti, nel firmware Zephyr del dispositivo.
 *
 * Chi ospita la libreria (simulatore o firmware) fa quattro cose:
 *   1. trasmette di continuo gli annunci prodotti da bn_beacon_build(), uno per
 *      ogni segnale attivo;
 *   2. per ogni segnale apre una finestra di ascolto quando lo dice
 *      bn_next_scan_ms(), passa ogni annuncio a bn_on_beacon() e chiude con
 *      bn_scan_end();
 *   3. consegna al telefono i rapporti di bn_report_build() e riporta indietro
 *      i verdetti del server con bn_on_verdict();
 *   4. legge gli eventi con bn_event_pop().
 *
 * I segnali sono due: uno per i luoghi, con il
 * server e la soglia, e uno per il nucleo, molto piu' tollerante e riconosciuto
 * dai dispositivi da soli. Hanno chiavi, tempi e soglie separati; la potenza e la
 * modulazione radio di ciascuno le sceglie chi ospita la libreria.
 *
 * L'idea dei quattro stati, dell'uscita dopo N cicli e della formula (a) viene
 * dagli appunti di Davide del 2012. Vedi docs/protocollo.md.
 */
#ifndef BUBBLENET_H
#define BUBBLENET_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32) && defined(BN_SHARED)
#define BN_API __declspec(dllexport)
#else
#define BN_API
#endif

#define BN_PROTOCOL_VERSION 1
#define BN_KEY_LEN 32
#define BN_TOKEN_LEN 8
#define BN_TAG_LEN 4
#define BN_SIG_LEN 64
/* Luogo: versione+segnale+stato 1, token 8, etichetta bolla 4, presenti 1.
 * Nucleo: versione+segnale 1, token 8. */
#define BN_BEACON_PLACE_LEN 14
#define BN_BEACON_CORE_LEN 9
#define BN_BEACON_MAX_LEN 14
#define BN_REPORT_HEAD_LEN 19
#define BN_REPORT_ENTRY_LEN 10
#define BN_VERDICT_LEN 7

#ifndef BN_MAX_NEIGHBORS
#define BN_MAX_NEIGHBORS 48
#endif
#ifndef BN_MAX_PEERS
#define BN_MAX_PEERS 16
#endif
#ifndef BN_MAX_EVENTS
#define BN_MAX_EVENTS 16
#endif

#define BN_REPORT_MAX_LEN \
    (BN_REPORT_HEAD_LEN + BN_MAX_NEIGHBORS * BN_REPORT_ENTRY_LEN + BN_SIG_LEN)

typedef enum {
    BN_OK = 0,
    BN_ERR_ARG = -1,
    BN_ERR_FULL = -2,
    BN_ERR_FORMAT = -3,
    BN_ERR_CRYPTO = -4,
    BN_ERR_NO_TIME = -5
} bn_status;

typedef enum {
    BN_SIGNAL_PLACE = 0, /* luoghi affollati */
    BN_SIGNAL_CORE = 1,  /* coppia e nucleo */
    BN_SIGNALS = 2
} bn_signal;

/* I quattro stati degli appunti del 2012 (00, 01, 10, 11). */
typedef enum {
    BN_SEARCH = 0,  /* A: in ricerca */
    BN_ALIGN = 1,   /* B: c'e' una novita', raccolgo osservazioni fresche */
    BN_CONFIRM = 2, /* C: rapporto inviato, aspetto il server */
    BN_BUBBLE = 3   /* D: dentro una bolla */
} bn_state;

/* Come cambia il tempo T tra una finestra di ascolto e la successiva. */
typedef enum {
    BN_POLICY_FIXED = 0,   /* T costante = t_max_ms */
    BN_POLICY_DAVIDE = 1,  /* formula (a): T/(1-c) se stabile, T/(1+c) se cambia */
    BN_POLICY_TRICKLE = 2  /* come RFC 6206: raddoppia se stabile, riparte dal minimo */
} bn_policy;

typedef struct {
    /* Crittografia fornita da chi ospita: hashlib nel simulatore, PSA su Zephyr.
     * Ritornano 0 se va tutto bene. */
    void *user;
    int (*hmac_sha256)(void *user, const uint8_t *key, size_t key_len,
                       const uint8_t *msg, size_t msg_len, uint8_t out[32]);
    int (*sign)(void *user, const uint8_t *msg, size_t msg_len,
                uint8_t out[BN_SIG_LEN]);
} bn_platform;

/* Le regole di un segnale: ogni quanto si ascolta, quando si crede a un vicino. */
typedef struct {
    int32_t enabled;         /* 0 = spento. Il nucleo resta muto finche' non ha persone */
    int32_t policy;          /* bn_policy */
    uint32_t c_permille;     /* la costante c della formula (a), in millesimi (1..900) */
    uint32_t t_min_ms;       /* T minimo */
    uint32_t t_max_ms;       /* T massimo */
    int32_t enter_rssi;      /* dBm: sopra questa soglia un nuovo vicino conta */
    int32_t stay_rssi;       /* dBm: un vicino gia' noto resta tale fin qui */
    uint32_t confirm_scans;  /* finestre in cui va sentito prima di crederci */
    uint32_t exit_cycles;    /* N: cicli senza segnale prima di uscire */
    uint32_t exit_min_ms;    /* ... ma mai prima di questo tempo */
} bn_signal_config;

typedef struct {
    bn_signal_config sig[BN_SIGNALS];
    uint32_t token_period_s; /* ogni quanto cambiano i token */
    uint32_t align_ms;       /* durata dello stato B */
    uint32_t verdict_timeout_ms;
    uint32_t keepalive_ms;   /* rapporto periodico anche se non cambia niente */
} bn_config;

typedef struct {
    uint8_t token[BN_TOKEN_LEN];
    uint8_t tag[BN_TAG_LEN];
    int64_t last_heard_ms;
    uint32_t scans_heard;    /* finestre in cui e' stato sentito */
    uint32_t scans_missed;   /* finestre perse di fila */
    int16_t rssi;            /* media mobile, dBm */
    uint8_t state;
    uint8_t used;
    uint8_t confirmed;
    uint8_t heard_now;       /* sentito nella finestra in corso */
} bn_neighbor;

typedef struct {
    uint8_t key[BN_KEY_LEN];              /* chiave di nucleo dell'altro */
    uint8_t token[3][BN_TOKEN_LEN];       /* periodo precedente, attuale, successivo */
    uint32_t period;                      /* periodo a cui si riferisce token[1] */
    int64_t last_heard_ms;
    uint32_t scans_heard;
    uint32_t scans_missed;
    int16_t rssi;                         /* media mobile, dBm */
    uint8_t valid;
    uint8_t present;
    uint8_t heard_now;
} bn_peer;

typedef enum {
    BN_EV_NONE = 0,
    BN_EV_PEER_MET = 1,      /* arg = indice della persona */
    BN_EV_PEER_LEFT = 2,     /* arg = indice della persona */
    BN_EV_BUBBLE_JOINED = 3, /* arg = presenti secondo il server */
    BN_EV_BUBBLE_LEFT = 4
} bn_event_type;

typedef struct {
    int32_t type;
    int32_t arg;
    int64_t at_ms;
} bn_event;

typedef struct {
    uint8_t key[BN_KEY_LEN];
    uint8_t token[BN_TOKEN_LEN];
    uint32_t period;
    uint8_t valid;
    uint8_t changed;     /* novita' nella finestra in corso */
    uint32_t t_ms;       /* il T corrente */
    int64_t next_scan_ms;
} bn_channel;

typedef struct {
    bn_config cfg;
    bn_platform plat;
    bn_channel ch[BN_SIGNALS];
    bn_peer peers[BN_MAX_PEERS];
    uint32_t n_peers;
    bn_neighbor nb[BN_MAX_NEIGHBORS];
    bn_event events[BN_MAX_EVENTS];
    uint32_t ev_head, ev_count;

    int64_t unix_offset_ms; /* ora reale - tempo di accensione */
    uint8_t time_set;

    int32_t state; /* bn_state */
    int64_t state_since_ms;
    uint8_t tag[BN_TAG_LEN], prev_tag[BN_TAG_LEN];
    uint8_t members;
    uint32_t bubble_missed;
    int64_t bubble_heard_ms;

    uint8_t report_due;
    uint32_t seq;
    int64_t last_report_ms;
    uint32_t dropped;    /* annunci ignorati perche' la tabella era piena */
} bn_node;

BN_API void bn_config_default(bn_config *cfg);
BN_API size_t bn_node_size(void);

BN_API int bn_init(bn_node *n, const bn_config *cfg, const bn_platform *plat,
                   const uint8_t place_key[BN_KEY_LEN],
                   const uint8_t core_key[BN_KEY_LEN], int64_t now_ms);
/* L'ora la da' il telefono. Serve a far girare i token. */
BN_API int bn_set_time(bn_node *n, int64_t now_ms, int64_t unix_ms);
/* Aggiunge una persona del nucleo, data la sua chiave di nucleo: il server non la
 * conosce, quindi non puo' riconoscere questo segnale. Ritorna il suo indice. */
BN_API int bn_peer_add(bn_node *n, const uint8_t key[BN_KEY_LEN]);

/* Token di una chiave in un periodo: lo usa anche il server. */
BN_API int bn_token_derive(const bn_platform *plat, const uint8_t key[BN_KEY_LEN],
                           int signal, uint32_t period, uint8_t out[BN_TOKEN_LEN]);

/* Lunghezza dell'annuncio, 0 se quel segnale e' spento. */
BN_API int bn_beacon_build(bn_node *n, int signal, int64_t now_ms,
                           uint8_t out[BN_BEACON_MAX_LEN]);

/* Prossima finestra di ascolto del segnale, -1 se e' spento. */
BN_API int64_t bn_next_scan_ms(const bn_node *n, int signal);
BN_API int bn_on_beacon(bn_node *n, int64_t now_ms, int rssi,
                        const uint8_t *data, size_t len);
BN_API int bn_scan_end(bn_node *n, int signal, int64_t now_ms);

/* Lunghezza del rapporto scritto in out, 0 se non c'e' niente da mandare. */
BN_API int bn_report_build(bn_node *n, int64_t now_ms, uint8_t *out, size_t cap);
BN_API int bn_on_verdict(bn_node *n, int64_t now_ms, const uint8_t *data, size_t len);

BN_API int bn_event_pop(bn_node *n, bn_event *out); /* 1 se c'era un evento */
BN_API int bn_get_state(const bn_node *n);
BN_API int bn_get_members(const bn_node *n);
BN_API uint32_t bn_get_interval_ms(const bn_node *n, int signal);
BN_API int bn_neighbor_count(const bn_node *n); /* solo confermati */
BN_API uint32_t bn_get_dropped(const bn_node *n);

#ifdef __cplusplus
}
#endif
#endif
