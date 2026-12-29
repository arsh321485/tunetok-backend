"""Record a mnemonic as audio study notes with an exact clock.

The track goes: where you are, hook, verse, hook, then the scene and the plain explanation.
OpenAI speaks each line and Whisper times its words. Line starts and pauses are then set from
the sound itself. Lyric lines start on the beat of a quiet backing loop.
"""

import array
import difflib
import math
import random
import re
import subprocess
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from django.conf import settings
from openai import OpenAI

VOICES = {"Science": "coral", "Social Science": "ash"}
SPEECH_MODEL = "gpt-4o-mini-tts"
STYLES = {
    "song": "An Indian English teacher chanting a memory hook to a class. Rhythmic, crisp and upbeat, with a short pause at each comma and colon. Read the words exactly as written.",
    "notes": "A warm Indian English teacher explaining to one student. Clear, natural and unhurried. Read the words exactly as written.",
}
RATE = 24000
BLOCK = RATE // 100
BPM = 92
BEAT = 60 / BPM
SONG = {"hook", "verse"}

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()
SUBSCRIPTS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def _two(n):
    return ONES[n] if n < 20 else TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")


def _year(found):
    high, low = int(found.group()[:2]), int(found.group()[2:])
    return f"{_two(high)} {'hundred' if low == 0 else 'oh ' + ONES[low] if low < 10 else _two(low)}"


def spoken(token):
    """How a word on screen is said aloud: 1861, H₂O, ½, II."""
    token = re.sub(r"[A-Z][A-Za-z]*[₀-₉][A-Za-z₀-₉]*", lambda m: " ".join(m.group().translate(SUBSCRIPTS)), token)
    token = re.sub(r"\b1\d{3}\b", _year, token)
    token = token.replace("½", "half").replace("→", "gives").replace("+", "plus").replace("=", "equals")
    return re.sub(r"\bII\b", "the Second", token)


def spoken_line(line):
    """Text for the voice, and where each on-screen word starts in it."""
    text, starts = "", []
    for token in line.split():
        text += " " if text else ""
        starts.append(len(text))
        text += spoken(token)
    return text.rstrip(",;:"), starts


def script_for(item):
    """[(section, line, parts)] in playing order."""
    mnemonic = item.mnemonic
    place = f"{mnemonic.palace.name}. {mnemonic.spot}."
    rows = [("place", place, [])]
    rows += [(mark["section"], mark["line"], mark["parts"]) for mark in item.words]
    for section, text in (("scene", mnemonic.scene), ("explain", mnemonic.explain)):
        rows += [(section, sentence, []) for sentence in re.split(r"(?<=[.?!])\s+", text) if sentence]
    return rows


def _letters(text):
    """Sounds to compare: lower case, numbers as words, nothing else."""
    text = re.sub(r"\d{1,2}(?!\d)", lambda m: _two(int(m.group())), spoken(text))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def speak(client, line, voice, style):
    """Say one line. Returns how well it was heard, the samples, and the start of each word."""
    text, _ = spoken_line(line)
    wanted = _letters(line)
    best = None
    for _attempt in range(4):
        pcm = client.audio.speech.create(
            model=SPEECH_MODEL, voice=voice, input=text, instructions=STYLES[style], response_format="pcm",
        ).content
        samples = array.array("h", pcm)
        samples, loud = _trim(samples)
        heard = _listen(client, samples, text)
        match = difflib.SequenceMatcher(None, wanted, "".join(_letters(w) for w, _, _ in heard), autojunk=False)
        if best is None or match.ratio() > best[0]:
            best = (match.ratio(), samples, _word_starts(line, heard, match, loud))
        if best[0] >= 0.9:
            break
    if best[0] < 0.7:
        raise RuntimeError(f"The voice did not say this line clearly ({best[0]:.0%}): {line}")
    return best


