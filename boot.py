"""
MindMove NeuroSynth — CircuitPython USB Boot Configuration
Target: Waveshare ESP32-S3-Zero (CircuitPython 9.x / 10.x)
Enables native USB-MIDI and disables USB-HID to free USB endpoints.
"""

import usb_hid
import usb_midi

usb_hid.disable()
usb_midi.enable()
