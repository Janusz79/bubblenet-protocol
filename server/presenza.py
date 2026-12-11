"""Logica di presenza del server: verifica i rapporti, conta, fa nascere e morire le bolle.

Solo libreria standard, nessuna rete e nessun database: e' la logica di riferimento
che il simulatore esercita oggi e che un servizio vero potra' avvolgere domani.

I parametri (soglia, tolleranza, conferma, fusione) sono proposte da tarare.
"""
import hashlib
import hmac
import secrets
import struct
from collections import Counter
from dataclasses import dataclass, field

VERSIONE = 1
TESTA, VOCE, FIRMA = 19, 10, 64
ETICHETTA_TOKEN = b"bubblenet-luogo1"


def deriva_token(chiave, periodo):
    """Token del segnale dei luoghi, come bn_token_derive in C (i test li confrontano).

    Il server conosce solo queste chiavi: il segnale del nucleo per lui e' rumore.
    """
    return hmac.new(chiave, ETICHETTA_TOKEN + struct.pack("<I", periodo), hashlib.sha256).digest()[:8]


@dataclass
class Parametri:
    soglia: int = 10
    tolleranza_s: float = 600      # la bolla sotto soglia muore dopo questo tempo
    conferma_s: float = 60         # il gruppo deve reggere cosi' a lungo prima che nasca
    fusione_s: float = 60          # contatto continuo prima che due bolle diventino genitore e figlia
    fusione_contatti: int = 3      # quante coppie a cavallo servono: una sola puo' essere un caso
    validita_rapporto_s: float = 150
    scarto_orologio_s: float = 120
    periodo_token_s: int = 900


@dataclass
class Device:
    id: int
    chiave: bytes
    verifica: object               # funzione (messaggio, firma) -> bool
    seq: int = -1
    visto_a: float = float("-inf")
    vicini: frozenset = frozenset()
    in_gruppo_da: float = None
    bolla: int = None


@dataclass
class Bolla:
    id: int
    chiave: bytes                  # distrutta alla morte
    nata_a: float
    membri: set = field(default_factory=set)
    usciti: dict = field(default_factory=dict)  # device -> quando, per chi torna entro la tolleranza
    sotto_soglia_da: float = None
    genitore: int = None
    morta_a: float = None


