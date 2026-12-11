"""Il mondo simulato: persone che si muovono, radio con disturbi, telefoni e server.

Tutte le costanti radio ed energetiche sono IPOTESI da sostituire con le misure
fatte sulle schede vere. Servono a confrontare scelte tra loro, non a promettere
portate o autonomie.
"""
import hashlib
import heapq
import hmac
import math
import random
from dataclasses import dataclass, replace

from conteggio import Parametri, Presenza
from nucleo_c import LUOGO, NUCLEO, Nodo, config

INIZIO_UNIX = 1_800_000_000


@dataclass(frozen=True)
class Segnale:
    """Come un segnale viaggia nell'aria. Il consumo per annuncio e' una stima."""
    potenza_db: float = 0         # rispetto a 0 dBm
    sensibilita: float = -95      # dBm: 1 Mbps
    annuncio_ms: float = 250
    finestra_ms: int = 300        # piu' lunga di un periodo d'annuncio: se c'e', lo sento
    durata_pacchetto_ms: float = 0.4
    annuncio_uc: float = 12       # microcoulomb per annuncio su tre canali


# nRF52840: -95 dBm a 1 Mbps, -103 dBm in modalita' a lunga portata (125 kbps), fino a +8 dBm.
NORMALE = Segnale()
PIU_FORTE = Segnale(potenza_db=8, annuncio_uc=21)
LUNGA_PORTATA = Segnale(sensibilita=-103, durata_pacchetto_ms=2, annuncio_uc=37)
LUNGA_E_FORTE = replace(LUNGA_PORTATA, potenza_db=8, annuncio_uc=87)


@dataclass
class Radio:
    rssi_1m: float = -55          # dBm a un metro, all'aperto, trasmettendo a 0 dBm
    esponente: float = 2.2        # quanto in fretta cala con la distanza
    corpo_db: float = 12          # perdita media per tasche e corpi
    ombra_db: float = 6           # variazione lenta (ci si gira, qualcuno passa in mezzo)
    ombra_tau_s: float = 20
    guizzo_db: float = 4          # variazione veloce, da un annuncio all'altro
    scarto_device_db: float = 2   # differenze tra un esemplare e l'altro
    segnali: tuple = (NORMALE, PIU_FORTE)  # luogo, nucleo


@dataclass
class Energia:
    """Correnti a 3 V. Ascolto dal product brief Nordic v3.0; il resto e' stima."""
    ascolto_ma: float = 6.3
    riposo_ma: float = 0.005
    telefono_ma: float = 0.02     # collegamento tenuto aperto con il telefono
    rapporto_uc: float = 100


@dataclass
class Telefono:
    ritardo_s: tuple = (0.3, 2.0)
    consegna: float = 0.97        # quota di messaggi che arriva


class Persona:
    """Percorso fatto di tappe (secondi, x, y); fuori dalle tappe la persona non c'e'."""

    def __init__(self, tappe):
        self.tappe = tappe
        self._i = 0

    def dove(self, t):
        tp = self.tappe
        if t < tp[0][0] or t > tp[-1][0]:
            return None
        i = self._i
        if tp[i][0] > t:
            i = 0
        while i + 1 < len(tp) - 1 and tp[i + 1][0] <= t:
            i += 1
        self._i = i
        (t0, x0, y0), (t1, x1, y1) = tp[i], tp[i + 1]
        f = 0 if t1 == t0 else (t - t0) / (t1 - t0)
        return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f


