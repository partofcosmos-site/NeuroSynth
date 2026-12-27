"""
PROJECT: MindMove NeuroSynth — Unified Dual-Competition Embedded Firmware
TARGET SILICON: Waveshare ESP32-S3-Zero (CircuitPython 9.x / 10.x)
LEAD ARCHITECT: Debanjan Biswas
MISSIONS:
  1. Hack Club Half-Life (Week 3: Music Week) — 12-Key Chromatic Touch + Choc + EC11 + Sliders MIDI Synth
  2. NYAS BrainTech Challenge — <250ms Dual-Channel sEMG Intent-Gating & Prosthetic Calibration Engine
PHYSICS ENGINE:
  Clinical DC Precision Tare & Asymmetric Deadband-Gated Schottky Leakage Cancellation
  Nullifies BAT54S reverse-leakage thermal drift (ΔV_leak ≈ 6mV..60mV) at 200 Hz with zero droop.
"""

import time
import math
import board
import touchio
import analogio
import rotaryio
import keypad
import neopixel
import usb_midi
import adafruit_midi
from adafruit_midi.note_on import NoteOn
from adafruit_midi.note_off import NoteOff
from adafruit_midi.control_change import ControlChange

# ============================================================================
# 1. HARDWARE PINOUT ALLOCATION (MATCHING KICAD 10 SCHEMATIC: NeuroSynth.kicad_sch)
# ============================================================================

# 12-Key Chromatic Capacitive Touch Piano Array (Hardware TOUCH1 .. TOUCH12)
TOUCH_PINS = (
    board.IO1,   # Key 0:  C4  (TOUCH1)
    board.IO2,   # Key 1:  C#4 (TOUCH2)
    board.IO3,   # Key 2:  D4  (TOUCH3)
    board.IO4,   # Key 3:  D#4 (TOUCH4)
    board.IO5,   # Key 4:  E4  (TOUCH5)
    board.IO6,   # Key 5:  F4  (TOUCH6)
    board.IO7,   # Key 6:  F#4 (TOUCH7)
    board.IO8,   # Key 7:  G4  (TOUCH8)
    board.IO9,   # Key 8:  G#4 (TOUCH9)
    board.IO10,  # Key 9:  A4  (TOUCH10)
    board.IO11,  # Key 10: A#4 (TOUCH11)
    board.IO12,  # Key 11: B4  (TOUCH12)
)

# Dual-Channel sEMG Bio-Instrumentation Inputs (J2 BIO_HDR -> BAT54S + RC Filter)
PIN_BIO_CH1 = board.IO13   # Agonist Flexor sEMG
PIN_BIO_CH2 = board.IO14   # Antagonist sEMG / Grip FSR

# Dual Bourns PTA1543 10k Slide Potentiometers (RV1 / RV2)
PIN_FADER_1 = board.IO15   # RV1: Modulation / CC1
PIN_FADER_2 = board.IO16   # RV2: Filter Cutoff / CC74

# 4x Kailh Choc V1 Mechanical Switches (SW1..SW4) + 1x EC11 Pushbutton (ENC_SW)
SWITCH_PINS = (
    board.IO17,  # SW1: Octave Down
    board.IO18,  # SW2: Octave Up (Tap) / Instant Precision Bio-Tare (in Neuro Mode)
    board.IO38,  # SW3: Sustain Hold / Prosthetic Grip Lock
    board.IO39,  # SW4: Mode Toggle (Standard MIDI Synth <-> Neuro-Prosthetic sEMG Gate)
    board.IO41,  # ENC_SW: Rotary Encoder Pushbutton (Reset Transpose / Panic)
)

# EC11 Full-Cycle Rotary Encoder on GPIO43 (TX) & GPIO44 (RX) with Split-T Isolation
PIN_ENC_A = board.TX       # GPIO43 (U0TXD)
PIN_ENC_B = board.RX       # GPIO44 (U0RXD)

# Addressable RGB LEDs (4x SK6812 MINI-E on PCB)
PIN_NEOPIXEL = board.IO21
NUM_PIXELS = 4

