# Simulatore / Simulator

Fa muovere persone virtuali, simula radio, telefoni e server, e in ogni persona fa girare la libreria C vera.
*It moves virtual people around, simulates radio, phones and server, and runs the real C library inside each person.*

| Comando / Command | Cosa fa / What it does |
| --- | --- |
| `python -m unittest` | Esegue i test / Runs the tests |
| `python scenari.py` | Esegue tutti gli scenari, o uno solo: `python scenari.py coppia` / Runs every scenario, or just one |
| `python taratura.py` | Confronta la formula (a), Trickle e T fisso / Compares formula (a), Trickle and fixed T |
| `python taratura.py conferma` | Quanto deve reggere un gruppo prima che nasca la bolla / How long a group must hold before the bubble is born |
| `python taratura.py corpo` | Tasche e corpi che assorbono di più / Pockets and bodies absorbing more signal |

Le costanti radio ed energetiche in `mondo.py` sono ipotesi, da sostituire con misure vere.
*The radio and energy constants in `mondo.py` are assumptions, to be replaced by real measurements.*
