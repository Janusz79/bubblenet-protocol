"""Confronta le regole per il tempo T (formula (a) del 2012, Trickle, T fisso) e i valori di c.

La stessa regola viene provata sul segnale del nucleo (scenario coppia, con un corpo che
assorbe 24 dB) e su quello dei luoghi (scenario locale).

Uso: python taratura.py [semi]         scrive risultati/taratura.json e .md
     python taratura.py conferma [semi]  quanto deve reggere un gruppo prima che nasca la bolla
     python taratura.py corpo [semi]   quanto regge la coppia se tasche e corpi assorbono molto
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean, median

import scenari
from conteggio import Parametri, serve_conteggio
from mondo import LUNGA_E_FORTE, LUNGA_PORTATA, NORMALE, PIU_FORTE, Radio
from nucleo_c import DAVIDE, FISSO, TRICKLE, config

T_MAX = (15, 30)
REGOLE = [("fisso", {"policy": FISSO, "t_max_ms": s * 1000}) for s in (1, 3, 5, 10, 15, 30)]
for m in T_MAX:
    REGOLE += [(f"formula (a), c={c / 1000:g}", {"policy": DAVIDE, "c_permille": c, "t_max_ms": m * 1000})
               for c in (50, 100, 200, 300, 500, 700, 900)]
    REGOLE.append(("Trickle", {"policy": TRICKLE, "t_max_ms": m * 1000}))


def prova(arg):
    k, seme = arg
    regola = REGOLE[k][1]
    _, c = scenari.coppia(seme, config(luogo={"enabled": 0}, nucleo=regola), radio=Radio(corpo_db=24))
    _, l = scenari.locale(seme, config(luogo=regola))
    return k, c, l


def p95(v):
    v = sorted(v)
    return v[min(len(v) - 1, int(.95 * len(v)))] if v else None


def prova_conferma(arg):
    s, seme = arg
    p = Parametri(conferma_s=s)
    return (s, scenari.passanti(seme, parametri=p)[1]["bolle"] > 0, scenari.locale(seme, parametri=p)[1]["nata_dopo"])


def conferma(semi):
    serve_conteggio()
    attese = (10, 30, 60, 120, 180)
    with ProcessPoolExecutor() as ex:
        tutto = list(ex.map(prova_conferma, [(s, k) for s in attese for k in range(1, semi + 1)], chunksize=4))
    testo = [f"{semi} semi per riga. 'Nascita' = secondi dopo l'ingresso della decima persona nel locale.", "",
             "| conferma (s) | bolle false tra i passanti | nascita mediana nel locale | mai nate |", "|" + " --- |" * 4]
    for s in attese:
        x = [t for t in tutto if t[0] == s]
        nate = [t[2] for t in x if t[2] is not None]
        testo.append(f"| {s} | {sum(t[1] for t in x)}/{semi} | {median(nate):.0f} | {semi - len(nate)} |")
    out = Path(__file__).parent / "risultati"
    out.mkdir(exist_ok=True)
    (out / "conferma.md").write_text("\n".join(testo) + "\n", "utf8")
    print("\n".join(testo))


PERDITE = (12, 24, 30, 36, 42)
_SEVERE = {"enter_rssi": -88, "stay_rssi": -94, "confirm_scans": 2, "exit_min_ms": 20000}
VARIANTI = {  # segnale radio, regole diverse da quelle predefinite
    "segnale unico di prima": (NORMALE, _SEVERE),
    "regole tolleranti, potenza normale": (NORMALE, {"enter_rssi": -98}),
    "regole tolleranti, +8 dBm (scelto)": (PIU_FORTE, {}),
    "regole tolleranti, lunga portata": (LUNGA_PORTATA, {"enter_rssi": -98}),
    "regole tolleranti, lunga portata e +8 dBm": (LUNGA_E_FORTE, {}),
}


def prova_corpo(arg):
    nome, db, seme = arg
    segnale, regole = VARIANTI[nome]
    return nome, db, scenari.coppia(seme, config(luogo={"enabled": 0}, nucleo=regole),
                                    radio=Radio(corpo_db=db, segnali=(NORMALE, segnale)))[1]


def corpo(semi):
    with ProcessPoolExecutor() as ex:
        tutto = list(ex.map(prova_corpo, [(n, db, s) for n in VARIANTI for db in PERDITE
                                          for s in range(1, semi + 1)], chunksize=4))
    testo = [f"Coppia a 2 metri per 10 minuti, {semi} semi. Perdita media dovuta a tasche e corpi.", "",
             "| segnale | perdita (dB) | mancati | interruzioni | ritardo mediano (s) | ritardo p95 (s) | "
             "distanza mediana (m) | saluto dopo (s) | autonomia (giorni) |", "|" + " --- |" * 9]
    righe = []
    for nome in VARIANTI:
        for db in PERDITE:
            r = [x[2] for x in tutto if x[:2] == (nome, db)]
            v = {k: [y for x in r for y in x[k]] for k in ("ritardi", "distanze", "saluti")}
            q = {"variante": nome, "db": db, "incontri": sum(x["incontri"] for x in r),
                 "mancati": sum(x["mancati"] for x in r), "sfarfalli": sum(x["sfarfalli"] for x in r),
                 "ritardo_mediano": median(v["ritardi"]), "ritardo_p95": p95(v["ritardi"]),
                 "distanza_mediana": median(v["distanze"]), "saluto_mediano": median(v["saluti"]),
                 "autonomia": mean(x["autonomia_g"] for x in r)}
            righe.append(q)
            testo.append(f"| {nome} | {db} | {q['mancati']}/{q['incontri']} | {q['sfarfalli']} | "
                         f"{q['ritardo_mediano']:.0f} | {q['ritardo_p95']:.0f} | {q['distanza_mediana']:.0f} | "
                         f"{q['saluto_mediano']:.0f} | {q['autonomia']:.0f} |")
    out = Path(__file__).parent / "risultati"
    out.mkdir(exist_ok=True)
    (out / "corpo.json").write_text(json.dumps({"semi": semi, "righe": righe}, indent=1, ensure_ascii=False), "utf8")
    (out / "corpo.md").write_text("\n".join(testo) + "\n", "utf8")
    print("\n".join(testo))


def main():
    if sys.argv[1:2] in (["corpo"], ["conferma"]):
        return (corpo if sys.argv[1] == "corpo" else conferma)(int(sys.argv[2]) if len(sys.argv) > 2 else 20)
    serve_conteggio()
    semi = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    with ProcessPoolExecutor() as ex:
        tutto = list(ex.map(prova, [(k, s) for k in range(len(REGOLE)) for s in range(1, semi + 1)], chunksize=4))
    righe = []
    for k, (nome, cfg) in enumerate(REGOLE):
        c = [r[1] for r in tutto if r[0] == k]
        l = [r[2] for r in tutto if r[0] == k]
        rit = [x for r in c for x in r["ritardi"]]
        righe.append({
            "regola": nome, "t_max": cfg["t_max_ms"] // 1000,
            "incontri": sum(r["incontri"] for r in c), "mancati": sum(r["mancati"] for r in c),
            "sfarfalli": sum(r["sfarfalli"] for r in c),
            "ritardo_mediano": median(rit), "ritardo_p95": p95(rit),
            "scarto_p95": p95([x for r in c for x in r["scarto_tra_i_due"]]),
            "saluto_mediano": median([x for r in c for x in r["saluti"]]),
            "autonomia_coppia": mean(r["autonomia_g"] for r in c),
            "nascita": median([r["nata_dopo"] for r in l if r["nata_dopo"] is not None]),
            "mai_nate": sum(r["nata_dopo"] is None for r in l),
            "bolle_doppie": sum(r["bolle"] > 1 for r in l),
            "uscite_false": sum(r["uscite_false"] for r in l),
            "fantasma_mediano": median([x for r in l for x in r["fantasmi"]]),
            "rapporti_ora": mean(r["rapporti_ora"] for r in l),
            "autonomia_locale": mean(r["autonomia_g"] for r in l)})
    out = Path(__file__).parent / "risultati"
    out.mkdir(exist_ok=True)
    (out / "taratura.json").write_text(json.dumps({"semi": semi, "righe": righe}, indent=1, ensure_ascii=False), "utf8")
    colonne = list(righe[0])
    f = lambda v: f"{v:.1f}" if isinstance(v, float) else str(v)
    testo = [f"{semi} semi per riga. Tempi in secondi, autonomia in giorni (150 mAh, stima).", "",
             "| " + " | ".join(colonne) + " |", "|" + " --- |" * len(colonne)]
    testo += ["| " + " | ".join(f(r[c]) for c in colonne) + " |" for r in righe]
    (out / "taratura.md").write_text("\n".join(testo) + "\n", "utf8")
    print("\n".join(testo))


if __name__ == "__main__":
    main()