# Timing & Control Constants
LOOP_PERIOD_S = 0.005                 # 200 Hz deterministic loop (5.0 ms)
NEOPIXEL_INTERVAL_NS = 33_333_333     # ~30 Hz LED telemetry refresh
COCONTRACT_REFRACTORY_NS = 350_000_000  # 350 ms non-blocking refractory window
FADER_HYSTERESIS_LSB = 2              # 2-LSB deadband for 7-bit MIDI CC stability


# ============================================================================
# 2. CLINICAL DC PRECISION TARE & SCHOTTKY DRIFT CANCELLATION ENGINE
# ============================================================================

class ClinicalBioChannel:
    """
    Encapsulates an analog bio-instrumentation / slider channel with:
      1. 8x Hardware Oversampling (+9.03 dB SNR improvement, +1.5 effective bits)
      2. Non-Blocking Welford Variance-Validated Auto-Zero Tare Calibration
      3. Fast Signal Envelope EMA (alpha_fast = 0.35, tau = 11.6 ms, fc = 13.7 Hz)
      4. Asymmetric Deadband-Gated Thermal Drift Tracker (beta_down = 0.02, beta_up = 0.0008)
    """

    def __init__(self, adc_pin, alpha_fast=0.35, beta_down=0.020, beta_up_drift=0.0008):
        self.adc = analogio.AnalogIn(adc_pin)
        self.alpha_fast = alpha_fast
        self.beta_down = beta_down
        self.beta_up_drift = beta_up_drift

        # State variables in 16-bit normalized counts (0.0 .. 65535.0)
        self.e_fast = float(self.read_oversampled_8x())
        self.b_slow = self.e_fast
        self.sigma_noise = 45.0        # Default RMS noise floor (~2.1 mV)
        self.gamma_gate = 180.0        # Activity freeze threshold (4.0 * sigma_noise)
        self.gamma_deadzone = 115.0    # Zero-clamp deadzone (2.5 * sigma_noise)
        self.mvc_span = 42000.0        # Calibrated Maximum Voluntary Contraction span
        self.s_clean = 0.0             # Net drift-canceled signal counts
        self.norm_output = 0.0         # Normalized [0.0 .. 1.0] activation

        # Non-blocking Welford tare state
        self.taring = False
        self._tare_attempt = 0
        self._tare_max_attempts = 3
        self._tare_target_samples = 100
        self._tare_max_sigma = 350.0
        self._tare_count = 0
        self._tare_mean = 0.0
        self._tare_m2 = 0.0

    def read_oversampled_8x(self):
        """Performs 8x rapid SAR ADC reads and bit-shifts by 3 to average."""
        acc = (
            self.adc.value + self.adc.value + self.adc.value + self.adc.value +
            self.adc.value + self.adc.value + self.adc.value + self.adc.value
        )
        return acc >> 3

    def start_tare(self, num_samples=100, max_allowed_sigma=350.0):
        """Begins a non-blocking Welford tare window (100 ticks @ 200 Hz = 500 ms)."""
        self.taring = True
        self._tare_attempt = 0
        self._tare_target_samples = max(2, num_samples)
        self._tare_max_sigma = max_allowed_sigma
        self._tare_count = 0
        self._tare_mean = 0.0
        self._tare_m2 = 0.0

    def _step_tare(self, x_raw):
        """Advances the non-blocking Welford tare by one sample."""
        self._tare_count += 1
        delta = x_raw - self._tare_mean
        self._tare_mean += delta / self._tare_count
        delta2 = x_raw - self._tare_mean
        self._tare_m2 += delta * delta2

        if self._tare_count < self._tare_target_samples:
            return

        variance = self._tare_m2 / (self._tare_count - 1)
        sigma = math.sqrt(variance)

        if sigma <= self._tare_max_sigma:
            self.b_slow = self._tare_mean
            self.e_fast = self._tare_mean
            self.sigma_noise = max(25.0, sigma)
            self.gamma_gate = max(180.0, 4.0 * self.sigma_noise)
            self.gamma_deadzone = max(110.0, 2.5 * self.sigma_noise)
            self.taring = False
            return

        self._tare_attempt += 1
        if self._tare_attempt < self._tare_max_attempts:
            self._tare_count = 0
            self._tare_mean = 0.0
            self._tare_m2 = 0.0
        else:
            # Fallback if ambient noise stays elevated: lock mean with conservative gates
            self.b_slow = self._tare_mean
            self.e_fast = self._tare_mean
            self.gamma_gate = 260.0
            self.gamma_deadzone = 160.0
            self.taring = False

    def update(self, drift_cancellation_enabled=True):
        """
        Executes one deterministic 200 Hz (5.0 ms) DSP step.
        When drift_cancellation_enabled=True (Neuro sEMG/FSR Mode), cancels BAT54S thermal
        leakage while freezing baseline adaptation during active muscle contractions.
        """
        x_raw = float(self.read_oversampled_8x())

        if self.taring:
            self._step_tare(x_raw)
            self.s_clean = 0.0
            self.norm_output = 0.0
            return 0.0

        # Stage 1: Fast Envelope Low-Pass EMA (fc ≈ 13.7 Hz, tau ≈ 11.6 ms)
        self.e_fast = (self.alpha_fast * x_raw) + ((1.0 - self.alpha_fast) * self.e_fast)

        if not drift_cancellation_enabled:
            # Standard Musical Slider Mode (RV1 / RV2): Absolute position [0.0 .. 1.0]
            self.s_clean = self.e_fast
            self.norm_output = min(1.0, max(0.0, self.e_fast / 65535.0))
            return self.norm_output

        # Stage 2: Compute instantaneous deviation from slow thermal baseline
        delta_e = self.e_fast - self.b_slow

        # Stage 3: Asymmetric Deadband-Gated Thermal Drift Update
        if delta_e < 0.0:
            self.b_slow += self.beta_down * delta_e
        elif delta_e <= self.gamma_gate:
            self.b_slow += self.beta_up_drift * delta_e
        else:
            # Voluntary muscle contraction (delta_e > gamma_gate): FREEZE baseline
            pass

        # Stage 4: Subtract dynamic baseline and resting noise deadzone
        net = (self.e_fast - self.b_slow) - self.gamma_deadzone
        self.s_clean = net if net > 0.0 else 0.0

        # Normalize to [0.0 .. 1.0] against calibrated Maximum Voluntary Contraction (MVC) span
        norm = self.s_clean / self.mvc_span
        self.norm_output = 1.0 if norm > 1.0 else norm
        return self.norm_output


