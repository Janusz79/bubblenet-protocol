# presenza

La libreria di riconoscimento: un solo file C99, senza dipendenze, senza memoria dinamica e senza virgola mobile.
Oggi gira nel simulatore; è scritta per girare poi nel firmware Zephyr del dispositivo. Ogni dispositivo occupa circa 3,9 KB di RAM.

- `include/bubblenet.h`: l'interfaccia, con le quattro cose che deve fare chi la ospita
- `src/bubblenet.c`: token, vicini, i due segnali, formula (a), quattro stati, rapporti firmati
- `compila.py`: la compila per il PC con gcc, clang o Visual Studio Build Tools

La crittografia la fornisce chi ospita la libreria. Il protocollo è in `docs/protocollo.md`.
