# Protocollo BubbleNet

*[Read in English](README.md)*

Come fanno due o più piccoli dispositivi Bluetooth a capire, senza GPS, che i loro proprietari sono davvero nello stesso posto.

BubbleNet nasce nel **2012** da un'idea di Davide Simoncini: le persone vicine formano una "bolla" che esiste solo
finché stanno insieme. Negli appunti di quell'anno c'erano già i quattro stati, il conteggio a passaparola,
l'intervallo che si adatta e le bolle genitore e figlia. Questo repository riprende quelle idee e le trasforma in una
specifica, una libreria C, la logica di conteggio e un simulatore.

> **Sperimentale.** Ha girato solo in simulazione: niente hardware vero, per ora, e nessuna revisione di sicurezza. Tutto può cambiare.

## Cosa c'è

| Cartella | Contenuto |
| --- | --- |
| [`docs/protocollo.md`](docs/protocollo.md) | La specifica in italiano ([inglese](docs/protocol.md)) |
| [`presenza/`](presenza) | La libreria di riconoscimento: un file C99, senza dipendenze, memoria dinamica o virgola mobile |
| [`server/`](server) | La logica di riferimento che conta le persone e fa nascere e morire le bolle |
| [`simulatore/`](simulatore) | Persone e radio simulate su cui gira la libreria C vera, con i risultati ottenuti finora |

## Due segnali

- **Segnale del nucleo**, per le poche persone più vicine a te. Molto tollerante: deve reggere tasche, borse e corpi.
  Lo riconosce solo chi ha la tua chiave di nucleo.
- **Segnale dei luoghi**, per i posti affollati. Più severo e più lento, così risparmia batteria. Un server conta solo
  i dispositivi che si vedono *a vicenda*.

Tutti e due trasmettono token che cambiano ogni 15 minuti, così un estraneo non può seguire nel tempo un dispositivo dal suo token.

## La formula (a) e Trickle

È l'ascolto che consuma la batteria, quindi conta la regola che decide ogni quanto ascoltare (il tempo T). Il simulatore
mette a confronto tre regole:

- **Fissa:** T non cambia mai.
- **Alla Trickle:** T raddoppia finché non cambia niente e torna al minimo appena cambia qualcosa. È solo la regola
  dell'intervallo di Trickle ([RFC 6206](https://www.rfc-editor.org/rfc/rfc6206)). Il momento di trasmissione casuale e
  il contatore che sopprime i messaggi doppi restano fuori, perché qui T decide solo quando ascoltare.
- **Formula (a)**, dagli appunti del 2012: T cresce di un fattore 1/(1 − c) finché non cambia niente e cala di 1/(1 + c)
  quando cambia qualcosa. Crescere e calare per moltiplicazione non è un'idea nuova: il controllo della congestione di
  TCP usa schemi simili. Qui si prova come si comporta nel riconoscere chi è vicino.

**Un locale affollato:** 25 persone entrano in una sala di 12 × 8 metri nell'arco di 20 minuti ed escono dopo 40-80. 20
prove per riga, T minimo di 1 secondo, c = 0,5.

| Regola | T massimo | Batteria (giorni) | Bolla nata dopo (s) | Uscite sbagliate, in tutto su 20 prove | Rapporti all'ora |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fissa | 15 s | 25,1 | 74 | 12 | 93 |
| Alla Trickle | 15 s | 15,1 | 53 | 14 | 133 |
| Formula (a) | 15 s | 20,0 | 58 | 17 | 114 |
| Fissa | 30 s | 36,4 | 98 | 29 | 73 |
| Alla Trickle | 30 s | 19,6 | 58 | 26 | 119 |
| Formula (a) | 30 s | 27,9 | 66 | 37 | 91 |

"Bolla nata dopo" si conta da quando entra la decima persona. Un'uscita sbagliata è quando il server fa uscire qualcuno
che è ancora nella sala.

Che cosa dice la tabella:

- **Con la formula (a) la batteria dura circa il 30-40% in più che con la regola alla Trickle**, in un posto affollato:
  20 giorni contro 15, e 28 contro 20. In mezzo alla gente qualcuno arriva o si muove quasi sempre, quindi la regola
  alla Trickle torna di continuo al minimo, mentre la formula (a) fa solo un passo indietro.
- **Il risparmio ha un prezzo.** Con la formula (a) la bolla nasce 5-8 secondi più tardi e le uscite sbagliate sono un
  po' di più: 17 contro 14, e 37 contro 26.
- **Con T fisso la batteria dura ancora di più**, ma la bolla ci mette molto di più a nascere (74 secondi contro 53-58).
  La formula (a) sta nel mezzo.
- **Per una coppia la regola non conta.** Con il segnale del nucleo le tre regole si riconoscono ugualmente bene
  (nessun incontro mancato su 240, batteria circa 21 giorni). Lì fa la differenza il segnale tollerante.

I limiti di questo confronto:

- **È una simulazione.** Radio, corpi e consumi sono ipotesi: niente è stato misurato su dispositivi veri.
- **La regola alla Trickle è semplificata** e i suoi parametri non sono stati regolati, a parte il T massimo. Con
  un'altra definizione di "è cambiato qualcosa", per esempio ignorando i piccoli movimenti, potrebbe risparmiare di più.
- **C'è un solo locale, una sola folla e un solo modello di batteria** (150 mAh, stimato).

La tabella completa, con gli altri valori di c, è in
[`simulatore/risultati/taratura.md`](simulatore/risultati/taratura.md), e `simulatore/taratura.py` la rifà.

## Per provarlo

Servono Python 3.10 o successivo e un compilatore C (gcc, clang o Visual Studio Build Tools). Non c'è niente da installare.

```
cd simulatore
python -m unittest
python scenari.py
```

`scenari.py` prova una coppia, un locale affollato, una fila di persone, dei passanti e due gruppi che si fondono. I
risultati raccolti finora sono in `simulatore/risultati`.

La logica di conteggio non è un server in funzione: account, gestione delle chiavi e app non fanno parte di questo repository.

## Contribuire

Segnalazioni e critiche sono benvenute, soprattutto su privacy e comportamento radio. Prima di scrivere una pull request
apri una issue: per i contributi di codice servirà un breve accordo, che non è ancora pronto.

## Licenza

[Apache License 2.0](LICENSE). Scritto con l'aiuto di Claude, l'assistente AI di Anthropic.
