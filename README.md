# WaveShare (NeuroSynth)

So I didn't want to make two separate PCBs, which is why I just put both my Hackclub USB-MIDI and my 2-channel muscle signal (sEMG) prosthetic board on one Waveshare ESP32-S3-Zero. It's way simpler and keeps the cost down.

![NeuroSynth PCB 3D Render (Top)](docs/pcb_3d_render.png)

When you plug it into your PC over USB, it works right away as a 12-key touch piano from C4 to B4, with two slide faders, four mechanical switches, and a rotary knob. If you hit the mode switch, it switches over and reads muscle signals from the 4-pin `BIO_HDR` header instead. At first the analog signal was drifting whenever the board got warm, so I swapped in BAV199 diodes with a basic RC filter and that stopped it from drifting.

## Hardware Views

![NeuroSynth PCB Bottom 3D Render](docs/pcb_bottom_3d.png)

![NeuroSynth Schematic](docs/schematic.png)

![NeuroSynth Routed PCB Layout](docs/pcb_layout.png)

I ran the KiCad 10.0.5 checks on this board and it passes ERC with 0 violations and DRC with 0 errors, 0 warnings, and 0 unconnected items. There are 274 tracks, 14 vias, a B.Cu GND copper pour, and `D5`/`D6` are labeled `BAV199` so everything matches the schematic and the BOM.

## Components of the board

| Component | Qty | Role |
| --- | --- | --- |
| Waveshare ESP32-S3-Zero | 1 | Main MCU running CircuitPython |
| 12-Key Touch Strip | 1 | C4 to B4 keys (`IO1` to `IO12`) |
| Kailh Choc V1 Red Switches | 4 | Octave up/down, sustain, mode, bio-tare |
| Bourns 10k Slide Pots | 2 | MIDI modulation and cutoff |
| Bourns PEC11R Rotary Encoder | 1 | Rotary knob |
| SK6812MINI-E RGB LEDs | 4 | Status LEDs (hand-soldered to save cost) |
| `BIO_HDR` 1x4 Header + BAV199 | 1 | Flexor and grip input (`IO13`, `IO14`) |

The JLCPCB BOM is in `production/bom.csv`. I kept only the tiny SMD parts for assembly and left everything else for hand soldering so it doesn't cost too much when you order it.

## How to run it

Just flash CircuitPython 9.x or 10.x onto the ESP32-S3-Zero, drop `boot.py` and `code.py` onto the `CIRCUITPY` drive, and put `adafruit_midi` and `neopixel` inside `CIRCUITPY/lib/`. Then plug it in and open the [WebMIDI tester](https://partofcosmos-site.github.io/NeuroSynth/tools/neurosynth_verify.html) so you can check all the keys, sliders, switches, and sensor inputs live. That's pretty much it.

## Files

- `NeuroSynth.kicad_sch`, `NeuroSynth.kicad_pcb`, `NeuroSynth.step` (KiCad schematic, PCB, 3D model)
- `boot.py`, `code.py` (CircuitPython firmware)
- `docs/fabrication_guide.pdf` (soldering and build notes)
- `tools/neurosynth_verify.html` (browser WebMIDI tester)

MIT License (`LICENSE`).
