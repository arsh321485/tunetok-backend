"""Turn spoken lyric lines into a sung track.

Every syllable is moved onto an eighth note and re-pitched to a melody note (PSOLA, so the voice keeps its
own colour), then mixed over drums, bass and chords in the same key. The clock is ours, so the word times
returned here are exact. Needs numpy and scipy, which the web server does not.
"""

import re

import numpy as np
from scipy import signal

RATE = 24000
OUT = 44100
HOP = RATE // 100
MAJOR = [0, 2, 4, 5, 7, 9, 11]
# One chord a bar, as semitones above the tonic. A lyric line takes two bars.
CHORDS = [(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)]
GROOVES = {
    "pop": {"bpm": 100, "kick": [0, 3, 4], "snare": [2, 6], "hat": range(8), "swing": 0.0},
    "hiphop": {"bpm": 90, "kick": [0, 3, 5], "snare": [2, 6], "hat": range(8), "swing": 0.12},
    "lofi": {"bpm": 84, "kick": [0, 5], "snare": [2, 6], "hat": [1, 3, 5, 7], "swing": 0.16},
}


# --- the words -----------------------------------------------------------------------------------

def syllables(text):
    """Count spoken syllables. Good enough to share a word out over notes."""
    total = 0
    for word in re.findall(r"[a-z]+", text.lower().replace("'", "")):
        word = re.sub(r"e(ly|ment|ful|less)$", r"\1", word)
        groups = len(re.findall(r"[aeiouy]+", word))
        groups += len(re.findall(r"i(?:a|o(?!n|u)|u)|eo|ya", word[1:]))
        if word.endswith("e") and not word.endswith(("le", "ee", "ae")) and groups > 1:
            groups -= 1
        if re.search(r"[^aeioutd]ed$", word) and groups > 1:
            groups -= 1
        if re.search(r"[^aeiou]es$", word) and not re.search(r"(s|x|z|ch|sh|c|g|[^aeiou]l)es$", word) and groups > 1:
            groups -= 1
        total += max(1, groups)
    return max(1, total)


def place_notes(counts, breaks):
    """Give each syllable an eighth-note slot. Returns the slots, the length of each and the bars used."""
    size = sum(counts)
    ends, at = set(), 0
    for count, stop in zip(counts, breaks):
        at += count
        if stop:
            ends.add(at - 1)
    bars = 2
    while bars * 8 - 1 < size + len(ends):
        bars += 1
    room = bars * 8 - 1
    lengths = [2 if i in ends else 1 for i in range(size)]
    # Spare time goes to phrase ends first, then to single-word cues and strong syllables.
    order = sorted(ends) + [i for i in range(size) if i not in ends]
    limit = 2
    while sum(lengths) < room and limit < 5:
        for i in order:
            if sum(lengths) < room and lengths[i] <= limit and (i in ends or size <= 8):
                lengths[i] += 1
        limit += 1
    slots, clock = [], 0
    for length in lengths:
        slots.append(clock)
        clock += length
    return slots, lengths, bars


# --- the melody ----------------------------------------------------------------------------------

SHAPES = {
    # Where the tune sits (semitones above the tonic) at the start, the middle and the end of a line.
    "hook": [(7, 9, 12, 7), (12, 9, 7, 7)],
    "verse": [(4, 7, 4, 2), (4, 5, 9, 7), (7, 9, 4, 2), (9, 7, 4, 0)],
}


