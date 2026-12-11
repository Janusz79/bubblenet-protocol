"""Porta d'ingresso alla logica che conta le persone e fa nascere le bolle.

Se il modulo `presenza` del server non c'e', al suo posto c'e' un sostituto che non conta
niente: la coppia funziona lo stesso, perche' si riconosce senza server.
"""
import nucleo_c  # noqa: F401  (prepara i percorsi)

try:
    from presenza import Parametri, Presenza, deriva_token  # noqa: F401
    CONTEGGIO = True
except ImportError:
    from types import SimpleNamespace

    CONTEGGIO = False
    Parametri = SimpleNamespace

    class Presenza:
        def __init__(self, parametri=None):
            self.device, self.eventi = {}, []

        def registra(self, id, chiave, verifica):
            self.device[id] = SimpleNamespace(bolla=None)

        def rapporto(self, dati, ora):
            return None

        def aggiorna(self, ora):
            return {}

        def archi(self, ora):
            return set()

        def vive(self):
            return []


def serve_conteggio():
    if not CONTEGGIO:
        raise SystemExit("Questo scenario ha bisogno della logica di conteggio del server, che qui non c'e'.")
