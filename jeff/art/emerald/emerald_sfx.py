"""Emerald Bot Mk-II's own sounds (hits and whooshes are the game's): servo, thruster, rail charge and shot,
energy blade, drone shot, EMP, lock-on and the orbital strike."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sfx import SR, env, lowpass, bandnoise, write_ogg   # ../sfx.py (shared helpers)

rng = np.random.default_rng(1011)


def tone(f, n, phase=0.0):
    return np.sin(2 * np.pi * np.cumsum(np.full(n, f) if np.isscalar(f) else f) / SR + phase)


def servo(dur=0.22):
    n = int(SR * dur); t = np.arange(n) / SR
    f = 380 + 900 * np.sin(np.pi * t / dur)                    # whirr up and down
    x = np.sign(tone(f, n)) * 0.25 + tone(f * 2, n) * 0.2 + bandnoise(n, 800, 4000) * 0.3
    return x * env(n, 0.004, dur * 0.4)


def thrust(dur=0.5):
    n = int(SR * dur)
    x = lowpass(rng.standard_normal(n), 1400) * 2.2 + bandnoise(n, 2000, 7000) * 0.4
    return np.tanh(x * env(n, 0.01, dur * 0.5) * 1.4) * 0.8


def rail_charge(dur=0.9):
    n = int(SR * dur); t = np.arange(n) / SR
    f = 160 + 2200 * (t / dur) ** 2                              # rising whine
    x = tone(f, n) * 0.45 + np.sign(tone(f * 0.5, n)) * 0.15 + bandnoise(n, 3000, 9000) * 0.12 * (t / dur)
    return x * np.minimum(1, t / 0.05)


def rail_fire(dur=1.2):
    n = int(SR * dur); t = np.arange(n) / SR
    zap = tone(2400 * np.exp(-t * 7) + 90, n) * env(n, 0.0005, 0.25) * 0.8
    boom = lowpass(rng.standard_normal(n), 380) * env(n, 0.001, 0.45) * 4.5
    hiss = bandnoise(n, 1500, 9000) * env(n, 0.001, 0.6) * 0.7
    return np.tanh((zap + boom + hiss) * 1.2) * 0.9


def blade(dur=0.3):
    n = int(SR * dur); t = np.arange(n) / SR
    hum = tone(140 + 60 * t / dur, n) * 0.3 + tone(281, n) * 0.2
    swish = bandnoise(n, 2500, 9000) * np.sin(np.pi * t / dur) ** 2 * 0.8
    return (hum + swish) * env(n, 0.01, dur * 0.6)


def pew(dur=0.14):
    n = int(SR * dur); t = np.arange(n) / SR
    return tone(2600 * np.exp(-t * 22) + 300, n) * env(n, 0.0005, 0.05) * 0.8


def emp(dur=0.9):
    n = int(SR * dur); t = np.arange(n) / SR
    buzz = np.sign(tone(55 + 20 * np.sin(t * 40), n)) * 0.3 * env(n, 0.002, 0.5)
    crackle = np.zeros(n)
    for _ in range(40):
        p = int(rng.uniform(0, n - 600)); m = int(rng.uniform(80, 500))
        crackle[p:p + m] += rng.standard_normal(m) * env(m, 0.0002, 0.003) * rng.uniform(0.5, 1.5)
    thump = lowpass(rng.standard_normal(n), 250) * env(n, 0.001, 0.2) * 3
    return np.tanh((buzz + crackle + thump) * 1.1) * 0.85


def lock(dur=0.45):
    n = int(SR * dur); out = np.zeros(n)
    for k, f in enumerate((1320, 1760, 2640)):                 # three rising beeps
        p = int(k * 0.13 * SR); m = int(0.08 * SR)
        out[p:p + m] += tone(f, m) * env(m, 0.002, 0.04) * 0.6
    return out


def orbital(dur=2.6):
    n = int(SR * dur); t = np.arange(n) / SR
    rise = tone(80 + 1400 * (t / 1.0) ** 2, n) * 0.35 * (t < 1.0) * np.minimum(1, t / 0.1)
    hit_at = int(1.0 * SR); m = n - hit_at; tt = np.arange(m) / SR
    boom = np.zeros(n)
    boom[hit_at:] = (lowpass(rng.standard_normal(m), 220) * np.exp(-tt / 0.9) * 5.5
                     + np.sin(2 * np.pi * (48 - 18 * tt / (m / SR)) * tt) * np.exp(-tt / 1.1) * 1.0
                     + bandnoise(m, 900, 8000) * np.exp(-tt / 0.5) * 0.9)
    return np.tanh((rise + boom) * 1.2) * 0.95


def overdrive(dur=1.5):
    """the Mk-III's OVERDRIVE: a turbine spooling up through crackling arcs, then the core going critical"""
    n = int(SR * dur); t = np.arange(n) / SR
    up = 0.7
    f = 90 + 1700 * np.minimum(1, t / up) ** 2.2
    spool = (tone(f, n) * 0.3 + np.sign(tone(f * 0.5, n)) * 0.12) * np.minimum(1, t / 0.05) * (t < up + 0.05)
    crackle = np.zeros(n)
    for _ in range(26):
        p = int(rng.uniform(0, up * SR)); m = int(rng.uniform(60, 400))
        crackle[p:p + m] += rng.standard_normal(m) * env(m, 0.0002, 0.003) * rng.uniform(0.4, 1.2)
    hit = int(up * SR); m = n - hit; tt = np.arange(m) / SR
    boom = np.zeros(n)
    boom[hit:] = (lowpass(rng.standard_normal(m), 260) * np.exp(-tt / 0.5) * 5
                  + np.sin(2 * np.pi * (60 - 25 * tt / (m / SR)) * tt) * np.exp(-tt / 0.6) * 1.1
                  + tone(880 + 0 * tt, m) * np.exp(-tt / 0.35) * 0.25 + bandnoise(m, 2000, 9000) * np.exp(-tt / 0.3) * 0.6)
    return np.tanh((spool + crackle + boom) * 1.2) * 0.95


def claw(dur=0.35):
    """the grapple: a fast magnetic thwip, then the clamp"""
    n = int(SR * dur); t = np.arange(n) / SR
    thwip = tone(3000 * np.exp(-t * 16) + 250, n) * env(n, 0.0005, 0.08) * 0.6
    c0 = int(0.16 * SR); m = n - c0
    clank = np.zeros(n)
    clank[c0:] = (tone(1430, m) * 0.5 + tone(2210, m) * 0.35 + tone(3170, m) * 0.2) * np.exp(-np.arange(m) / SR / 0.05)
    return np.tanh((thwip + clank) * 1.3) * 0.8


def vent(dur=0.7):
    """the overdrive cooling off: a hiss of steam"""
    n = int(SR * dur)
    return bandnoise(n, 2500, 9000) * env(n, 0.03, dur * 0.55) * 0.9


SOUNDS = {'servo': servo, 'thrust': thrust, 'railcharge': rail_charge, 'railfire': rail_fire, 'blade': blade,
          'pew': pew, 'emp': emp, 'lock': lock, 'orbital': orbital,
          'overdrive': overdrive, 'claw': claw, 'vent': vent}


def build(out):
    for name, fn in SOUNDS.items():
        write_ogg(fn(), os.path.join(out, f'emerald_{name}.ogg'))
