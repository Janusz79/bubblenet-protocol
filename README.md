# BubbleNet protocol

*[Leggi in italiano](README.it.md)*

How two or more small Bluetooth devices can tell, without GPS, that their owners are really in the same place.

BubbleNet started in **2012** as an idea by Davide Simoncini: people who are near each other form a "bubble" that exists
only while they are together. The notes from that year already had the four states, the count passed from device to
device, the adaptive interval and the parent and child bubbles. This repository picks those ideas up again and turns
them into a specification, a C library, the counting logic and a simulator.

> **Experimental.** It has only run in simulation: no real hardware yet, no security review. Anything may change.

## What is here

| Folder | Content |
| --- | --- |
| [`docs/protocol.md`](docs/protocol.md) | The specification, in English ([Italian](docs/protocollo.md)) |
| [`presenza/`](presenza) | The recognition library: one C99 file, no dependencies, no dynamic memory, no floating point |
| [`server/`](server) | The reference logic that counts people and creates and ends bubbles |
| [`simulatore/`](simulatore) | Simulated people and radio running the real C library, with the results so far |

Code comments, names and simulator output are in Italian.

## Two signals

- **Core signal**, for the few people closest to you. Very tolerant: it has to survive pockets, bags and bodies.
  Only people who hold your core key recognise it.
- **Place signal**, for crowded places. Stricter and slower, so it saves battery. A server counts only the devices that
  see *each other*.

Both send tokens that change every 15 minutes, so a stranger cannot follow a device over time by its token.

## Formula (a) and Trickle

Scanning is what drains the battery, so the rule that sets the scan interval T matters. The simulator compares three
rules:

- **Fixed:** T never changes.
- **Trickle-style:** T doubles while nothing changes and drops back to the minimum as soon as something does. This is
  only the interval rule of Trickle ([RFC 6206](https://www.rfc-editor.org/rfc/rfc6206)). Trickle's random transmit time
  and its suppression counter are left out, because here T only decides when to listen.
- **Formula (a)**, from the 2012 notes: T grows by a factor of 1/(1 − c) while nothing changes and shrinks by 1/(1 + c)
  when something does. Multiplicative increase and decrease is not a new idea: TCP congestion control uses related
  schemes. What this repository tests is how it behaves for proximity scanning.

**A crowded venue:** 25 people come into a 12 × 8 m room over 20 minutes and leave after 40 to 80. 20 runs per row,
minimum T of 1 second, c = 0.5.

| Rule | Max T | Battery (days) | Bubble born after (s) | False exits, total of 20 runs | Reports per hour |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed | 15 s | 25.1 | 74 | 12 | 93 |
| Trickle-style | 15 s | 15.1 | 53 | 14 | 133 |
| Formula (a) | 15 s | 20.0 | 58 | 17 | 114 |
| Fixed | 30 s | 36.4 | 98 | 29 | 73 |
| Trickle-style | 30 s | 19.6 | 58 | 26 | 119 |
| Formula (a) | 30 s | 27.9 | 66 | 37 | 91 |

"Bubble born after" counts from the moment the tenth person walks in. A false exit means the server dropped someone
who was still in the room.

What the table says:

- **Formula (a) lasts about 30-40% longer than the Trickle-style rule** in a crowded place: 20 days against 15, and 28
  against 20. In a crowd someone arrives or moves almost all the time, so the Trickle-style rule keeps going back to the
  minimum, while formula (a) only takes one step back.
- **The savings aren't free.** With formula (a) the bubble is born 5 to 8 seconds later, and there are a few more false
  exits: 17 against 14, and 37 against 26.
- **A fixed interval lasts even longer**, but the bubble takes much longer to form (74 s against 53-58). Formula (a)
  sits between the two.
- **For a couple the rule doesn't matter.** With the core signal, the three rules recognise each other just as well
  (no missed encounters out of 240, battery about 21 days). What makes the difference there is the tolerant signal.

Limits of this comparison:

- **It's a simulation.** Radio, bodies and power use are assumptions; nothing has been measured on real devices.
- **The Trickle variant is simplified** and its parameters were not tuned beyond the maximum interval. A different
  definition of "something changed", for example ignoring small movements, could make the Trickle-style rule save more.
- **There is one venue, one crowd size and one battery model** (150 mAh, estimated).

The full table, including other values of c, is in [`simulatore/risultati/taratura.md`](simulatore/risultati/taratura.md)
(in Italian), and `simulatore/taratura.py` reproduces it.

## Try it

You need Python 3.10 or later and a C compiler (gcc, clang or Visual Studio Build Tools). There is nothing to install.

```
cd simulatore
python -m unittest
python scenari.py
```

`scenari.py` runs a couple, a crowded venue, a chain of people, passers-by and two groups that merge. The results
collected so far are in `simulatore/risultati`.

The counting logic is not a running server: accounts, key management and the apps are not part of this repository.

## Contributing

Issues and criticism are welcome, above all on privacy and radio behaviour. Please open an issue before writing a pull
request: code contributions will need a short contributor agreement, which is not ready yet.

## License

[Apache License 2.0](LICENSE). Written with the help of Claude, Anthropic's AI assistant.