def _listen(client, samples, text):
    """[(word, start, end)] from Whisper."""
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "line.wav"
        _write_wav(path, samples, RATE)
        with path.open("rb") as audio:
            result = client.audio.transcriptions.create(
                model=settings.OPENAI_WHISPER_MODEL, file=audio, language="en", prompt=text,
                response_format="verbose_json", timestamp_granularities=["word"],
            )
    return [(w.word, w.start, w.end) for w in result.words or []]


def _trim(samples, floor=350):
    """Cut the silence round a clip. Also returns which 10 ms blocks of the result hold sound."""
    loud = [max(map(abs, samples[i:i + BLOCK])) > floor for i in range(0, len(samples), BLOCK)]
    if not any(loud):
        raise RuntimeError("The voice returned silence.")
    first = loud.index(True)
    last = min(len(loud), len(loud) - loud[::-1].index(True) + 4)
    return samples[first * BLOCK:last * BLOCK], loud[first:last]


def _word_starts(line, heard, match, loud):
    """Give each on-screen word the moment its letters are heard."""
    clock = []
    for word, start, end in heard:
        letters = _letters(word)
        if end - start < 0.05:
            clock += [None] * len(letters)  # Whisper gives no length to a word it could not place.
            continue
        clock += [start + (end - start) * i / len(letters) for i in range(len(letters))]
    points = [(block.a + i, clock[block.b + i]) for block in match.get_matching_blocks() for i in range(block.size)]
    points = [(letter, time) for letter, time in points if time is not None]
    length = len(loud) / 100
    points = [(-1, 0.0), *points, (len(match.a), length)]
    pauses, quiet = [], 0
    for index, sound in enumerate(loud):
        if sound and quiet >= 12:
            pauses.append(((index - quiet) / 100, index / 100))
        quiet = 0 if sound else quiet + 1
    tokens = line.split()
    letters_at = [0]
    for token in tokens:
        letters_at.append(letters_at[-1] + len(_letters(token)))

    def heard_at(letter):
        right = next(i for i, (at, _) in enumerate(points) if at >= letter)
        (a, ta), (b, tb) = points[max(0, right - 1)], points[right]
        return tb if b == letter else ta + (tb - ta) * (letter - a) / max(1, b - a)

    breaks = [i for i in range(1, len(tokens)) if tokens[i - 1][-1] in ",;:.?!)"]
    matched = _match_pauses({i: heard_at(letters_at[i]) for i in breaks}, pauses)
    edges = [(0, 0.0, 0.0), *((i, *pause) for i, pause in matched.items()), (len(tokens), length, length)]
    times = []
    for (first, _, begins), (last, ends, _) in zip(edges, edges[1:]):
        phrase = [begins, *(heard_at(letters_at[i]) for i in range(first + 1, last))]
        steps = [b - a for a, b in zip(phrase, [*phrase[1:], ends])]
        if min(steps) < 0.07:
            # Whisper's times do not fit between the two pauses, so share the phrase out by word length.
            sizes = [letters_at[i + 1] - letters_at[i] + 1 for i in range(first, last)]
            phrase = [begins + (ends - begins) * sum(sizes[:n]) / sum(sizes) for n in range(len(sizes))]
        times += phrase
    return times


def _match_pauses(breaks, pauses):
    """Pair punctuation breaks with real pauses, in order.

    Whisper is often up to 0.6 s late on the word after a pause, and seldom early.
    """
    best = {(0, 0): (0.0, {})}
    order = list(breaks)
    for i in range(len(order) + 1):
        for j in range(len(pauses) + 1):
            options = [best[(i, j)]] if (i, j) in best else []
            if i:
                cost, found = best[(i - 1, j)]
                options.append((cost + 0.6, found))
            if j:
                options.append(best[(i, j - 1)])
            if i and j:
                late = breaks[order[i - 1]] - pauses[j - 1][1]
                cost, found = best[(i - 1, j - 1)]
                if late < 0.8:
                    options.append((cost + (0.5 * late if late > 0 else -2 * late), {**found, order[i - 1]: pauses[j - 1]}))
            best[(i, j)] = min(options, key=lambda option: option[0])
    return best[(len(order), len(pauses))][1]


