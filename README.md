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
