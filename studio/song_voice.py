"""Say one lyric line with the OpenAI voice and find when each word starts."""

import array
import difflib
import re
import tempfile
import wave
from pathlib import Path

VOICES = {"Science": "coral", "Social Science": "ash"}
SPEECH_MODEL = "gpt-4o-mini-tts"
WHISPER = "whisper-1"
STYLE = (
    "An Indian English singer saying song lyrics slowly and evenly for a class. Bright and open, every word clear and "
    "separate, vowels held a little long, a short pause at each comma and colon. Read the words exactly as written."
)
RATE = 24000
BLOCK = RATE // 100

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


def _letters(text):
    """Sounds to compare: lower case, numbers as words, nothing else."""
    text = re.sub(r"\d{1,2}(?!\d)", lambda m: _two(int(m.group())), spoken(text))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def speak(client, line, voice):
    """Say one line. Returns how well it was heard, the samples, and the start of each word."""
    text, _ = spoken_line(line)
    wanted = _letters(line)
    best = None
    for _attempt in range(4):
        pcm = client.audio.speech.create(
            model=SPEECH_MODEL, voice=voice, input=text, instructions=STYLE, response_format="pcm",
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
                model=WHISPER, file=audio, language="en", prompt=text,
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
