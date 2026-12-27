# WaveShare (NeuroSynth)

USB-MIDI synth and 2-channel sEMG controller built on a Waveshare ESP32-S3-Zero running CircuitPython.

![NeuroSynth PCB 3D Render](docs/pcb_3d_render.png)

## Hardware

- **MCU:** Waveshare ESP32-S3-Zero (ESP32-S3FH4R2, 4 MB Flash, 2 MB PSRAM)
- **Touch Keyboard:** 12 capacitive keys on `IO1`?`IO12` (`TOUCH1`?`TOUCH12`, C4?B4)
- **sEMG Front-End (`J2 BIO_HDR`):**
  - `IO13`: agonist flexor input
  - `IO14`: antagonist / grip FSR input
  - Input conditioning: 15.92 Hz RC anti-aliasing filter (10 k? + 1 ?F X7R) with BAV199 low-leakage clamp diodes (<5 nA)
- **Controls:**
  - Two Bourns PTA1543 10 k? slide potentiometers (`IO15` CC1 Modulation, `IO16` CC74 Filter Cutoff)
  - Four Kailh Choc V1 Red switches (`IO17` Octave Down, `IO18` Octave Up / Bio-Tare, `IO38` Sustain / Grip Lock, `IO39` MIDI / Neuro mode)
  - Bourns PEC11R rotary encoder with RC debounce (10 nF + 470 ? / 150 ?)
  - Four reverse-mount SK6812MINI-E RGB status LEDs

## Repository Layout

- `NeuroSynth.kicad_sch`, `NeuroSynth.kicad_pcb`, `NeuroSynth.kicad_pro`, `NeuroSynth.step` ? KiCad 10 schematic (0 ERC errors/warnings), PCB layout, and 3D STEP model
- `production/bom.csv` ? JLCPCB Economic SMT BOM (0603 passives and BAV199 assembled; LEDs, switches, faders, encoder, and MCU marked DNP for hand soldering)
- `docs/fabrication_guide.pdf` ? assembly and soldering notes
- `boot.py`, `code.py` ? CircuitPython 9.x/10.x USB-MIDI and sEMG firmware
- `tools/neurosynth_verify.html` ? WebMIDI test page for keys, faders, switches, and sEMG triggers

## Setup

1. Flash CircuitPython 9.x or 10.x onto the Waveshare ESP32-S3-Zero.
2. Copy `boot.py` and `code.py` to `CIRCUITPY` and install `adafruit_midi` and `neopixel` in `CIRCUITPY/lib/`.
3. Connect over USB and open `tools/neurosynth_verify.html` in a WebMIDI-capable browser.

## License

MIT (`LICENSE`)
