#!/usr/bin/env python3
"""Generate the go-alert chime: one soft bell note left to ring out, after Tesla's green light chime.

One note with a long tail, so it cannot be taken for engage/disengage (short single beeps) or the
two-note alka chimes. C6 with its octave on top: the octave is what the device speaker carries
best and it dies first, which is what makes this a ding rather than a beep. Synthesised, not
sampled - nothing here is Tesla's audio.
"""
import os
import wave

import numpy as np

SR = 48000
C6 = 1046.502


def chime(seconds=0.8, level=0.6):  # every other sound is full scale; this one is a nudge
  t = np.arange(int(SR * seconds)) / SR
  signal = np.sin(2 * np.pi * C6 * t) * np.exp(-t / 0.2) + 0.35 * np.sin(2 * np.pi * 2 * C6 * t) * np.exp(-t / 0.08)
  edge = int(SR * 0.004)  # no click going in or out
  signal[:edge] *= np.linspace(0, 1, edge) ** 2
  signal[-edge:] *= np.linspace(1, 0, edge)
  return level * signal / np.abs(signal).max()


if __name__ == "__main__":
  # soundd asserts mono, 16-bit, 48 kHz on load
  with wave.open(os.path.join(os.path.dirname(__file__), "go_alert.wav"), "w") as f:
    f.setnchannels(1)
    f.setsampwidth(2)
    f.setframerate(SR)
    f.writeframes((chime() * (2**15 - 1)).astype(np.int16).tobytes())