class _NullMIDI:
    """Fallback no-op MIDI sink when USB-MIDI is unavailable."""
    def send(self, _msg):
        pass


# ============================================================================
# 3. PERIPHERAL INITIALIZATION
# ============================================================================

if len(usb_midi.ports) >= 2:
    midi = adafruit_midi.MIDI(midi_out=usb_midi.ports[1], out_channel=0)
else:
    print("WARNING: USB-MIDI port unavailable. Ensure boot.py enables usb_midi.")
    midi = _NullMIDI()

# Dedicated Bio-Instrumentation (IO13/IO14) & Slide Potentiometer (IO15/IO16) Channels
bio_ch1 = ClinicalBioChannel(PIN_BIO_CH1)
bio_ch2 = ClinicalBioChannel(PIN_BIO_CH2)
fader_ch1 = ClinicalBioChannel(PIN_FADER_1)
fader_ch2 = ClinicalBioChannel(PIN_FADER_2)

switches = keypad.Keys(SWITCH_PINS, value_when_pressed=False, pull=True)
encoder = rotaryio.IncrementalEncoder(PIN_ENC_A, PIN_ENC_B)
pixels = neopixel.NeoPixel(PIN_NEOPIXEL, NUM_PIXELS, brightness=0.35, auto_write=False)

# Initialize 12 Hardware Capacitive Touch Channels with float EMA baselines
touch_keys = []
touch_baselines = []
touch_states = [False] * 12

for pin in TOUCH_PINS:
    tp = touchio.TouchIn(pin)
    touch_keys.append(tp)
    acc = 0.0
    for _ in range(8):
        acc += float(tp.raw_value)
        time.sleep(0.002)
    touch_baselines.append(acc / 8.0)

# Kick off non-blocking initial bio-tare at boot
bio_ch1.start_tare()
bio_ch2.start_tare()

