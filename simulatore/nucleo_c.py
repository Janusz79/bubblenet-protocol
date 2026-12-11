"""Collega a Python la libreria C di presenza: nel simulatore gira il codice vero."""
import ctypes as C
import hashlib
import hmac
import sys
from pathlib import Path

PROTOTIPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(PROTOTIPO / "presenza"), str(PROTOTIPO / "server")]
from compila import compila  # noqa: E402

HMAC_FN = C.CFUNCTYPE(C.c_int, C.c_void_p, C.POINTER(C.c_uint8), C.c_size_t,
                      C.POINTER(C.c_uint8), C.c_size_t, C.POINTER(C.c_uint8))
SIGN_FN = C.CFUNCTYPE(C.c_int, C.c_void_p, C.POINTER(C.c_uint8), C.c_size_t, C.POINTER(C.c_uint8))


class Piattaforma(C.Structure):
    _fields_ = [("user", C.c_void_p), ("hmac_sha256", HMAC_FN), ("sign", SIGN_FN)]


class ConfigSegnale(C.Structure):
    _fields_ = [("enabled", C.c_int32), ("policy", C.c_int32), ("c_permille", C.c_uint32),
                ("t_min_ms", C.c_uint32), ("t_max_ms", C.c_uint32), ("enter_rssi", C.c_int32),
                ("stay_rssi", C.c_int32), ("confirm_scans", C.c_uint32), ("exit_cycles", C.c_uint32),
                ("exit_min_ms", C.c_uint32)]


class Config(C.Structure):
    _fields_ = [("sig", ConfigSegnale * 2), ("token_period_s", C.c_uint32), ("align_ms", C.c_uint32),
                ("verdict_timeout_ms", C.c_uint32), ("keepalive_ms", C.c_uint32)]


class Evento(C.Structure):
    _fields_ = [("type", C.c_int32), ("arg", C.c_int32), ("at_ms", C.c_int64)]


lib = C.CDLL(str(compila()))
lib.bn_node_size.restype = C.c_size_t
lib.bn_next_scan_ms.restype = C.c_int64
lib.bn_get_interval_ms.restype = C.c_uint32
lib.bn_get_dropped.restype = C.c_uint32
_P = C.c_void_p
for nome, arg in {
    "bn_init": [_P, C.POINTER(Config), C.POINTER(Piattaforma), C.c_char_p, C.c_char_p, C.c_int64],
    "bn_set_time": [_P, C.c_int64, C.c_int64], "bn_peer_add": [_P, C.c_char_p],
    "bn_token_derive": [C.POINTER(Piattaforma), C.c_char_p, C.c_int, C.c_uint32, C.c_char_p],
    "bn_beacon_build": [_P, C.c_int, C.c_int64, C.c_char_p], "bn_next_scan_ms": [_P, C.c_int],
    "bn_on_beacon": [_P, C.c_int64, C.c_int, C.c_char_p, C.c_size_t], "bn_scan_end": [_P, C.c_int, C.c_int64],
    "bn_report_build": [_P, C.c_int64, C.c_char_p, C.c_size_t],
    "bn_on_verdict": [_P, C.c_int64, C.c_char_p, C.c_size_t], "bn_event_pop": [_P, C.POINTER(Evento)],
    "bn_get_state": [_P], "bn_get_members": [_P], "bn_get_interval_ms": [_P, C.c_int],
    "bn_neighbor_count": [_P], "bn_get_dropped": [_P], "bn_config_default": [C.POINTER(Config)],
}.items():
    getattr(lib, nome).argtypes = arg

INCONTRATO, SALUTATO, ENTRATO, USCITO = 1, 2, 3, 4
CERCA, ALLINEA, CONFERMA, BOLLA = 0, 1, 2, 3
FISSO, DAVIDE, TRICKLE = 0, 1, 2
LUOGO, NUCLEO = 0, 1