class Presenza:
    def __init__(self, parametri=None):
        self.p = parametri or Parametri()
        self.device = {}
        self.bolle = {}
        self.eventi = []           # (quando, tipo, bolla, device o None)
        self.scartati = Counter()
        self._token = {}           # periodo -> {token: id}
        self._prossima = 1
        self._contatti = {}        # (bolla, bolla) -> da quando si toccano in abbastanza punti
        self._dette = {}           # device -> ultima (bolla, etichetta) comunicata

    def registra(self, id, chiave, verifica):
        self.device[id] = Device(id, chiave, verifica)
        self._token.clear()

    # -- rapporti in arrivo --

    def _chi(self, token, ora):
        base = int(ora) // self.p.periodo_token_s
        for k in [k for k in self._token if abs(k - base) > 2]:
            del self._token[k]
        for periodo in (base, base - 1, base + 1):
            if periodo not in self._token:
                self._token[periodo] = {deriva_token(d.chiave, periodo): d.id for d in self.device.values()}
            if token in self._token[periodo]:
                return self._token[periodo][token]
        return None

    def rapporto(self, dati, ora):
        """Accetta un rapporto firmato. Ritorna l'id del device, o None se scartato."""
        def scarta(motivo):
            self.scartati[motivo] += 1

        if len(dati) < TESTA + FIRMA or dati[0] >> 3 != VERSIONE:
            return scarta("formato")
        quando, seq, n = struct.unpack_from("<IIB", dati, 9)
        corpo = TESTA + n * VOCE
        if len(dati) != corpo + FIRMA:
            return scarta("formato")
        id = self._chi(dati[1:9], ora)
        if id is None:
            return scarta("sconosciuto")
        d = self.device[id]
        if not d.verifica(dati[:corpo], dati[corpo:]):
            return scarta("firma")
        if abs(quando - ora) > self.p.scarto_orologio_s:
            return scarta("orario")
        if seq <= d.seq:
            return scarta("ripetuto")
        d.seq, d.visto_a = seq, ora
        visti = (self._chi(dati[o:o + 8], ora) for o in range(TESTA, corpo, VOCE))
        d.vicini = frozenset(v for v in visti if v is not None and v != id)
        return id

    # -- grafo --

    def archi(self, ora):
        """Coppie che si vedono a vicenda: una sola voce non basta."""
        vivi = {i: d for i, d in self.device.items() if ora - d.visto_a <= self.p.validita_rapporto_s}
        return {(a, b) for a, d in vivi.items() for b in d.vicini if a < b and b in vivi and a in vivi[b].vicini}

    @staticmethod
    def gruppi(archi):
        adiacenti = {}
        for a, b in archi:
            adiacenti.setdefault(a, []).append(b)
            adiacenti.setdefault(b, []).append(a)
        fatti, gruppi = set(), []
        for radice in sorted(adiacenti):
            if radice in fatti:
                continue
            gruppo, pila = set(), [radice]
            while pila:
                x = pila.pop()
                if x not in gruppo:
                    gruppo.add(x)
                    pila.extend(adiacenti[x])
            fatti |= gruppo
            gruppi.append(gruppo)
        return gruppi

    # -- bolle --

    def vive(self):
        return [b for b in self.bolle.values() if b.morta_a is None]

    def _entra(self, id, b, ora):
        self.device[id].bolla = b.id
        b.membri.add(id)
        b.usciti.pop(id, None)
        self.eventi.append((ora, "entra", b.id, id))

    def _esce(self, id, b, ora):
        self.device[id].bolla = None
        b.membri.discard(id)
        b.usciti[id] = ora
        self.eventi.append((ora, "esce", b.id, id))

    def aggiorna(self, ora):
        """Da chiamare circa ogni secondo. Ritorna {device: verdetto} per chi ha una novita'."""
        archi = self.archi(ora)
        gruppi = self.gruppi(archi)
        dove = {i: g for g, gruppo in enumerate(gruppi) for i in gruppo}

        for b in self.vive():
            b.usciti = {i: t for i, t in b.usciti.items() if ora - t <= self.p.tolleranza_s}
            # la bolla segue il pezzo di gruppo dove e' rimasta piu' gente
            conta = Counter(dove[i] for i in b.membri if i in dove)
            if not conta:  # se sono usciti tutti, puo' riprendersi se almeno due tornano insieme
                conta = Counter(dove[i] for i in b.usciti if i in dove and self.device[i].bolla is None)
                conta = Counter({g: n for g, n in conta.items() if n >= 2})
            casa = min(conta, key=lambda g: (-conta[g], g)) if conta else None
            for i in [i for i in b.membri if dove.get(i) != casa or casa is None]:
                self._esce(i, b, ora)
            if casa is not None and not b.membri:
                for i in [i for i in b.usciti if dove.get(i) == casa and self.device[i].bolla is None]:
                    self._entra(i, b, ora)

        for gruppo in gruppi:
            grande = len(gruppo) >= self.p.soglia
            for i in gruppo:
                d = self.device[i]
                d.in_gruppo_da = (ora if d.in_gruppo_da is None else d.in_gruppo_da) if grande else None
            presenti = Counter(self.device[i].bolla for i in gruppo if self.device[i].bolla is not None)
            if presenti:
                b = self.bolle[min(presenti, key=lambda k: (-presenti[k], k))]
            elif grande and sum(ora - self.device[i].in_gruppo_da >= self.p.conferma_s
                                for i in gruppo) >= self.p.soglia:
                b = Bolla(self._prossima, secrets.token_bytes(32), ora)
                self._prossima += 1
                self.bolle[b.id] = b
                self.eventi.append((ora, "nasce", b.id, None))
            else:
                continue
            for i in sorted(gruppo):
                if self.device[i].bolla is None:
                    self._entra(i, b, ora)
        for i, d in self.device.items():
            if i not in dove:
                d.in_gruppo_da = None

        self._fusioni(archi, ora)
        for b in self.vive():
            if b.genitore is not None and self.bolle[b.genitore].morta_a is not None:
                b.genitore = None
            if len(b.membri) >= self.p.soglia:
                b.sotto_soglia_da = None
            elif b.sotto_soglia_da is None:
                b.sotto_soglia_da = ora
            elif ora - b.sotto_soglia_da >= self.p.tolleranza_s:
                self._muore(b, ora)
        return self._novita(ora)

    def _fusioni(self, archi, ora):
        """Due bolle che si toccano a lungo e in piu' punti: la piu' grande diventa genitore (appunti 2012)."""
        a_cavallo = Counter()
        for i, j in archi:
            x, y = self.device[i].bolla, self.device[j].bolla
            if x is not None and y is not None and x != y:
                a_cavallo[min(x, y), max(x, y)] += 1
        adesso = {k for k, n in a_cavallo.items() if n >= self.p.fusione_contatti}
        self._contatti = {k: self._contatti.get(k, ora) for k in adesso}
        for (x, y), da in sorted(self._contatti.items()):
            if ora - da < self.p.fusione_s:
                continue
            a, b = self.bolle[x], self.bolle[y]
            grande, piccola = (a, b) if len(a.membri) >= len(b.membri) else (b, a)
            if piccola.genitore is None and grande.genitore is None:
                piccola.genitore = grande.id
                self.eventi.append((ora, "figlia", piccola.id, grande.id))

    def _muore(self, b, ora):
        for i in list(b.membri):
            self._esce(i, b, ora)
        b.chiave = None
        b.usciti.clear()
        b.morta_a = ora
        self.eventi.append((ora, "muore", b.id, None))

    # -- verdetti --

    def _stato(self, id, ora):
        b = self.device[id].bolla
        if b is None:
            return None, bytes(4)
        chiave = self.bolle[b].chiave
        periodo = struct.pack("<I", int(ora) // self.p.periodo_token_s)
        return b, hmac.new(chiave, b"bubblenet-tag-v0" + periodo, hashlib.sha256).digest()[:4]

    def verdetto(self, id, ora):
        b, etichetta = self._stato(id, ora)
        self._dette[id] = (b, etichetta)
        quanti = 0 if b is None else min(255, len(self.bolle[b].membri))
        return struct.pack("<BB4sB", VERSIONE, b is not None, etichetta, quanti)

    def _novita(self, ora):
        return {i: self.verdetto(i, ora) for i in self.device
                if self._stato(i, ora) != self._dette.get(i, (None, bytes(4)))}
