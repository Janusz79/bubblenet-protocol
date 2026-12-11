"""Prove della libreria C e della logica del server. Uso: python -m unittest -v"""
import hashlib
import hmac
import struct
import unittest

import scenari
from conteggio import CONTEGGIO, Parametri, Presenza
from mondo import INIZIO_UNIX, Radio
from nucleo_c import (ALLINEA, BOLLA, CERCA, CONFERMA, DAVIDE, ENTRATO, FISSO, INCONTRATO, LUOGO, NUCLEO, SALUTATO,
                      TRICKLE, USCITO, Nodo, config)

if CONTEGGIO:
    from presenza import deriva_token
con_conteggio = unittest.skipUnless(CONTEGGIO, "serve la logica di conteggio del server")
UNIX = INIZIO_UNIX * 1000
K = [bytes([i + 1]) * 32 for i in range(60)]
F = [bytes([i + 101]) * 32 for i in range(60)]  # firma
N = [bytes([i + 180]) * 32 for i in range(60)]  # nucleo


def nodo(i, nucleo=None, **luogo):
    return Nodo(K[i], N[i], F[i], config(luogo=luogo, nucleo=nucleo), 0, UNIX)


def giro(n, ora, *sentiti, rssi=-60, segnale=LUOGO):
    """Una finestra di ascolto in cui arrivano gli annunci dati."""
    for a in sentiti:
        n.ascolta(ora, rssi, a)
    n.fine_ascolto(ora + 300, segnale)


def coppia(**nucleo):
    a, b = nodo(0, nucleo), nodo(1, nucleo)
    a.aggiungi_persona(N[1])
    b.aggiungi_persona(N[0])
    return a, b


def tipi(n):
    return [t for t, *_ in n.eventi()]


def verifica(i):
    return lambda m, f: hmac.compare_digest(hmac.new(F[i], m, hashlib.sha512).digest(), f)


def rapporto_finto(i, vicini, seq, ora, chiave_firma=None):
    per = int(ora) // 900
    d = b"\x08" + deriva_token(K[i], per) + struct.pack("<IIBB", int(ora), seq, len(vicini), 0)
    d += b"".join(deriva_token(K[v], per) + bytes([60, 0]) for v in vicini)
    return d + hmac.new(chiave_firma or F[i], d, hashlib.sha512).digest()


def server(n, **p):
    s = Presenza(Parametri(**p))
    for i in range(n):
        s.registra(i, K[i], verifica(i))
    return s


def tutti_si_vedono(s, chi, seq, ora):
    for i in chi:
        assert s.rapporto(rapporto_finto(i, [j for j in chi if j != i], seq, ora), ora) == i


class Token(unittest.TestCase):
    def test_il_token_e_quello_della_specifica(self):
        atteso = hmac.new(K[0], b"bubblenet-nucleo" + struct.pack("<I", 12345), hashlib.sha256).digest()[:8]
        self.assertEqual(nodo(0).token(K[0], 12345, NUCLEO), atteso)

    @con_conteggio
    def test_c_e_server_calcolano_lo_stesso_token(self):
        self.assertEqual(nodo(0).token(K[0], 12345), deriva_token(K[0], 12345))

    def test_il_token_cambia_e_l_annuncio_sta_in_31_byte(self):
        n = nodo(0)
        a, b = n.annuncio(0), n.annuncio(900_000)
        self.assertNotEqual(a[1:9], b[1:9])
        self.assertLessEqual(len(a) + 3 + 4, 31)  # flag + intestazione service data