def config(luogo=None, nucleo=None, **generali):
    """La configurazione predefinita della libreria, con le modifiche date per segnale."""
    c = Config()
    lib.bn_config_default(C.byref(c))
    for dove, modifiche in ((c.sig[LUOGO], luogo), (c.sig[NUCLEO], nucleo), (c, generali)):
        for k, v in (modifiche or {}).items():
            if k not in dict(dove._fields_):
                raise KeyError(k)
            setattr(dove, k, v)
    return c


def _hmac(_, chiave, nk, msg, nm, uscita):
    C.memmove(uscita, hmac.new(C.string_at(chiave, nk), C.string_at(msg, nm), hashlib.sha256).digest(), 32)
    return 0


_HMAC = HMAC_FN(_hmac)


class Nodo:
    """Un dispositivo: la struct bn_node in C piu' le due funzioni crittografiche.

    La firma qui e' HMAC-SHA512 con una chiave nota anche al server: fa da controfigura
    (stessa lunghezza, 64 byte) alla firma Ed25519 che fara' il firmware.
    """

    def __init__(self, chiave, chiave_nucleo, chiave_firma, cfg, ora_ms, unix_ms):
        self._buf = C.create_string_buffer(lib.bn_node_size())
        self.p = C.cast(self._buf, C.c_void_p)

        def firma(_, msg, n, uscita):
            C.memmove(uscita, hmac.new(chiave_firma, C.string_at(msg, n), hashlib.sha512).digest(), 64)
            return 0

        self._firma = SIGN_FN(firma)  # tenuta viva finche' vive il nodo
        self.piattaforma = Piattaforma(None, _HMAC, self._firma)
        self._ann = C.create_string_buffer(14)
        self._rap = C.create_string_buffer(19 + 48 * 10 + 64)
        self._ok(lib.bn_init(self.p, C.byref(cfg), C.byref(self.piattaforma), chiave, chiave_nucleo, ora_ms))
        self._ok(lib.bn_set_time(self.p, ora_ms, unix_ms))

    @staticmethod
    def _ok(rc):
        if rc < 0:
            raise RuntimeError(f"errore della libreria: {rc}")
        return rc

    def aggiungi_persona(self, chiave):
        return self._ok(lib.bn_peer_add(self.p, chiave))

    def token(self, chiave, periodo, segnale=LUOGO):
        b = C.create_string_buffer(8)
        self._ok(lib.bn_token_derive(C.byref(self.piattaforma), chiave, segnale, periodo, b))
        return b.raw

    def annuncio(self, ora, segnale=LUOGO):
        n = self._ok(lib.bn_beacon_build(self.p, segnale, ora, self._ann))
        return self._ann.raw[:n]

    def ascolta(self, ora, rssi, dati):
        return lib.bn_on_beacon(self.p, ora, rssi, dati, len(dati))

    def fine_ascolto(self, ora, segnale=LUOGO):
        self._ok(lib.bn_scan_end(self.p, segnale, ora))

    def rapporto(self, ora):
        n = self._ok(lib.bn_report_build(self.p, ora, self._rap, len(self._rap)))
        return self._rap.raw[:n]

    def verdetto(self, ora, dati):
        return lib.bn_on_verdict(self.p, ora, dati, len(dati))

    def eventi(self):
        e = Evento()
        while lib.bn_event_pop(self.p, C.byref(e)):
            yield e.type, e.arg, e.at_ms

    def prossimo_ascolto(self, segnale=LUOGO):
        return lib.bn_next_scan_ms(self.p, segnale)  # -1 = segnale spento

    def intervallo(self, segnale=LUOGO):
        return lib.bn_get_interval_ms(self.p, segnale)

    stato = property(lambda s: lib.bn_get_state(s.p))
    presenti = property(lambda s: lib.bn_get_members(s.p))
    vicini = property(lambda s: lib.bn_neighbor_count(s.p))
    ignorati = property(lambda s: lib.bn_get_dropped(s.p))
