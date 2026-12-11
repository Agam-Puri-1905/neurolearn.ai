"""Make the game sounds in static/sounds from scratch, so there is no licence to track.

Run from output_project_modified:  .venv/Scripts/python tools/make_sounds.py
"""
import pathlib
import sys

import numpy as np
import soundfile

RATE = 32000
OUT = pathlib.Path(__file__).resolve().parent.parent / "static" / "sounds"


def mallet(freq, length, decay=7.0, overtones=((1, 1.0), (3.93, 0.28), (9.2, 0.07))):
    """A marimba-like note: a few overtones, the high ones fading fastest."""
    t = np.arange(int(RATE * length)) / RATE
    note = sum(level * np.sin(2 * np.pi * freq * ratio * t) * np.exp(-decay * (1 + ratio * 0.35) * t)
               for ratio, level in overtones)
    return note * np.minimum(1, t / 0.003)


def bell(freq, length):
    return mallet(freq, length, decay=3.2, overtones=((1, 1.0), (2.0, 0.45), (2.99, 0.2), (4.2, 0.1)))


def sweep_noise(length, low, high):
    """Air rushing past: noise through a filter that opens, then closes."""
    n = int(RATE * length)
    noise = np.random.default_rng(7).normal(0, 1, n)
    shape = np.sin(np.pi * np.arange(n) / n)
    out, state = np.zeros(n), 0.0
    for i in range(n):
        state += (1 - np.exp(-2 * np.pi * (low + (high - low) * shape[i]) / RATE)) * (noise[i] - state)
        out[i] = state
    return out * shape ** 1.5


def place(parts, length):
    track = np.zeros(int(RATE * length))
    for start, sound, level in parts:
        at = int(RATE * start)
        sound = sound[:len(track) - at]
        track[at:at + len(sound)] += sound * level
    return track


def finish(track, peak, room=0.22):
    """A little room echo, then an even loudness with no click at the end."""
    wet = track.copy()
    for delay, level in ((0.031, 0.5), (0.047, 0.4), (0.071, 0.3), (0.103, 0.2)):
        shift = int(RATE * delay)
        wet[shift:] += track[:-shift] * level * room * 2
    fade = int(RATE * 0.04)
    wet[-fade:] *= np.linspace(1, 0, fade)
    return (wet / np.max(np.abs(wet)) * peak).astype("float32")


def sounds():
    c5, d5, e5, g5, c6, e6 = 523.25, 587.33, 659.25, 783.99, 1046.5, 1318.5
    return {
        "star": finish(place([(0, bell(1567.98, 0.4), 1), (0.05, bell(2093.0, 0.35), 0.7)], 0.5), 0.3),
        "right": finish(place([(0, mallet(c5, 0.6), 1), (0.09, mallet(e5, 0.6), 1), (0.18, mallet(g5, 0.6), 1),
                               (0.27, mallet(c6, 0.8), 1.1), (0.27, bell(e6, 0.8), 0.35)], 1.15), 0.5),
        "wrong": finish(place([(0, mallet(293.66, 0.5), 1), (0.16, mallet(246.94, 0.6), 1)], 0.8), 0.32),
        "bump": finish(place([(0, mallet(110, 0.4, decay=11), 1), (0, sweep_noise(0.2, 100, 700), 0.5)], 0.45), 0.35),
        "boost": finish(sweep_noise(0.7, 250, 3800), 0.35),
        "win": finish(place([(0, mallet(c5, 0.7), 1), (0.13, mallet(e5, 0.7), 1), (0.26, mallet(g5, 0.7), 1),
                             (0.45, mallet(d5 * 1.5, 0.7), 0.9), (0.62, mallet(c6, 1.2), 1.1), (0.62, bell(g5, 1.4), 0.5),
                             (0.62, bell(c6, 1.4), 0.5), (0.62, bell(e6, 1.4), 0.4)], 2.2), 0.5),
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, track in sounds().items():
        soundfile.write(OUT / f"{name}.wav", track, RATE, subtype="PCM_16")
        print(f"{name}: {len(track) / RATE:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