class Nucleo(unittest.TestCase):
    """Il segnale della coppia."""

    def test_si_riconoscono_al_primo_annuncio_un_estraneo_no(self):
        a, b = coppia()
        x = nodo(2)
        x.aggiungi_persona(N[3])
        for n in (a, x):
            giro(n, 0, b.annuncio(0, NUCLEO), segnale=NUCLEO)
        self.assertEqual([(t, i) for t, i, _ in a.eventi()], [(INCONTRATO, 0)])
        self.assertEqual(tipi(x), [])

    def test_senza_persone_il_segnale_e_spento(self):
        a = nodo(0)
        self.assertEqual((a.annuncio(0, NUCLEO), a.prossimo_ascolto(NUCLEO)), (b"", -1))
        a.aggiungi_persona(N[1])
        self.assertEqual((len(a.annuncio(0, NUCLEO)), a.prossimo_ascolto(NUCLEO)), (9, 0))

    def test_i_due_segnali_non_si_collegano(self):
        a, b = coppia()
        self.assertNotEqual(b.annuncio(0, NUCLEO)[1:9], b.annuncio(0, LUOGO)[1:9])
        self.assertNotEqual(a.token(K[0], 5, NUCLEO), a.token(K[0], 5, LUOGO))
        giro(a, 0, b.annuncio(0, LUOGO))
        giro(a, 2000, b.annuncio(2000, LUOGO))
        self.assertEqual((tipi(a), a.vicini), ([], 1))      # il segnale dei luoghi non rivela la coppia
        giro(a, 4000, b.annuncio(4000, NUCLEO), segnale=NUCLEO)
        self.assertEqual((tipi(a), a.vicini), ([INCONTRATO], 1))  # e quello della coppia non fa numero

    def test_incontrarsi_chiede_un_segnale_decente_restare_no(self):
        a, b = coppia()
        giro(a, 0, b.annuncio(0, NUCLEO), rssi=-94, segnale=NUCLEO)
        self.assertEqual(tipi(a), [])
        giro(a, 1000, b.annuncio(1000, NUCLEO), rssi=-89, segnale=NUCLEO)
        for t in range(2000, 400_000, 15_000):
            giro(a, t, b.annuncio(t, NUCLEO), rssi=-102, segnale=NUCLEO)
        self.assertEqual(tipi(a), [INCONTRATO])

    def test_un_minuto_di_silenzio_si_perdona_novanta_secondi_no(self):
        a, b = coppia()
        giro(a, 0, b.annuncio(0, NUCLEO), segnale=NUCLEO)
        for t in range(1000, 80_000, 1000):
            giro(a, t, segnale=NUCLEO)
        self.assertEqual(tipi(a), [INCONTRATO])
        giro(a, 91_000, segnale=NUCLEO)
        self.assertEqual(tipi(a), [SALUTATO])

    def test_al_primo_silenzio_torna_ad_ascoltare_spesso(self):
        a, b = coppia()
        for t in range(0, 200_000, 15_000):
            giro(a, t, b.annuncio(t, NUCLEO), segnale=NUCLEO)
        self.assertEqual(a.intervallo(NUCLEO), 15_000)
        giro(a, 210_000, segnale=NUCLEO)
        self.assertEqual(a.intervallo(NUCLEO), 1000)

    def test_la_folla_non_tocca_l_ascolto_della_coppia(self):
        a, _ = coppia()
        for t in (0, 2000, 5000, 10_000):
            giro(a, t, segnale=NUCLEO)
        giro(a, 20_000, *[nodo(i).annuncio(20_000) for i in range(5, 25)])
        self.assertEqual(a.intervallo(NUCLEO), 15_000)
        self.assertLess(a.intervallo(LUOGO), 2000)

    def test_la_stessa_persona_resta_tale_quando_cambia_token(self):
        a, b = coppia()
        for t in range(800_000, 1_000_000, 5000):
            giro(a, t, b.annuncio(t, NUCLEO), segnale=NUCLEO)
        self.assertEqual(tipi(a), [INCONTRATO])


class Vicini(unittest.TestCase):
    """Il segnale dei luoghi."""

    def test_una_sola_finestra_non_basta(self):
        a, b = nodo(0), nodo(1)
        giro(a, 0, *[b.annuncio(0)] * 5)
        self.assertEqual(a.vicini, 0)
        giro(a, 1000, b.annuncio(1000))
        self.assertEqual(a.vicini, 1)

    def test_esce_solo_dopo_n_cicli_e_venti_secondi(self):
        a, b = nodo(0), nodo(1)
        for t in (0, 1000):
            giro(a, t, b.annuncio(t))
        for t in range(2000, 20_000, 1000):
            giro(a, t)
        self.assertEqual(a.vicini, 1)
        giro(a, 21_500)
        self.assertEqual(a.vicini, 0)

    def test_segnale_debole_e_dati_sporchi_ignorati(self):
        a, b = nodo(0), nodo(1)
        for t in (0, 1000, 2000):
            giro(a, t, b.annuncio(t), rssi=-92)
        self.assertEqual(a.vicini, 0)
        self.assertLess(a.ascolta(3000, -50, b"abc"), 0)
        self.assertLess(a.ascolta(3000, -50, b"\xff" * 14), 0)

    def test_tabella_piena_non_perde_i_confermati(self):
        a = nodo(0)
        amici = [nodo(i).annuncio(0) for i in range(1, 60)]
        for t in (0, 1000, 2000):
            giro(a, t, *amici[:48])
        self.assertEqual(a.vicini, 48)
        for t in (3000, 4000):
            giro(a, t, *amici, rssi=-40)
        self.assertEqual(a.vicini, 48)
        self.assertGreater(a.ignorati, 0)


