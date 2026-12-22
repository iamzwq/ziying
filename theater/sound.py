"""Quiet synthesized foley mixed under the narration."""
import math
import subprocess
import wave

import numpy as np

RATE = 24000


def soundtrack(voice_path, cues, rain, output):
    voice = np.frombuffer(subprocess.check_output(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(voice_path), "-ar", str(RATE), "-ac", "1",
         "-f", "f32le", "pipe:1"]), dtype="<f4")
    fx = np.zeros_like(voice)
    rng = np.random.default_rng(610)

    def add(start, signal):
        i = max(0, round(RATE*start))
        size = min(len(signal), len(voice)-i)
        if size > 0:
            fx[i:i+size] += signal[:size]

    def noise(length, smooth):
        return np.convolve(rng.standard_normal(round(RATE*length)), np.ones(smooth)/math.sqrt(smooth), "same")

    def note(start, freq, length, volume):
        u = np.arange(round(RATE*length))/RATE
        p = 2*math.pi*freq*u
        add(start, volume*(np.sin(p)+.27*np.sin(2*p))*np.exp(-5*u/length)*np.minimum(1, u/.007))

    def thud(start):
        u = np.arange(round(RATE*.28))/RATE
        add(start, .07*(np.sin(2*math.pi*92*u)+.3*noise(.28, 19))*np.exp(-24*u)*np.minimum(1, u/.005))

    def swish(start, length=.45, volume=.02):
        u = np.arange(round(RATE*length))/RATE
        add(start, volume*noise(length, 8)*np.sin(math.pi*u/length)**3)

    for start, end in rain:
        length = end-start
        u = np.arange(round(RATE*length))/RATE
        add(start, .006*(noise(length, 6)+.5*noise(length, 101))*np.clip(u*4, 0, 1)*np.clip((length-u)*4, 0, 1))
    for start, kind in cues:
        if kind in ("step_back", "step_forward", "leave", "enter"):
            thud(start+.1)
            thud(start+.45)
        elif kind in ("give", "take"):
            swish(start)
        elif kind == "pile":
            swish(start)
            thud(start+.65)
        elif kind in ("refuse", "point"):
            for i, freq in enumerate((294, 440, 587)):
                note(start+i*.1, freq, .6, .035)
        elif kind in ("cheer", "thought"):
            note(start, 587, .18, .022)
            note(start+.09, 880, .32, .02)
        elif kind == "despair":
            note(start, 440, .4, .025)
            note(start+.18, 330, .6, .022)
    mixed = np.clip(voice+fx, -.99, .99)
    with wave.open(str(output), "wb") as target:
        target.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        target.writeframes((mixed*32767).round().astype("<i2").tobytes())