def _write_wav(path, samples, rate):
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())


def backing_loop(path, rate=22050):
    """Four quiet bars: soft chords, bass, kick, and a light shaker."""
    noise = random.Random(7)
    total = int(rate * BEAT * 16)
    mix = [0.0] * total
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (130.81 * 2, 329.63, 392.0), (196.0, 246.94, 293.66)]

    def add(start, seconds, sound):
        begin = int(start * rate)
        for i in range(int(seconds * rate)):
            mix[(begin + i) % total] += sound(i / rate)

    for bar, chord in enumerate(chords):
        at = bar * 4 * BEAT
        for note in chord:
            add(at, 4 * BEAT, lambda t, f=note: 0.07 * math.sin(2 * math.pi * f * t) * min(1, t * 4) * math.exp(-0.7 * t))
        for beat in (0, 2):
            add(at + beat * BEAT, 0.5, lambda t, f=chord[0] / 2: 0.2 * math.sin(2 * math.pi * f * t) * math.exp(-5 * t))
            add(at + beat * BEAT, 0.2, lambda t: 0.4 * math.sin(2 * math.pi * (50 * t + 4 * (1 - math.exp(-30 * t)))) * math.exp(-18 * t))
        for half in range(8):
            add(at + half * BEAT / 2, 0.05, lambda t: 0.05 * noise.uniform(-1, 1) * math.exp(-70 * t))
    _write_wav(path, array.array("h", (int(max(-1, min(1, s)) * 32000) for s in mix)), rate)


def record(item, dest):
    """Write the MP3. Returns its marks, its length and how well the least clear line was heard."""
    rows = script_for(item)
    unique = dict.fromkeys((line, "song" if section in SONG else "notes") for section, line, _ in rows)
    client = OpenAI(api_key=settings.OPENAI_API_KEY, timeout=60, max_retries=4)
    voice = VOICES[item.chapter.subject.name]
    with ThreadPoolExecutor(4) as pool:
        clips = dict(zip(unique, pool.map(lambda key: speak(client, key[0], voice, key[1]), unique)))
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        track, marks, clock, before = array.array("h"), [], 0.0, None
        for section, line, parts in rows:
            _, samples, starts = clips[(line, "song" if section in SONG else "notes")]
            gap = 0.0 if before is None else 0.12 if section in SONG and before == section else 0.45
            begin = clock + gap
            if section in SONG:
                # The first word lands on the next beat.
                begin = math.ceil(begin / BEAT) * BEAT
            track.extend([0] * (int(begin * RATE) - len(track)))
            begin = len(track) / RATE
            track.extend(samples)
            clock = len(track) / RATE
            tokens = line.split()
            marks.append({
                "t": round(begin, 3), "end": round(clock, 3), "section": section, "line": line, "parts": parts,
                "words": [{"t": round(begin + start, 3), "word": token} for start, token in zip(starts, tokens)],
            })
            before = section
        track.extend([0] * int(0.8 * RATE))
        _write_wav(folder / "voice.wav", track, RATE)
        backing_loop(folder / "loop.wav")
        length = len(track) / RATE
        song = [mark for mark in marks if mark["section"] in SONG]
        level = f"if(between(t,{max(0, song[0]['t'] - BEAT):.2f},{song[-1]['end']:.2f}),0.5,0.16)"
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-i", str(folder / "voice.wav"), "-stream_loop", "-1", "-i", str(folder / "loop.wav"),
             "-filter_complex",
             f"[0]loudnorm=I=-17:TP=-2:LRA=11,aresample=44100[v];[1]aresample=44100,volume='{level}':eval=frame[b];"
             f"[v][b]amix=inputs=2:duration=first:normalize=0,afade=t=out:st={length - 0.8:.2f}:d=0.8,alimiter=limit=0.95:level=0[out]",
             "-map", "[out]", "-ac", "1", "-b:a", "96k", str(dest)],
            check=True, capture_output=True, text=True, timeout=180,
        )
    return marks, length, min(clip[0] for clip in clips.values())