class Intervallo(unittest.TestCase):
    def test_formula_a(self):
        a, b = nodo(0, policy=DAVIDE, c_permille=500, t_min_ms=1000, t_max_ms=16000), nodo(1)
        giro(a, 0)
        self.assertEqual(a.intervallo(), 2000)            # stabile: T / (1 - 0,5)
        giro(a, 3000)
        giro(a, 8000, b.annuncio(8000))
        self.assertEqual(a.intervallo(), 2666)            # novita': T / (1 + 0,5)
        for t in range(10_000, 200_000, 20_000):
            giro(a, t, b.annuncio(t))
        self.assertEqual(a.intervallo(), 16000)           # mai oltre il massimo

    def test_trickle_e_fisso(self):
        a, f, b = nodo(0, policy=TRICKLE), nodo(2, policy=FISSO, t_max_ms=5000), nodo(1)
        for t in (0, 3000, 8000):
            giro(a, t)
            giro(f, t)
        self.assertEqual((a.intervallo(), f.intervallo()), (8000, 5000))
        giro(a, 20_000, b.annuncio(20_000))
        self.assertEqual(a.intervallo(), 1000)


class Stati(unittest.TestCase):
    def test_i_quattro_stati(self):
        a, b = nodo(0), nodo(1)
        self.assertEqual(a.stato, CERCA)
        for t in (0, 1000):
            giro(a, t, b.annuncio(t))
        self.assertEqual(a.stato, ALLINEA)
        self.assertEqual(a.rapporto(1300), b"")
        giro(a, 4500, b.annuncio(4500))
        self.assertGreater(len(a.rapporto(4800)), 0)
        self.assertEqual(a.stato, CONFERMA)
        a.verdetto(5000, b"\1\1TAGX\x0c")
        self.assertEqual((a.stato, a.presenti), (BOLLA, 12))
        self.assertEqual(a.annuncio(5000)[9:], b"TAGX\x0c")
        for t in range(6000, 40_000, 2000):
            giro(a, t)
        self.assertEqual(a.stato, CERCA)
        self.assertEqual([t for t, *_ in a.eventi()], [ENTRATO, USCITO])
        self.assertEqual(a.annuncio(41_000)[9:], bytes(5))

    def test_configurazione_assurda_rifiutata(self):
        for c in ({"t_min_ms": 0}, {"c_permille": 1000}, {"t_max_ms": 10}, {"policy": 9}):
            with self.assertRaises(RuntimeError):
                nodo(0, **c)


