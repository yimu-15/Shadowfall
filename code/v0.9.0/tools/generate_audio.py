"""Generate original short mono PCM effects. Optional asset build tool only."""
import math, random, struct, wave
from pathlib import Path
OUT = Path(__file__).resolve().parents[1] / 'assets' / 'audio'
RATE = 22050
# name: duration, start/end pitch, noise proportion, gain, harmonic mix
SPECS = {
    'swing': (.14, 320, 85, .7, .42, .2),
    'hit': (.12, 150, 55, .55, .58, .35),
    'critical': (.23, 520, 115, .35, .63, .65),
    'hurt': (.18, 185, 65, .30, .52, .55),
    'roll': (.17, 400, 120, .72, .30, .1),
    'nova': (.42, 620, 205, .14, .43, .62),
    'bolt': (.20, 880, 230, .08, .38, .35),
    'thunder': (.42, 190, 45, .72, .55, .3),
    'fire': (.38, 320, 65, .8, .43, .4),
    'drain': (.38, 270, 690, .12, .40, .5),
    'wave': (.27, 1100, 190, .45, .42, .6),
    'pickup': (.15, 660, 1050, .02, .35, .4),
    'level': (.45, 440, 880, .01, .45, .5),
    'confirm': (.18, 440, 660, .02, .30, .2),
    'defeat': (.55, 230, 48, .08, .35, .5),
    'enemy_down': (.18, 220, 48, .38, .35, .4),
}

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for index, (name, (duration, start, end, noise, gain, harmonics)) in enumerate(SPECS.items()):
        rng = random.Random(5600 + index)
        phase, low = 0.0, 0.0
        data = bytearray()
        n = round(duration * RATE)
        for i in range(n):
            t = i / RATE
            u = i / max(n - 1, 1)
            f = start * (end / start) ** u
            phase += 2 * math.pi * f / RATE
            low = .82 * low + .18 * rng.uniform(-1, 1)
            signal = (1 - noise) * (math.sin(phase) + harmonics * .35 * math.sin(2 * phase)) + noise * low * 2.0
            env = min(1, t / .008) * (1-u) ** 1.4 * min(1, (duration-t) / .012)
            sample = max(-1, min(1, gain * env * signal))
            data.extend(struct.pack('<h', round(sample * 32767)))
        with wave.open(str(OUT / (name + '.wav')), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(data)

if __name__ == '__main__': main()
