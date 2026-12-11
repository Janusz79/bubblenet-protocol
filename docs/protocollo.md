# Protocollo di presenza, versione 1

*[English](protocol.md)*

Sperimentale. Tutti i valori numerici sono provvisori: vengono da simulazioni, non da misure su dispositivi veri.
Riprende idee del 2012: i quattro stati, il conteggio a catena, la formula (a), l'uscita dopo N cicli, la bolla genitore.

## Come funziona

Ogni dispositivo emette due segnali separati, con chiavi, tempi e regole proprie.

| | Segnale del nucleo | Segnale dei luoghi |
| --- | --- | --- |
| A cosa serve | Riconoscere le persone del proprio nucleo | Contare chi c'è e far nascere la bolla |
| Chi lo riconosce | Solo chi ha ricevuto la chiave di nucleo; **il server no** | Il server |
| Quando è acceso | Solo se c'è almeno una persona nel nucleo | Sempre, o spento se non serve |
| Potenza | +8 dBm | 0 dBm |
| Per credere a un vicino | Un annuncio, da -90 dBm in su | Due ascolti, da -88 dBm in su |
| Per restare | Qualsiasi segnale | Da -94 dBm in su |
| Per uscire | 3 ascolti a vuoto **e** 90 secondi | 3 ascolti a vuoto **e** 20 secondi |
| Ogni quanto si ascolta (T) | Trickle, da 1 a 15 secondi | Formula (a) con c = 0,5, da 1 a 15 secondi |

1. Ogni annuncio parte circa quattro volte al secondo e costa poco.
2. Ogni T secondi il dispositivo ascolta per 300 ms, un po' più del tempo tra due annunci. È l'ascolto che consuma la
   batteria, quindi la regola di T decide **ogni quanto si ascolta**.
3. Nel nucleo basta un annuncio, perché un token che combacia su 64 bit non è un caso. Al primo silenzio si torna ad
   ascoltare ogni secondo, prima di arrendersi.
4. Nei luoghi il dispositivo manda al server, tramite il telefono, un rapporto firmato con chi vede. Il server tiene solo
   le coppie che si vedono **a vicenda** e conta il gruppo collegato.

### I quattro stati (segnale dei luoghi)

| Stato | Appunti 2012 | Versione 1 |
| --- | --- | --- |
| A, ricerca | Fa girare la lista di ID | Ascolta e annuncia |
| B, allineamento | Prima verifica della lista | È arrivato o andato via qualcuno: 3 secondi per raccogliere osservazioni |
| C, conferma | La lista deve tornare a chi l'ha avviata | Rapporto inviato, si aspetta il server |
| D, bolla | Trasmette l'ID della bolla | Trasmette un'etichetta della bolla che cambia nel tempo, e quanti sono |

Nel 2012 B e C servivano a controllare la lista nell'aria. Ora la verifica la fa il server, quindi i due stati
hanno un compito più piccolo.

### La formula (a)

Dagli appunti: `T = T / (1 - c)` se non cambia niente, `T = T / (1 + c)` altrimenti, con un minimo e un massimo.
Negli appunti si confrontavano i contatori degli ultimi due pacchetti ricevuti. Qui non ci sono più liste con un
contatore, quindi "cambia" significa che in quell'ascolto è comparso, è stato confermato o è sparito un vicino.

### I messaggi

| Messaggio | Contenuto | Byte |
| --- | --- | --- |
| Annuncio dei luoghi | versione, segnale e stato 1, token 8, etichetta della bolla 4, presenti 1 | 14 |
| Annuncio del nucleo | versione e segnale 1, token 8 | 9 |
| Rapporto | intestazione 19 (token, ora, numero progressivo), 10 per vicino (token, segnale, età), firma 64 | 83 + 10 per vicino |
| Verdetto | versione 1, dentro o fuori 1, etichetta 4, presenti 1 | 7 |

Il token è `HMAC-SHA256(chiave del segnale, etichetta + periodo)` troncato a 8 byte, e cambia ogni 15 minuti.
L'etichetta è `bubblenet-luogo1` o `bubblenet-nucleo`; il periodo è un intero di 4 byte, little-endian.

### Le regole del server

| Regola | Valore |
| --- | --- |
| Soglia | 10 persone collegate |
| Conferma: quanto deve reggere il gruppo prima che nasca la bolla | 60 secondi |
| Tolleranza: quanto resta viva sotto soglia | 10 minuti |
| Fusione: la più grande diventa genitore | almeno 3 coppie a cavallo per 60 secondi |

Alla morte della bolla il server distrugge la sua chiave. Se un gruppo si divide, la bolla segue la parte più numerosa.

## Cosa hanno detto le prove

Radio, corpi e consumi sono **ipotesi**: i risultati servono a confrontare le scelte, non a promettere prestazioni.

- **Coppia.** Con 30 dB assorbiti da tasche e corpi, a 2 metri, il segnale unico della versione 0 si interrompeva
  346 volte in 240 riconoscimenti attesi. Il nuovo 2 volte. Con 36 dB si passa da 358 a 14, e da 37 incontri mancati a 0.
- **Quanto costa.** Da circa 22 a 20 giorni sulla stessa batteria, con il solo segnale del nucleo. Con entrambi i segnali accesi in un
  locale, circa 11 giorni.
- **Lunga portata del Bluetooth (125 kbps).** Dà lo stesso vantaggio di +8 dBm ma consuma di più (16 giorni). Insieme
  reggono ancora meglio, a 10 giorni. Per ora non serve.
- **Il merito è del segnale, non di Trickle.** Con il segnale tollerante, Trickle e la formula (a) riconoscono l'altro
  con la stessa prontezza. Il vantaggio misurato nella versione 0 non c'è più.
- **Locale affollato.** La formula (a) fa durare la batteria circa 20 giorni, Trickle 15, perché non riparte dal minimo
  a ogni nuovo arrivo. Il valore di c conta poco.
- **Passanti.** Con 10 secondi di conferma nasceva una bolla sbagliata in 20 prove su 100. Con 60 secondi, in 1 su 100.
- **Troppo lontano.** Con poco assorbimento la coppia si riconosce già a circa 30 metri, e capisce di essersi separata
  dopo uno o due minuti. Quanto debba essere vicino un "incontro" va deciso dopo le misure vere.
- **I due dispositivi non si accorgono insieme.** Nei casi lenti passano decine di secondi tra l'uno e l'altro.

Tabelle complete in `simulatore/risultati/`.

## Cosa manca

- Firma vera: nel simulatore è un HMAC-SHA512 al posto di Ed25519, con la stessa lunghezza.
- Verdetti autenticati: oggi il dispositivo si fida del telefono che glieli porta.
- Difesa da chi ritrasmette i segnali altrove in tempo reale.
- Revoca dal nucleo: chi ha la chiave di nucleo di una persona la riconosce finché quella non la cambia.
- Cambio dell'indirizzo Bluetooth insieme al token, con un indirizzo diverso per ogni segnale: altrimenti si possono collegare.
- Muri tra locali vicini.
- Una prova sullo stack Bluetooth di Zephyr, che si può fare ancora senza schede con il suo simulatore (BabbleSim).
