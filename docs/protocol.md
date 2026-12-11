# Presence protocol, version 1

*[Italiano](protocollo.md)*

Experimental. Every number is provisional: they come from simulation, not from measurements on real devices.
It builds on ideas from 2012: the four states, chain counting, formula (a), leaving after N cycles, the parent bubble.

## How it works

Each device sends two separate signals, each with its own keys, timing and rules.

| | Core signal | Place signal |
| --- | --- | --- |
| Purpose | Recognise the people in your core | Count who is there and create the bubble |
| Who recognises it | Only holders of the core key; **not the server** | The server |
| When it is on | Only if the core has at least one person | Always, or off if not needed |
| Power | +8 dBm | 0 dBm |
| To accept a neighbour | One beacon, at -90 dBm or above | Two scans, at -88 dBm or above |
| To stay | Any signal | -94 dBm or above |
| To leave | 3 empty scans **and** 90 seconds | 3 empty scans **and** 20 seconds |
| Scan interval (T) | Trickle, 1 to 15 seconds | Formula (a) with c = 0.5, 1 to 15 seconds |

1. Each beacon is sent about four times per second and costs little.
2. Every T seconds the device scans for 300 ms, slightly longer than the gap between two beacons. Scanning is what drains
   the battery, so the rule for T decides **how often to scan**.
3. In the core one beacon is enough, because a 64-bit token does not match by chance. At the first silence the device
   goes back to scanning every second before giving up.
4. In places the device sends the server, through the phone, a signed report of who it sees. The server keeps only pairs
   that see **each other** and counts the connected group.

### The four states (place signal)

| State | 2012 notes | Version 1 |
| --- | --- | --- |
| A, search | Passes the list of IDs around | Scans and sends beacons |
| B, alignment | First check of the list | Someone arrived or left: 3 seconds to collect observations |
| C, confirmation | The list must return to whoever started it | Report sent, waiting for the server |
| D, bubble | Sends the bubble ID | Sends a bubble label that changes over time, and the head count |

In 2012, B and C checked the list over the air. The server now does that check, so the two states have a smaller job.

### Formula (a)

`T = T / (1 - c)` if nothing changes, `T = T / (1 + c)` otherwise, between a minimum and a maximum. "Changes" means that
during the scan a neighbour appeared, was confirmed or disappeared.

### Messages

| Message | Content | Bytes |
| --- | --- | --- |
| Place beacon | version, signal and state 1, token 8, bubble label 4, head count 1 | 14 |
| Core beacon | version and signal 1, token 8 | 9 |
| Report | header 19 (token, time, sequence number), 10 per neighbour (token, signal, age), signature 64 | 83 + 10 per neighbour |
| Verdict | version 1, in or out 1, label 4, head count 1 | 7 |

The token is `HMAC-SHA256(signal key, label + period)` truncated to 8 bytes, and changes every 15 minutes. The label is
`bubblenet-luogo1` or `bubblenet-nucleo`; the period is a 4-byte little-endian integer. The exact byte layout is in
[`bubblenet.h`](../presenza/include/bubblenet.h).

### Server rules

| Rule | Value |
| --- | --- |
| Threshold | 10 connected people |
| Confirmation: how long the group must hold before the bubble is born | 60 seconds |
| Tolerance: how long it survives below the threshold | 10 minutes |
| Merge: the larger bubble becomes the parent | at least 3 pairs across the two for 60 seconds |

When the bubble dies the server destroys its key. If a group splits, the bubble follows the larger part.

## What the simulations say

Radio, bodies and power use are **assumptions**: the results compare choices, they do not promise performance.

- **Couple.** With 30 dB absorbed by pockets and bodies, at 2 metres, the single signal of version 0 was interrupted
  346 times over 240 expected recognitions; the new one 2 times. At 36 dB it goes from 358 to 14, and from 37 missed
  encounters to 0.
- **Cost.** From about 22 to 20 days on the same battery with the core signal alone. With both signals on in a crowded
  place, about 11 days.
- **Bluetooth long range (125 kbps).** Same benefit as +8 dBm but uses more power (16 days). Together they hold even
  better, at 10 days. Not needed for now.
- **The signal makes the difference, not Trickle.** With the tolerant signal, Trickle and formula (a) recognise the
  other person equally fast.
- **Crowded place.** With formula (a) the battery lasts about 20 days, with Trickle 15, because it does not restart from
  the minimum at every arrival. The value of c matters little.
- **Passers-by.** With 10 seconds of confirmation a false bubble was born in 20 runs out of 100; with 60 seconds, in 1.
- **Too far.** With little absorption the couple already recognise each other at about 30 metres, and take one or two
  minutes to notice they have parted. How near an "encounter" must be will be settled after real measurements.
- **The two devices do not notice together.** In slow cases tens of seconds pass between one and the other.

Full tables in `simulatore/risultati/` (in Italian).

## What is missing

- A real signature: the simulator uses HMAC-SHA512 in place of Ed25519, with the same length.
- Authenticated verdicts: today the device trusts the phone that carries them.
- A defence against relaying signals elsewhere in real time.
- Removal from the core: whoever holds a person's core key recognises them until that person changes it.
- Changing the Bluetooth address together with the token, with a different address per signal: otherwise they can be linked.
- Walls between neighbouring venues.
- A test on Zephyr's Bluetooth stack, possible without boards through its simulator (BabbleSim).