class Mondo:
    def __init__(self, persone, seme=1, cfg=None, nucleo=(), parametri=None, radio=None,
                 telefono=None, energia=None, traccia_s=None):
        self.rng = random.Random(seme)
        self.persone = persone
        self.radio = radio or Radio()
        self.telefono = telefono or Telefono()
        self.energia = energia or Energia()
        self.server = Presenza(parametri or Parametri())
        self.cfg = cfg or config()
        self.t = 0.0
        self.eventi = []          # (secondi, persona, tipo, argomento)
        self.traccia_s = traccia_s
        self.traccia = []
        n = len(persone)
        self.ascolti, self.rapporti = [[0, 0] for _ in range(n)], [0] * n
        self.occupata = [0.0] * n  # la radio fa un ascolto alla volta
        self.acceso_s = [0.0] * n
        self.ombre = {}
        self.scarto = [self.rng.gauss(0, self.radio.scarto_device_db) for _ in range(n)]
        self.fase = [[self.rng.uniform(0, g.annuncio_ms) for g in self.radio.segnali] for _ in range(n)]
        self.nodi = []
        chiavi = [self.rng.randbytes(32) for _ in range(n)]
        intime = [self.rng.randbytes(32) for _ in range(n)]  # il server non le riceve
        for i in range(n):
            firma = self.rng.randbytes(32)
            orologio = INIZIO_UNIX * 1000 + int(self.rng.gauss(0, 1500))
            self.nodi.append(Nodo(chiavi[i], intime[i], firma, self.cfg, 0, orologio))
            self.server.registra(i, chiavi[i], lambda m, f, k=firma: hmac.compare_digest(
                hmac.new(k, m, hashlib.sha512).digest(), f))
        for a, b in nucleo:
            self.nodi[a].aggiungi_persona(intime[b])
            self.nodi[b].aggiungi_persona(intime[a])
        self._coda, self._n = [], 0
        for i, p in enumerate(persone):
            for g in (LUOGO, NUCLEO):
                if self.nodi[i].prossimo_ascolto(g) >= 0:
                    self._metti(p.tappe[0][0] + self.rng.uniform(0, 1), "ascolto", (i, g))
            self.acceso_s[i] = p.tappe[-1][0] - p.tappe[0][0]
        self._metti(1.0, "server", None)
        if traccia_s:
            self._metti(0.0, "traccia", None)

    def _metti(self, t, tipo, dato):
        self._n += 1
        heapq.heappush(self._coda, (t, self._n, tipo, dato))

    # -- radio --

    def _ombra(self, a, b, t):
        k = (a, b) if a < b else (b, a)
        r = self.radio
        if k not in self.ombre:
            v = self.rng.gauss(0, r.ombra_db)
        else:
            t0, v = self.ombre[k]
            m = math.exp(-(t - t0) / r.ombra_tau_s)
            v = v * m + self.rng.gauss(0, r.ombra_db) * math.sqrt(1 - m * m)
        self.ombre[k] = (t, v)
        return v

    def _ascolto(self, i, quale, t):
        """Una finestra di ascolto: quali annunci di quel segnale arrivano, e con che forza."""
        r, g, rng, io = self.radio, self.radio.segnali[quale], self.rng, self.persone[i].dove(t)
        vicini = []
        for j, p in enumerate(self.persone):
            q = p.dove(t) if j != i and self.nodi[j].prossimo_ascolto(quale) >= 0 else None
            if q is None:
                continue
            d = math.hypot(io[0] - q[0], io[1] - q[1])
            if d < 300:
                vicini.append((j, max(d, 0.3)))
        scontro = 1 - math.exp(-2 * max(0, len(vicini) - 1) * g.durata_pacchetto_ms / g.annuncio_ms)
        inizio = t * 1000
        for j, d in vicini:
            media = (r.rssi_1m + g.potenza_db - 10 * r.esponente * math.log10(d) - r.corpo_db
                     + self._ombra(i, j, t) + self.scarto[i] + self.scarto[j])
            fase = self.fase[j]
            quando = inizio + (fase[quale] - inizio) % g.annuncio_ms
            while quando < inizio + g.finestra_ms:
                rssi = media + rng.gauss(0, r.guizzo_db)
                if rssi >= g.sensibilita and rng.random() >= scontro:
                    ms = int(quando)
                    self.nodi[i].ascolta(ms, round(rssi), self.nodi[j].annuncio(ms, quale))
                quando += g.annuncio_ms + rng.uniform(0, 10)
            # il ritardo casuale previsto dal Bluetooth fa scivolare la fase
            fase[quale] = (fase[quale] + rng.uniform(0, 10)) % g.annuncio_ms
        self.ascolti[i][quale] += 1

    # -- ciclo --

    def _spedisci(self, tipo, dato, t):
        if self.rng.random() < self.telefono.consegna:
            self._metti(t + self.rng.uniform(*self.telefono.ritardo_s), tipo, dato)

    def _raccogli(self, i):
        for tipo, arg, ms in self.nodi[i].eventi():
            self.eventi.append((ms / 1000, i, tipo, arg))

    def avanza(self, fino):
        while self._coda and self._coda[0][0] <= fino:
            t, _, tipo, dato = heapq.heappop(self._coda)
            self.t = t
            if tipo == "ascolto":
                i, quale = dato
                if self.persone[i].dove(t) is None:
                    continue  # la persona se n'e' andata: dispositivo fuori dal mondo
                if t < self.occupata[i]:
                    self._metti(self.occupata[i], "ascolto", dato)
                    continue
                self._ascolto(i, quale, t)
                self.occupata[i] = t + self.radio.segnali[quale].finestra_ms / 1000 + 0.001
                self._metti(self.occupata[i] - 0.001, "fine", dato)
            elif tipo == "fine":
                i, quale = dato
                nodo, ms = self.nodi[i], int(t * 1000)
                nodo.fine_ascolto(ms, quale)
                rapporto = nodo.rapporto(ms)
                if rapporto:
                    self.rapporti[i] += 1
                    self._spedisci("rapporto", (i, rapporto), t)
                self._raccogli(i)
                self._metti(max(t + 0.001, nodo.prossimo_ascolto(quale) / 1000), "ascolto", dato)
            elif tipo == "rapporto":
                i, dati = dato
                if self.server.rapporto(dati, INIZIO_UNIX + t) is not None:
                    self._spedisci("verdetto", (i, self.server.verdetto(i, INIZIO_UNIX + t)), t)
            elif tipo == "verdetto":
                i, dati = dato
                if self.persone[i].dove(t) is not None:
                    self.nodi[i].verdetto(int(t * 1000), dati)
                    self._raccogli(i)
            elif tipo == "server":
                for i, v in self.server.aggiorna(INIZIO_UNIX + t).items():
                    self._spedisci("verdetto", (i, v), t)
                self._metti(t + 1, "server", None)
            elif tipo == "traccia":
                self._fotografa(t)
                self._metti(t + self.traccia_s, "traccia", None)
        self.t = fino

    def _fotografa(self, t):
        fermi = []
        for i, p in enumerate(self.persone):
            q = p.dove(t)
            b = self.server.device[i].bolla
            fermi.append(None if q is None else
                         [round(q[0], 1), round(q[1], 1), self.nodi[i].stato, b or 0,
                          round(min(self.nodi[i].intervallo(g) for g in (LUOGO, NUCLEO)
                                    if self.nodi[i].prossimo_ascolto(g) >= 0) / 1000, 1)])
        self.traccia.append({"t": round(t), "p": fermi,
                             "a": sorted(self.server.archi(INIZIO_UNIX + t)),
                             "b": [[b.id, len(b.membri), b.genitore or 0] for b in self.server.vive()]})

    # -- misure --

    def consumo_ma(self, i):
        """Corrente media stimata del dispositivo i, solo per radio e attesa."""
        s, e = self.acceso_s[i], self.energia
        ma = e.riposo_ma + e.telefono_ma + e.rapporto_uc * self.rapporti[i] / 1000 / s
        for quale, g in enumerate(self.radio.segnali):
            if self.nodi[i].prossimo_ascolto(quale) >= 0:
                ma += g.annuncio_uc / (g.annuncio_ms + 5)
                ma += e.ascolto_ma * self.ascolti[i][quale] * g.finestra_ms / 1000 / s
        return ma

    def eventi_server(self):
        return [(t - INIZIO_UNIX, tipo, b, d) for t, tipo, b, d in self.server.eventi]