# ============================================================================
# 4. RUNTIME STATE & HELPERS
# ============================================================================

neuro_mode_active = False     # False = Standard Slider MIDI; True = sEMG Intent-Gated Mode
sustain_locked = False
base_midi_octave = 4          # C4 = MIDI Note 60
semitone_transpose = 0
last_enc_pos = encoder.position

last_cc1_val = -1
last_cc74_val = -1
active_midi_notes = [None] * 12
semg_cocontract_thresh = 0.72
cocontract_refractory_until_ns = 0
last_pixel_update_ns = 0


def set_sustain_locked(enabled):
    """Toggles sustain/grip-lock and releases any sustained notes no longer touched."""
    global sustain_locked
    sustain_locked = enabled
    midi.send(ControlChange(64, 127 if sustain_locked else 0))
    if not sustain_locked:
        for idx in range(12):
            if active_midi_notes[idx] is not None and not touch_states[idx]:
                midi.send(NoteOff(active_midi_notes[idx], 0))
                active_midi_notes[idx] = None


def should_send_cc(new_val, last_val):
    """Applies hysteresis/deadzone while allowing exact 0 and 127 endpoint snaps."""
    if last_val < 0:
        return True
    if new_val != last_val and (new_val == 0 or new_val == 127):
        return True
    return abs(new_val - last_val) >= FADER_HYSTERESIS_LSB


def update_neopixel_telemetry(norm_ch1, is_taring):
    """Drives D1-D4 SK6812 NeoPixels with real-time mode, tare, and envelope feedback."""
    if is_taring:
        pixels.fill((220, 150, 0))
        pixels.show()
        return

    # Pixel 0 (Above SW1): Octave Indicator (Blue -> Cyan -> Green)
    oct_color = max(0, min(255, (base_midi_octave - 2) * 50))
    pixels[0] = (0, oct_color, 255 - oct_color)

    # Pixel 1 (Above SW2): Proportional Agonist sEMG / RV1 Intensity Bar (Green -> Red)
    g1 = max(0, min(255, int(norm_ch1 * 255)))
    pixels[1] = (g1, 255 - g1, 20)

    # Pixel 2 (Above SW3): Sustain / Prosthetic Grip Lock Status
    pixels[2] = (255, 180, 0) if sustain_locked else (0, 30, 80)

    # Pixel 3 (Above SW4): Operating Mode (Cyan = Standard Synth, Magenta = Neuro-sEMG)
    pixels[3] = (220, 0, 255) if neuro_mode_active else (0, 220, 180)
    pixels.show()


# ============================================================================
# 5. DETERMINISTIC 200 HZ (5.0 MS) REAL-TIME EXECUTION LOOP
# ============================================================================