def melody(section, number, slots, bars, last):
    shape = (0, 4, 2, 0) if last else SHAPES[section][number % len(SHAPES[section])]
    scale = [n + 12 * o for o in (-1, 0, 1) for n in MAJOR]
    notes = []
    for i, slot in enumerate(slots):
        place = i / max(1, len(slots) - 1) * 3
        want = np.interp(place, range(4), shape) + (0.8 if i % 2 else 0)
        chord = CHORDS[(number * 2 + slot // 8) % 4]
        tones = [n + 12 * o for o in (-1, 0, 1) for n in chord] if slot % 2 == 0 else scale
        # Stay near the voice: PSOLA sounds natural up to about eight semitones away.
        notes.append(min((n for n in tones if -3 <= n <= 12), key=lambda n: abs(n - want)))
    return notes


# --- the voice -----------------------------------------------------------------------------------

def track_pitch(x):
    """f0 every 10 ms, 0 where there is no voice."""
    size = int(0.04 * RATE)
    padded = np.pad(x, (size // 2, size))
    low, high = RATE // 420, RATE // 75
    pitch, level = [], []
    for start in range(0, len(x), HOP):
        frame = padded[start:start + size]
        frame = frame - frame.mean()
        power = float(np.sqrt(np.mean(frame ** 2)))
        level.append(power)
        spectrum = np.fft.rfft(frame * np.hanning(size), 4096)
        auto = np.fft.irfft(np.abs(spectrum) ** 2)[:high + 1]
        window = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(size), 4096)) ** 2)[:high + 1]
        auto = auto / (auto[0] + 1e-12) / (window / window[0] + 1e-3)
        lag = low + int(np.argmax(auto[low:high]))
        pitch.append(RATE / lag if auto[lag] > 0.5 and power > 0.01 else 0.0)
    pitch, level = np.array(pitch), np.array(level)
    middle = np.median(pitch[pitch > 0])
    for factor in (2.0, 0.5):  # octave slips
        slip = (pitch > 0) & (np.abs(pitch / factor / middle - 1) < 0.22) & (np.abs(pitch / middle - 1) > 0.45)
        pitch[slip] /= factor
    pitch[(pitch > middle * 1.9) | (pitch < middle * 0.5)] = 0
    return signal.medfilt(pitch, 5), level


def _marks(x, pitch):
    """Pitch marks: (sample, period, voiced)."""
    marks, at = [], 0
    while at < len(x):
        f0 = pitch[min(len(pitch) - 1, at // HOP)]
        if f0 <= 0:
            marks.append((at, RATE // 200, False))
            at += RATE // 200
            continue
        period = int(RATE / f0)
        reach = period // 2 if not marks or not marks[-1][2] else period // 5
        left, right = max(0, at - reach), min(len(x), at + reach + 1)
        at = left + int(np.argmax(x[left:right]))
        if marks and at <= marks[-1][0]:
            at = marks[-1][0] + period
            if at >= len(x):
                break
        marks.append((at, period, True))
        at += period
    return marks


def syllable_starts(level, begin, end, count):
    """Split a word at the quiet points between its syllables. Times in frames."""
    cuts = [begin]
    for i in range(1, count):
        guess = begin + (end - begin) * i / count
        reach = max(2, int((end - begin) / count * 0.4))
        left = max(cuts[-1] + 3, int(guess) - reach)
        right = min(int(end) - 2, int(guess) + reach + 1)
        cuts.append(left + int(np.argmin(level[left:right])) if right > left else max(cuts[-1] + 2, guess))
    return cuts


def sing(samples, starts, counts, slots, lengths, notes, tonic, slot_time):
    """One line as sung audio. The first slot is LEAD seconds into the result."""
    x = np.asarray(samples, dtype=np.float64) / 32768
    x = x / (np.max(np.abs(x)) + 1e-9)
    pitch, level = track_pitch(x)
    frames = len(level)
    edges = [s * 100 for s in starts] + [frames]
    anchors = []
    for begin, end, count in zip(edges, edges[1:], counts):
        for cut in syllable_starts(level, begin, end, count):
            # The vowel, not the consonant before it, lands on the beat.
            cut = int(min(cut, frames - 2))
            ahead = np.nonzero((pitch[cut:cut + 14] > 0) & (level[cut:cut + 14] > 0.25 * level.max()))[0]
            spot = cut + (int(ahead[0]) if len(ahead) else 0)
            anchors.append(max(spot, anchors[-1] + 2 if anchors else 0))
    lead = min(LEAD, anchors[0] / 100)
    # Map every source frame to a length in the song.
    held = np.where((pitch > 0) & (level > 0.12 * level.max()), 1.0, 0.06)
    quiet = level < 0.02
    spans = np.zeros(frames)
    spans[:anchors[0]] = lead * 100 / max(1, anchors[0])
    rests = np.zeros(frames)
    bounds = [*anchors, frames]
    for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
        b = max(b, a + 1)
        room = lengths[i] * slot_time * 100
        part = np.ones(min(b, frames) - a)
        if not len(part):
            continue
        weight = held[a:a + len(part)]
        silent = quiet[a:a + len(part)]
        part[silent] = 0.15
        if part.sum() < room:
            grow = min((room - part.sum()) / max(weight.sum(), 1), 2.6)
            part = part + grow * weight
            rests[a + len(part) - 1] = max(0, room - part.sum())
        else:
            part = part * room / part.sum()
        spans[a:a + len(part)] = part
    clock = np.concatenate([[0], np.cumsum(spans + rests)]) / 100
    first = slots[0] * slot_time
    beats = [LEAD + (s - slots[0]) * slot_time for s in slots]
    clock = clock + (LEAD - lead)
    out = np.zeros(int((clock[-1] + 0.3) * RATE))
    marks = _marks(x, pitch)
    at_mark = np.array([m[0] for m in marks])
    frame_ends = clock[:-1] + spans / 100
    time = clock[0]
    phase = 0.0
    while time < clock[-1] - 0.01:
        frame = int(np.searchsorted(clock, time, side="right") - 1)
        frame = min(frame, frames - 1)
        if time > frame_ends[frame] and rests[frame] > 0:
            time = clock[frame + 1] + 1e-6
            continue
        inside = (time - clock[frame]) / max(spans[frame] / 100, 1e-6)
        source = (frame + min(inside, 1)) * HOP
        near = int(np.argmin(np.abs(at_mark - source)))
        spot, period, voiced = marks[near]
        if voiced:
            now = max(0, int(np.searchsorted(beats, time + 0.02, side="right") - 1))
            since = time - beats[now]
            note = notes[now]
            if now and since < 0.06:
                note = notes[now - 1] + (note - notes[now - 1]) * max(0, (since + 0.02) / 0.08)
            wobble = 0.22 * min(1, max(0, since - 0.25) * 4) * np.sin(2 * np.pi * 5.4 * time)
            # A little of the speaker's own movement keeps it human.
            step = RATE / (tonic * 2 ** ((note + wobble) / 12))
        else:
            step = period
        half = int(min(period, step * 1.3)) if voiced else period
        left, right = spot - half, spot + half
        if left >= 0 and right < len(x):
            grain = x[left:right] * np.hanning(2 * half)
            begin = int(time * RATE + phase) - half
            if begin >= 0 and begin + 2 * half < len(out):
                gain = min(1.0, step / period) if voiced else 1.0
                out[begin:begin + 2 * half] += grain * gain
        time += step / RATE
    del first
    return out


LEAD = 0.16


# --- the band ------------------------------------------------------------------------------------

def _hz(tonic, note):
    return tonic * 2 ** (note / 12)


def band(tonic, bars, groove, bar_chords, chorus):
    """Drums, bass, keys and a pluck for the whole song, in stereo."""
    beat = 60 / groove["bpm"]
    eighth = beat / 2
    total = int((bars * 4 * beat + 2.5) * OUT)
    dry, drums = np.zeros((2, total)), np.zeros(total)
    noise = np.random.default_rng(7)

    def when(bar, slot):
        return bar * 4 * beat + slot * eighth + (groove["swing"] * eighth if slot % 2 else 0)

    def put(track, start, sound, gain=1.0):
        a = int(start * OUT)
        b = min(total, a + len(sound))
        if b > a:
            track[a:b] += gain * sound[:b - a]

    def env(seconds, attack, decay):
        t = np.arange(int(seconds * OUT)) / OUT
        return t, np.minimum(1, t / attack) * np.exp(-decay * t) * np.minimum(1, (seconds - t) / 0.02)

    t, e = env(0.35, 0.002, 11)
    kick = np.sin(2 * np.pi * (46 * t + 5.5 * (1 - np.exp(-32 * t)))) * e
    t, e = env(0.22, 0.001, 20)
    snare = 0.55 * signal.lfilter(*signal.butter(2, 1500, "high", fs=OUT), noise.normal(size=len(t))) * e * 0.5
    snare += 0.4 * np.sin(2 * np.pi * 190 * t) * np.exp(-28 * t)
    t, e = env(0.06, 0.001, 75)
    hat = signal.lfilter(*signal.butter(2, 7000, "high", fs=OUT), noise.normal(size=len(t))) * e * 0.35

    def keys(f, seconds):
        t, e = env(seconds, 0.006, 2.2)
        return (np.sin(2 * np.pi * f * t + 1.1 * np.exp(-6 * t) * np.sin(4 * np.pi * f * t)) + 0.25 * np.sin(2 * np.pi * 2 * f * t) * np.exp(-3 * t)) * e

    def bass(f, seconds):
        t, e = env(seconds, 0.008, 2.0)
        return np.tanh(1.6 * (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t))) * e

    low = tonic
    while low > 75:
        low /= 2
    mid = tonic if tonic > 160 else tonic * 2
    for bar in range(bars):
        chord = CHORDS[bar_chords[bar]]
        big = chorus[bar]
        root = chord[0] if chord[0] < 8 else chord[0] - 12
        for slot, size in ((0, 3), (3, 3), (6, 2)) if big else ((0, 4), (4, 4)):
            put(dry[0], when(bar, slot), bass(_hz(low, root), size * eighth), 0.30)
            put(dry[1], when(bar, slot), bass(_hz(low, root), size * eighth), 0.30)
        for slot, size in ((0, 3), (3, 3), (6, 2)):
            for k, note in enumerate(chord):
                sound = keys(_hz(mid, note if note < 12 else note - 12), size * eighth + 0.15)
                put(dry[0], when(bar, slot), sound, 0.075 + 0.02 * (k == 0))
                put(dry[1], when(bar, slot), sound, 0.075 + 0.02 * (k == 2))
        for slot in range(8):
            note = chord[[0, 1, 2, 1, 2, 1, 0, 2][slot]] + 12
            put(dry[slot % 2], when(bar, slot), keys(_hz(mid, note), 0.4), 0.045 if big else 0.028)
        if bar >= 1:
            for slot in groove["kick"]:
                put(drums, when(bar, slot), kick, 0.55)
            for slot in groove["snare"]:
                put(drums, when(bar, slot), snare, 0.42)
        for slot in groove["hat"]:
            put(drums, when(bar, slot), hat, 0.35 if slot % 2 == 0 else 0.22)
    for note in (*CHORDS[0], 12):
        for side in dry:
            put(side, bars * 4 * beat, keys(_hz(mid, note), 2.2), 0.09)
    put(drums, bars * 4 * beat, kick, 0.5)
    return dry + drums


def _room(x, seconds=1.1):
    """A small bright room for the voice."""
    noise = np.random.default_rng(3)
    t = np.arange(int(seconds * OUT)) / OUT
    sides = []
    for _ in range(2):
        tail = noise.normal(size=len(t)) * np.exp(-5.5 * t) * (t > 0.018)
        tail = signal.lfilter(*signal.butter(1, [300, 6000], "band", fs=OUT), tail)
        sides.append(signal.fftconvolve(x, tail / np.sqrt(np.sum(tail ** 2)))[:len(x)])
    return np.array(sides)


def _polish(x):
    """High-pass, a gentle compressor and some presence."""
    x = signal.sosfilt(signal.butter(3, 100, "high", fs=OUT, output="sos"), x)
    x = x + 0.35 * signal.sosfilt(signal.butter(1, [2200, 6500], "band", fs=OUT, output="sos"), x)
    level = np.sqrt(signal.sosfiltfilt(signal.butter(1, 12, fs=OUT, output="sos"), x ** 2).clip(1e-9))
    loud = np.percentile(level[level > 0.02], 75)
    return x * np.minimum((loud / level) ** 0.55, 2.2) / loud * 0.17


def compose(lines, groove_name):
    """lines: [{section, line, samples, starts, spoken}] → (stereo at 44.1 kHz, marks, seconds, bpm)."""
    groove = GROOVES[groove_name]
    beat = 60 / groove["bpm"]
    slot_time = beat / 2
    voiced = np.concatenate([track_pitch(np.asarray(row["samples"], float) / 32768)[0] for row in lines])
    middle = float(np.median(voiced[voiced > 0]))
    # The tonic sits a little under the speaking voice, on a real key.
    tonic = 440 * 2 ** (round(12 * np.log2(middle * 0.94 / 440)) / 12)
    bar, bar_chords, chorus, marks, sung = 1, [0], [False], [], []
    verses = [i for i, row in enumerate(lines) if row["section"] == "verse"]
    number = 0
    for i, row in enumerate(lines):
        if i and row["section"] != lines[i - 1]["section"]:
            number = 0
        counts = [syllables(word) for word in row["spoken"]]
        tokens = row["line"].split()
        breaks = [token[-1] in ",;:.?!" for token in tokens]
        breaks[-1] = True
        slots, lengths, bars = place_notes(counts, breaks)
        notes = melody(row["section"], number, slots, bars, last=bool(verses) and i == verses[-1])
        begin = bar * 4 * beat
        voice = sing(row["samples"], row["starts"], counts, slots, lengths, notes, tonic, slot_time)
        sung.append((begin - LEAD, voice, row["section"], notes, slots, lengths))
        if row["section"] == "hook":
            third = [_harmony(n) for n in notes]
            sung.append((begin - LEAD, sing(row["samples"], row["starts"], counts, slots, lengths, third, tonic, slot_time), "harmony", third, slots, lengths))
        firsts = np.cumsum([0, *counts[:-1]])
        words = [{"t": round(begin + slots[f] * slot_time, 3), "word": token} for f, token in zip(firsts, tokens)]
        marks.append({
            "t": round(begin, 3), "end": round(begin + (slots[-1] + lengths[-1]) * slot_time, 3),
            "section": row["section"], "line": row["line"], "parts": row["parts"], "words": words,
        })
        bar_chords += [(number * 2 + b) % 4 for b in range(bars)]
        chorus += [row["section"] == "hook"] * bars
        bar += bars
        number += 1
    music = band(tonic, bar, groove, bar_chords, chorus)
    size = music.shape[1]
    lead, back = np.zeros(size), np.zeros(size)
    for start, voice, section, *_ in sung:
        voice = signal.resample_poly(voice, 147, 80)
        a = int(start * OUT)
        b = min(size, a + len(voice))
        (back if section == "harmony" else lead)[a:b] += voice[:b - a]
    lead = _polish(lead)
    vocal = np.array([lead, lead])
    if np.any(back):
        back = _polish(back)
        vocal += 0.30 * np.array([back, np.roll(back, int(0.012 * OUT))])
    vocal += 0.16 * _room(vocal.mean(axis=0))
    duck = 1 - 0.28 * np.clip(signal.sosfiltfilt(signal.butter(1, 4, fs=OUT, output="sos"), np.abs(lead)) / 0.09, 0, 1)
    mix = vocal * 1.35 + music * 0.52 * duck
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    fade = int(1.2 * OUT)
    mix[:, -fade:] *= np.linspace(1, 0, fade)
    return mix / np.max(np.abs(mix)) * 0.93, vocal, marks, size / OUT, groove["bpm"], sung, tonic


def _harmony(note):
    """The scale note a third above, or below when that is too high."""
    steps = [n + 12 * o for o in (-1, 0, 1, 2) for n in MAJOR]
    at = min(range(len(steps)), key=lambda i: abs(steps[i] - note))
    up = steps[at + 2]
    return up if up <= 12 else steps[at - 2]
