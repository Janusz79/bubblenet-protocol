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
