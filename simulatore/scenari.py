"""Gli scenari e le loro misure. Ognuno ritorna (mondo, misure)."""
import math
import random
from statistics import mean, median

from conteggio import CONTEGGIO, Parametri, serve_conteggio
from mondo import Mondo, Persona
from nucleo_c import INCONTRATO, SALUTATO, config


def _perc(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(q * len(v)))] if v else None


def _autonomia(m, batteria_mah=150):
    """Giorni con la batteria piu' piccola del piano, al netto del 20% di margine."""
    return batteria_mah * 0.8 / mean(m.consumo_ma(i) for i in range(len(m.persone))) / 24


def coppia(seme=1, cfg=None, incontri=6, **k):
    """Due persone del nucleo: si avvicinano, stanno insieme 10 minuti, si allontanano.

    Senza configurazione usa solo il segnale del nucleo, come nel pilota.
    """
    cfg = cfg or config(luogo={"enabled": 0})
    rng = random.Random(seme)
    tappe, vicini, t = [(0, 300, 0)], [], 0
    for _ in range(incontri):
        t += rng.uniform(600, 1800)
        tappe.append((t, 300, 0))
        arrivo = t + 298 / 1.3
        tappe += [(arrivo, 2, 0), (arrivo + 600, 2, 0), (arrivo + 600 + 298 / 1.3, 300, 0)]
        # "vicini" = entro 5 m; "lontani" = oltre 30 m
        vicini.append((arrivo - 3 / 1.3, arrivo + 600, arrivo + 600 + 28 / 1.3))
        t = arrivo + 600 + 298 / 1.3
    m = Mondo([Persona([(0, 0, 0), (t + 300, 0, 0)]), Persona(tappe + [(t + 300, 300, 0)])],
              seme, cfg, nucleo=[(0, 1)], **k)
    m.avanza(t + 300)
    ritardi, mancati, sfarfalli, saluti, insieme, distanze = [], 0, 0, [], [], []
    for inizio, fine, lontani in vicini:
        visti = []
        for chi in (0, 1):
            ev = [(q, tipo) for q, p, tipo, _ in m.eventi if p == chi and inizio - 240 < q < fine + 600]
            primo = next((q for q, tipo in ev if tipo == INCONTRATO), None)
            if primo is None or primo > fine:
                mancati += 1
                continue
            visti.append(primo)
            ritardi.append(max(0, primo - inizio))
            distanze.append(math.dist(m.persone[0].dove(primo), m.persone[1].dove(primo)))
            sfarfalli += sum(tipo == SALUTATO and q < fine for q, tipo in ev)
            ultimo = max((q for q, tipo in ev if tipo == SALUTATO), default=None)
            if ultimo:
                saluti.append(ultimo - lontani)
        if len(visti) == 2:
            insieme.append(abs(visti[0] - visti[1]))
    return m, {"incontri": incontri * 2, "mancati": mancati, "ritardi": ritardi, "sfarfalli": sfarfalli,
               "saluti": saluti, "distanze": distanze, "scarto_tra_i_due": insieme, "autonomia_g": _autonomia(m)}


def _ospite(rng, entra, resta, largo, fondo):
    """Entra dalla porta, cambia posto ogni tanto, esce dalla porta."""
    def posto():
        return rng.uniform(0.5, largo - 0.5), rng.uniform(0.5, fondo - 0.5)

    porta = (0, fondo / 2)
    tappe, t, qui = [(entra - 25, -30, fondo / 2), (entra, *porta)], entra, porta
    while t < entra + resta:
        la = posto()
        t += max(1, math.dist(qui, la) / 0.8)
        tappe.append((t, *la))
        t += rng.expovariate(1 / 400)
        tappe.append((t, *la))
        qui = la
    t += max(1, math.dist(qui, porta) / 1.0)
    tappe += [(t, *porta), (t + 25, -30, fondo / 2)]
    return Persona(tappe), t


