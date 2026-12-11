# Simulatore / Simulator

Fa muovere persone virtuali, simula radio e telefoni, e in ogni persona fa girare la libreria C vera.
*It moves virtual people around, simulates radio and phones, and runs the real C library inside each person.*

| Comando / Command | Cosa fa / What it does |
| --- | --- |
| `python -m unittest` | Esegue i test / Runs the tests |
| `python scenari.py coppia` | Una coppia che si incontra e si separa / A couple meeting and parting |
| `python taratura.py corpo` | Tasche e corpi che assorbono di più / Pockets and bodies absorbing more signal |

Gli altri scenari, `taratura.py` senza argomenti e `taratura.py conferma` hanno bisogno del server, che qui non c'è.
*The other scenarios, `taratura.py` alone and `taratura.py conferma` need the server, which is not included.*

Le costanti radio ed energetiche in `mondo.py` sono ipotesi, da sostituire con misure vere.
*The radio and energy constants in `mondo.py` are assumptions, to be replaced by real measurements.*
