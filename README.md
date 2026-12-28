# WaveShare (NeuroSynth)

I didn't want to make two separate PCBs, so I just put both my Hackclub USB-MIDI synth and my 2-channel muscle signal (sEMG) prosthetic board on one Waveshare ESP32-S3-Zero. It's way simpler and keeps the cost down.

![NeuroSynth PCB 3D Render](docs/pcb_3d_render.png)

If you plug it into a PC over USB, it works as a 12-key touch piano from C4 to B4, with two slide faders, four mechanical switches, and a rotary knob. If you hit the mode switch, it reads muscle signals from the 4-pin `BIO_HDR` header instead. At first the analog signal was drifting when the board got warm, so I changed to BAV199 diodes with a basic RC filter and it stopped drifting.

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

The JLCPCB BOM is in `production/bom.csv`. I kept only the tiny SMD parts for assembly and left everything else for hand soldering so it doesn't cost too much.

## How to run it

Flash CircuitPython 9.x or 10.x on the ESP32-S3-Zero, put `boot.py` and `code.py` on `CIRCUITPY`, and put `adafruit_midi` and `neopixel` in `CIRCUITPY/lib/`. Then plug it in and open the [WebMIDI tester](https://partofcosmos-site.github.io/NeuroSynth/tools/neurosynth_verify.html) to check all the keys, sliders, switches, and sensor inputs. That's it.

## Files

- `NeuroSynth.kicad_sch`, `NeuroSynth.kicad_pcb`, `NeuroSynth.step` (KiCad schematic, PCB, 3D model)
- `boot.py`, `code.py` (CircuitPython firmware)
- `docs/fabrication_guide.pdf` (soldering and build notes)
- `tools/neurosynth_verify.html` (browser WebMIDI tester)

MIT License (`LICENSE`).