def locale(seme=1, cfg=None, gente=25, parametri=None, **k):
    """Un locale di 12 x 8 m: la gente arriva in 20 minuti, si muove, va via dopo 40-80."""
    serve_conteggio()
    rng = random.Random(seme)
    ospiti, dentro = [], []
    for _ in range(gente):
        entra = rng.uniform(60, 1260)
        p, esce = _ospite(rng, entra, rng.uniform(2400, 4800), 12, 8)
        ospiti.append(p)
        dentro.append((entra, esce))
    parametri = parametri or Parametri()
    m = Mondo(ospiti, seme, cfg, parametri=parametri, **k)
    fine = max(u for _, u in dentro) + parametri.tolleranza_s + 400
    m.avanza(fine)
    ev = m.eventi_server()
    nascite = [t for t, tipo, *_ in ev if tipo == "nasce"]
    morti = [t for t, tipo, *_ in ev if tipo == "muore"]
    decimo = sorted(e for e, _ in dentro)[parametri.soglia - 1]
    nata = nascite[0] if nascite else None
    ingressi, uscite_false, fantasmi = [], 0, []
    for i, (e, u) in enumerate(dentro):
        miei = [(t, tipo) for t, tipo, _, d in ev if d == i]
        primo = next((t for t, tipo in miei if tipo == "entra"), None)
        if primo is not None and nata is not None and e > nata:
            ingressi.append(max(0, primo - e))
        # la fine della bolla non e' un'uscita sbagliata: li' escono tutti per regola
        uscite_false += sum(tipo == "esce" and t < u and t not in morti for t, tipo in miei)
        if primo is not None:
            via = max((t for t, tipo in miei if tipo == "esce"), default=fine)
            if via > u:
                fantasmi.append(via - u)
    return m, {"nata_dopo": None if nata is None else nata - decimo, "bolle": len(nascite),
               "vive_alla_fine": len(nascite) - len(morti),
               "ingressi": ingressi, "uscite_false": uscite_false, "fantasmi": fantasmi,
               "rapporti_ora": sum(m.rapporti) / sum(m.acceso_s) * 3600,
               "ignorati": sum(n.ignorati for n in m.nodi), "autonomia_g": _autonomia(m)}


def catena(seme=1, cfg=None, gente=12, passo=9, **k):
    """Una fila: ognuno sente solo i vicini, nessuno vede dieci persone da solo."""
    serve_conteggio()
    m = Mondo([Persona([(0, i * passo, 0), (1800, i * passo, 0)]) for i in range(gente)], seme, cfg, **k)
    visti, massimo = [], 0
    for t in range(60, 1801, 30):
        m.avanza(t)
        massimo = max(massimo, max(n.vicini for n in m.nodi))
        visti.append(sum(d.bolla is not None for d in m.server.device.values()))
    nascite = [t for t, tipo, *_ in m.eventi_server() if tipo == "nasce"]
    return m, {"nata_a": nascite[0] if nascite else None, "bolle": len(nascite),
               "media_dentro": mean(visti[len(visti) // 2:]), "max_vicini_diretti": massimo}


def passanti(seme=1, cfg=None, gente=40, **k):
    """Tre amici fermi sul marciapiede e 40 passanti in mezz'ora: non deve nascere niente."""
    serve_conteggio()
    rng = random.Random(seme)
    gruppo = [Persona([(0, x, 3), (2100, x, 3)]) for x in (0, 1, 2)]
    for _ in range(gente):
        t, verso, y, v = rng.uniform(0, 1800), rng.choice((-1, 1)), rng.uniform(0, 2), rng.uniform(1, 1.6)
        gruppo.append(Persona([(t, -60 * verso, y), (t + 120 / v, 60 * verso, y)]))
    m = Mondo(gruppo, seme, cfg, **k)
    m.avanza(2100)
    return m, {"bolle": sum(t == "nasce" for _, t, *_ in m.eventi_server())}


def due_gruppi(seme=1, cfg=None, **k):
    """Due gruppi lontani formano due bolle; poi il piu' piccolo raggiunge l'altro."""
    serve_conteggio()
    rng = random.Random(seme)
    gente = []
    for _ in range(14):
        x, y = rng.uniform(0, 8), rng.uniform(0, 6)
        gente.append(Persona([(0, x, y), (2700, x, y)]))
    for _ in range(11):
        x, y = rng.uniform(80, 87), rng.uniform(0, 6)
        gente.append(Persona([(0, x, y), (900 + rng.uniform(0, 20), x, y), (1000, x - 72, y), (2700, x - 72, y)]))
    m = Mondo(gente, seme, cfg, **k)
    m.avanza(2700)
    ev = m.eventi_server()
    return m, {"bolle": sum(t == "nasce" for _, t, *_ in ev),
               "figlia_dopo": next((t - 1000 for t, tipo, *_ in ev if tipo == "figlia"), None)}


SCENARI = {"coppia": coppia, "locale": locale, "catena": catena, "passanti": passanti, "due_gruppi": due_gruppi}

if __name__ == "__main__":
    import sys
    import time
    for nome in sys.argv[1:] or (SCENARI if CONTEGGIO else ["coppia"]):
        t0 = time.time()
        _, r = SCENARI[nome]()
        corte = {k: (f"mediana {median(v):.0f}, p95 {_perc(v, .95):.0f}, n {len(v)}" if v else "-")
                 if isinstance(v, list) else (round(v, 1) if isinstance(v, float) else v) for k, v in r.items()}
        print(f"{nome} ({time.time() - t0:.1f}s): {corte}")