@con_conteggio
class Server(unittest.TestCase):
    T = float(INIZIO_UNIX)

    def test_rapporto_del_codice_c_accettato_e_manomesso_rifiutato(self):
        a, b, s = nodo(0), nodo(1), server(2)
        for t in (0, 1000, 5000):
            giro(a, t, b.annuncio(t))
        r = a.rapporto(5300)
        for pos in (3, 10, 20, len(r) - 1):
            rotto = bytearray(r)
            rotto[pos] ^= 1
            self.assertIsNone(s.rapporto(bytes(rotto), self.T + 5))
        self.assertIsNone(s.rapporto(r[:-1], self.T + 5))
        self.assertEqual(s.rapporto(r, self.T + 5), 0)
        self.assertEqual(s.device[0].vicini, {1})
        self.assertIsNone(s.rapporto(r, self.T + 6))
        self.assertEqual(s.scartati["ripetuto"], 1)

    def test_firma_di_un_altro_e_rapporto_vecchio_rifiutati(self):
        s = server(3)
        self.assertIsNone(s.rapporto(rapporto_finto(0, [1], 0, self.T, F[2]), self.T))
        self.assertIsNone(s.rapporto(rapporto_finto(0, [1], 0, self.T), self.T + 600))
        self.assertEqual((s.scartati["firma"], s.scartati["orario"]), (1, 1))

    def test_una_voce_sola_non_fa_un_contatto(self):
        s = server(3)
        s.rapporto(rapporto_finto(0, [1, 2], 0, self.T), self.T)
        self.assertEqual(s.archi(self.T), set())
        s.rapporto(rapporto_finto(1, [0], 0, self.T), self.T)
        self.assertEqual(s.archi(self.T), {(0, 1)})

    def test_vita_di_una_bolla(self):
        s = server(10, soglia=10, tolleranza_s=100, conferma_s=10)
        tutti_si_vedono(s, range(10), 0, self.T)
        s.aggiorna(self.T)
        self.assertEqual(s.vive(), [])                      # non ancora confermata
        nuovi = s.aggiorna(self.T + 10)
        self.assertEqual(len(nuovi), 10)
        b, = s.vive()
        tutti_si_vedono(s, range(5), 1, self.T + 20)
        for i in range(5, 10):
            s.rapporto(rapporto_finto(i, [], 1, self.T + 20), self.T + 20)
        s.aggiorna(self.T + 20)
        self.assertEqual(len(b.membri), 5)
        s.aggiorna(self.T + 119)
        self.assertIsNone(b.morta_a)                        # dentro la tolleranza
        fine = s.aggiorna(self.T + 121)
        self.assertIsNotNone(b.morta_a)
        self.assertIsNone(b.chiave)                         # chiave distrutta
        self.assertEqual({v[1] for v in fine.values()}, {0})

    def test_nove_non_bastano(self):
        s = server(9)
        tutti_si_vedono(s, range(9), 0, self.T)
        for k in range(60):
            s.aggiorna(self.T + k)
        self.assertEqual(s.vive(), [])

    def test_la_piu_grande_diventa_genitore(self):
        s = server(7, soglia=3, conferma_s=0, fusione_s=60)
        tutti_si_vedono(s, range(4), 0, self.T)
        tutti_si_vedono(s, range(4, 7), 0, self.T)
        s.aggiorna(self.T)
        grande, piccola = sorted(s.vive(), key=lambda b: -len(b.membri))
        tutti_si_vedono(s, range(7), 1, self.T + 10)
        s.aggiorna(self.T + 10)
        self.assertIsNone(piccola.genitore)
        s.aggiorna(self.T + 70)
        self.assertEqual((piccola.genitore, grande.genitore), (grande.id, None))
        self.assertEqual((len(grande.membri), len(piccola.membri)), (4, 3))


    def test_un_contatto_solo_non_fonde_due_bolle(self):
        s = server(6, soglia=3, conferma_s=0, fusione_s=10)
        gruppi = [(0, 1, 2), (3, 4, 5)]
        for g in gruppi:
            tutti_si_vedono(s, g, 0, self.T)
        s.aggiorna(self.T)
        for g in gruppi:
            for i in g:
                altri = [j for j in g if j != i] + ({2: [3], 3: [2]}.get(i, []))
                s.rapporto(rapporto_finto(i, altri, 1, self.T + 1), self.T + 1)
        for k in range(1, 60):
            s.aggiorna(self.T + k)
        self.assertEqual([b.genitore for b in s.vive()], [None, None])


class Insieme(unittest.TestCase):
    """Scenari completi, con radio disturbata e messaggi persi."""

    def test_coppia(self):
        for seme in range(1, 6):
            _, r = scenari.coppia(seme)
            self.assertEqual(r["mancati"], 0, f"seme {seme}")

    def test_coppia_con_il_segnale_molto_assorbito(self):
        esiti = [scenari.coppia(seme, radio=Radio(corpo_db=30))[1] for seme in range(1, 11)]
        self.assertEqual(sum(r["mancati"] for r in esiti), 0)
        self.assertLessEqual(sum(r["sfarfalli"] for r in esiti), 3)  # su 120 incontri

    @con_conteggio
    def test_passanti_non_fanno_bolla(self):
        # rara, non impossibile: con 60 s di conferma ne abbiamo vista 1 su 100 semi (taratura.py conferma)
        nate = sum(scenari.passanti(seme)[1]["bolle"] > 0 for seme in range(1, 41))
        self.assertLessEqual(nate, 1)

    @con_conteggio
    def test_locale_una_bolla_che_nasce_e_muore(self):
        _, r = scenari.locale(2)
        self.assertEqual((r["bolle"], r["vive_alla_fine"]), (1, 0))

    def test_stesso_seme_stesso_risultato(self):
        self.assertEqual(scenari.coppia(7)[1], scenari.coppia(7)[1])


if __name__ == "__main__":
    unittest.main()