while True:
    loop_start_ns = time.monotonic_ns()

    # --- STEP A: 8x Oversampled ADC Acquisition & Non-Blocking Drift/Tare DSP ---
    norm_bio1 = bio_ch1.update(drift_cancellation_enabled=True)
    norm_bio2 = bio_ch2.update(drift_cancellation_enabled=True)
    norm_fader1 = fader_ch1.update(drift_cancellation_enabled=False)
    norm_fader2 = fader_ch2.update(drift_cancellation_enabled=False)

    active_ch1 = norm_bio1 if neuro_mode_active else norm_fader1
    active_ch2 = norm_bio2 if neuro_mode_active else norm_fader2

    if neuro_mode_active and not (bio_ch1.taring or bio_ch2.taring):
        # Non-blocking co-contraction detection with monotonic refractory window
        if (
            norm_bio1 > semg_cocontract_thresh
            and norm_bio2 > semg_cocontract_thresh
            and loop_start_ns >= cocontract_refractory_until_ns
        ):
            set_sustain_locked(not sustain_locked)
            cocontract_refractory_until_ns = loop_start_ns + COCONTRACT_REFRACTORY_NS

    # Convert active analog channels to 7-bit MIDI Control Change with hysteresis
    cc1_val = max(0, min(127, int(active_ch1 * 127.0 + 0.5)))
    cc74_val = max(0, min(127, int(active_ch2 * 127.0 + 0.5)))

    if should_send_cc(cc1_val, last_cc1_val):
        cc_num = 11 if neuro_mode_active else 1
        midi.send(ControlChange(cc_num, cc1_val))
        last_cc1_val = cc1_val

    if should_send_cc(cc74_val, last_cc74_val):
        midi.send(ControlChange(74, cc74_val))
        last_cc74_val = cc74_val

    # --- STEP B: Drain All Switch Events & Poll EC11 Encoder ---
    while True:
        event = switches.events.get()
        if event is None:
            break
        if not event.pressed:
            continue
        sw_id = event.key_number
        if sw_id == 0:    # SW1: Octave Down
            base_midi_octave = max(1, base_midi_octave - 1)
        elif sw_id == 1:  # SW2: Octave Up (or Non-Blocking Bio-Tare in Neuro Mode)
            if neuro_mode_active:
                bio_ch1.start_tare()
                bio_ch2.start_tare()
            else:
                base_midi_octave = min(7, base_midi_octave + 1)
        elif sw_id == 2:  # SW3: Sustain / Prosthetic Grip Lock
            set_sustain_locked(not sustain_locked)
        elif sw_id == 3:  # SW4: Toggle Standard MIDI vs. Neuro-Prosthetic Intent Mode
            neuro_mode_active = not neuro_mode_active
            last_cc1_val = -1
            last_cc74_val = -1
            if neuro_mode_active:
                bio_ch1.start_tare()
                bio_ch2.start_tare()
        elif sw_id == 4:  # ENC_SW: Reset Semitone Transpose & All Notes Off
            semitone_transpose = 0
            set_sustain_locked(False)
            for idx in range(12):
                if active_midi_notes[idx] is not None:
                    midi.send(NoteOff(active_midi_notes[idx], 0))
                    active_midi_notes[idx] = None

    enc_pos = encoder.position
    if enc_pos != last_enc_pos:
        delta = enc_pos - last_enc_pos
        semitone_transpose = max(-12, min(12, semitone_transpose + delta))
        last_enc_pos = enc_pos

    # --- STEP C: 12-Key Chromatic Capacitive Touch Scan (Float EMA C0 Tracking) ---
    dynamic_velocity = max(35, min(127, int(norm_bio1 * 127.0))) if neuro_mode_active else 100
    intent_gate_open = (not neuro_mode_active) or (norm_bio1 >= 0.08)

    for i in range(12):
        raw_touch = float(touch_keys[i].raw_value)
        base_c0 = touch_baselines[i]

        if not touch_states[i]:
            # Float EMA tracks subtle environmental humidity/temperature C0 drift
            touch_baselines[i] = (0.998 * base_c0) + (0.002 * raw_touch)
            thresh_on = base_c0 * 1.18
            if (raw_touch > thresh_on) and intent_gate_open:
                touch_states[i] = True
                # Release any prior sustained note on this key before re-triggering
                if active_midi_notes[i] is not None:
                    midi.send(NoteOff(active_midi_notes[i], 0))
                note_num = max(0, min(127, (base_midi_octave + 1) * 12 + i + semitone_transpose))
                active_midi_notes[i] = note_num
                midi.send(NoteOn(note_num, dynamic_velocity))
        else:
            thresh_off = base_c0 * 1.10
            if raw_touch < thresh_off:
                touch_states[i] = False
                if active_midi_notes[i] is not None and not sustain_locked:
                    midi.send(NoteOff(active_midi_notes[i], 0))
                    active_midi_notes[i] = None

    # --- STEP D: Throttled (~30 Hz) NeoPixel Telemetry & Strict 5.0 ms Frame Pacing ---
    if (loop_start_ns - last_pixel_update_ns) >= NEOPIXEL_INTERVAL_NS:
        update_neopixel_telemetry(active_ch1, bio_ch1.taring or bio_ch2.taring)
        last_pixel_update_ns = loop_start_ns

    elapsed_s = (time.monotonic_ns() - loop_start_ns) / 1_000_000_000.0
    if elapsed_s < LOOP_PERIOD_S:
        time.sleep(LOOP_PERIOD_S - elapsed_s)
