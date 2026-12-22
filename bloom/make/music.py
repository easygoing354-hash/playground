"""Writes the soundtrack from scratch, timed to the picture: python music.py OUT.wav"""
import sys
import wave

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

if len(sys.argv) != 2:
    sys.exit(__doc__)
SR, SECONDS = 48000, 24
HIT, RUN, OPEN, RELEASE = 3.6, 6.0, 12.0, 18.2
N = SR * SECONDS
rng = np.random.default_rng(5)
mix = np.zeros((N, 2))
wet = np.zeros((N, 2))  # what goes to the reverb


def hz(midi):
    return 440 * 2 ** ((midi - 69) / 12)


def add(sound, at, gain=1.0, pan=0.0, send=.4):
    i = int(at * SR)
    if i >= N:
        return
    sound = sound[:N - i] * gain
    a = (pan + 1) * np.pi / 4
    pair = np.stack([sound * np.cos(a), sound * np.sin(a)], 1)
    mix[i:i + len(sound)] += pair
    wet[i:i + len(sound)] += pair * send


def band(x, lo, hi):
    return sosfilt(butter(2, [lo, hi], 'band', fs=SR, output='sos'), x)


def times(length):
    return np.arange(int(length * SR)) / SR


def pad(note, start, length, gain, attack=1.2, release=1.6):
    t = times(length)
    env = np.clip(t / attack, 0, 1) ** 1.5 * np.clip((length - t) / release, 0, 1) ** 1.5
    for side, cents in ((-.7, -6), (0, 0), (.7, 6)):
        f = hz(note) * 2 ** (cents / 1200)
        x = sum(np.sin(2 * np.pi * f * k * t + rng.random() * 6.3) / k ** 1.9 * (1 + .3 * np.sin(t * (.6 + .2 * k))) for k in range(1, 7))
        add(x * env, start, gain, side, .6)


def bell(note, at, gain, pan=0.0):
    t = times(2.6)
    f = hz(note)
    x = np.sin(2 * np.pi * f * t + 1.6 * np.exp(-t * 5) * np.sin(2 * np.pi * f * 3.01 * t)) * np.exp(-t * 2.4)
    add(x * np.clip(t / .004, 0, 1), at, gain, pan, .9)


def boom(at, gain):
    t = times(3.2)
    x = np.sin(2 * np.pi * (38 * t + 9 * (1 - np.exp(-t * 9)))) * np.exp(-t * 1.5) * np.clip(t / .004, 0, 1)
    add(np.tanh(x * 1.8), at, gain, 0, .25)
    add(band(rng.normal(0, 1, len(t)), 60, 900) * np.exp(-t * 7), at, gain * .8, 0, .7)


def rise(at, length, gain, lo, hi):
    """Air rushing in, brighter towards the end."""
    t = times(length)
    u = t / length
    n = rng.normal(0, 1, len(t))
    x = band(n, lo, lo * 3) * (1 - u) + band(n, hi / 3, hi) * u
    add(x * u ** 2.4 * np.clip((length - t) / .03, 0, 1), at, gain, 0, .5)


# Chords, D minor opening into D major when the flower blooms.
for start, length, notes in ((0, 5.0, (38, 50, 57)), (3.6, 4.6, (38, 53, 57, 62)), (7.4, 3.0, (34, 53, 58, 62)), (9.6, 3.2, (31, 55, 58, 65)),
                             (12.0, 4.4, (38, 54, 57, 62, 66)), (15.6, 3.6, (43, 55, 59, 66, 69)), (18.2, 5.8, (38, 54, 57, 64, 66, 69))):
    for n in notes:
        pad(n, start, length, .026 if n > 45 else .036)

# A falling shimmer, then the landing.
t = times(HIT)
fall = 1500 * (1 - (t / HIT) ** 2.2) + 220
add(np.sin(2 * np.pi * np.cumsum(fall) / SR) * (t / HIT) ** 2 * np.clip((HIT - t) / .02, 0, 1), 0, .045, 0, 1.0)
rise(1.4, HIT - 1.4, .14, 200, 5000)
boom(HIT, .62)
for i, n in enumerate((74, 69, 81, 77)):
    bell(n, HIT + .02 + i * .17, .10, (-.5, .5, -.2, .3)[i])

# The run: pulse, ticks and an arpeggio that climbs.
step, k = .15, 0
while RUN + k * step < OPEN - .1:
    at = RUN + k * step
    level = min(1, .35 + k / 26)
    root = 38 if at < 7.4 else 34 if at < 9.6 else 31
    chord = (62, 65, 69, 74) if at < 7.4 else (62, 65, 70, 74) if at < 9.6 else (62, 67, 70, 74)
    if k % 4 == 0:
        t = times(.42)
        add(np.sin(2 * np.pi * (46 * t + 4.5 * (1 - np.exp(-t * 32)))) * np.exp(-t * 8), at, .50 * level, 0, .08)
    if k % 2 == 1:
        t = times(.07)
        add(band(rng.normal(0, 1, len(t)), 5000, 13000) * np.exp(-t * 70), at, .10 * level, .35 * (-1) ** (k // 2), .3)
    t = times(.17)
    add(np.tanh(2 * np.sin(2 * np.pi * hz(root) * t)) * np.exp(-t * 11), at, .15 * level, 0, .05)
    bell(chord[(k * 3) % 4] + (12 if k % 8 > 4 else 0), at, .036 * level, .6 * np.sin(k * 1.3))
    k += 1

# Bloom and release.
rise(9.9, OPEN - 9.9, .13, 300, 7000)
boom(OPEN, .42)
for i, n in enumerate((62, 66, 69, 74, 78, 81, 86, 81, 78, 85, 90, 86)):
    bell(n, 12.5 + i * .42, .065, .6 * np.sin(i * 2.1))
rise(16.7, RELEASE - 16.7, .15, 250, 8000)
boom(RELEASE, .60)
for i in range(40):  # sparks
    bell((74, 78, 81, 86, 88, 90, 93)[rng.integers(7)], RELEASE + .1 + 4.4 * rng.random() ** 1.4, .013 + .022 * rng.random(), rng.uniform(-.9, .9))

# A large hall, made from fading noise.
t = times(3.4)
hall = np.stack([band(rng.normal(0, 1, len(t)), 160, 5200) * np.exp(-t * 1.9) * np.clip(t / .02, 0, 1) for _ in range(2)], 1)
hall /= np.sqrt((hall ** 2).sum(0))
out = mix + .55 * np.stack([fftconvolve(wet[:, c], hall[:, c])[:N] for c in range(2)], 1)
t = np.arange(N) / SR
out *= (np.clip(t / .25, 0, 1) * np.clip((SECONDS - t) / 1.8, 0, 1) ** 1.3)[:, None]
out = np.tanh(out / np.abs(out).max() * 1.15)
out *= .80 / np.abs(out).max()
with wave.open(sys.argv[1], 'wb') as f:
    f.setnchannels(2), f.setsampwidth(2), f.setframerate(SR)
    f.writeframes((out * 32767).astype('<i2').tobytes())
