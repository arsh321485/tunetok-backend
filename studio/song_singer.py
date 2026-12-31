"""Real singing from ElevenLabs Music, and the time of every sung word from Whisper."""

import difflib
import re
import subprocess
import tempfile
from pathlib import Path

from .song_voice import _letters

STYLE = [
    "upbeat classroom pop", "bright young female lead vocal", "clear sung vocals", "simple drum beat with handclaps",
    "catchy rhyme", "112 BPM", "bright melody", "repeated hook with group echo", "vocals start immediately",
    "high quality production",
]
AVOID = [
    "instrumental only", "mumbled vocals", "screaming", "heavy metal", "long instrumental intro", "spoken word only",
    "slow tempo", "dragging vocals",
]


def line_seconds(line):
    return 4.3 if len(line.split()) > 9 else 3.4


def plan(text):
    """One chunk for each [Hook] or [Verse], with a set length for each line."""
    chunks = []
    for part in re.split(r"(?=\[(?:Hook|Verse)\])", text):
        lines = part.strip().splitlines()[1:]
        if lines:
            seconds = sum(map(line_seconds, lines))
            chunks.append({
                "text": part.strip(), "duration_ms": int(seconds * 1000), "positive_styles": STYLE,
                "negative_styles": AVOID, "context_adherence": "high",
            })
    return {"chunks": chunks}


def _hear(client, path, start, end, prompt=""):
    """[(word, start, end)] in one part of the song."""
    with tempfile.TemporaryDirectory() as temp:
        part = Path(temp) / "part.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-to", str(end), "-i", str(path), str(part)], check=True, timeout=60)
        with part.open("rb") as audio:
            heard = client.audio.transcriptions.create(
                model="whisper-1", file=audio, language="en", prompt=prompt, response_format="verbose_json",
                timestamp_granularities=["word"],
            )
    return [(word.word, word.start + start, word.end + start) for word in heard.words or []]


def _match(tokens, heard):
    clock, sung = [], ""
    for word, start, end in heard:
        letters = _letters(word)
        # After a rest Whisper starts a word too early, so a word never lasts longer than it can be sung.
        start = max(start, end - 0.2 - 0.075 * len(letters))
        clock += [start + (end - start) * i / len(letters) for i in range(len(letters))]
        sung += letters
    match = difflib.SequenceMatcher(None, "".join(map(_letters, tokens)), sung, autojunk=False)
    # One or two matching letters are chance, not a word.
    blocks = [block for block in match.get_matching_blocks() if block.size > 2]
    points = [(block.a + i, clock[block.b + i]) for block in blocks for i in range(block.size)]
    return len(points) / max(1, len(match.a)), points


def _place(lines, heard, begin, end):
    """(share of letters heard, the start of every word in each line)."""
    tokens = [token for line in lines for token in line["line"].split()]
    share, points = _match(tokens, heard)
    points = [(-1, begin), *points, (sum(len(_letters(token)) for token in tokens), end)]
    at, spot, latest, times = 0, 0, 0.0, []
    for line in lines:
        times.append([])
        for token in line["line"].split():
            while points[spot + 1][0] < at:
                spot += 1
            (a, ta), (b, tb) = points[spot], points[spot + 1]
            latest = max(latest, tb if b == at else ta + (tb - ta) * (at - a) / (b - a))
            times[-1].append(latest)
            at += len(_letters(token))
    return share, times


def time_words(client, path, marks, sections):
    """Put a start time on every word. Returns the length and the share of letters heard in the least clear section.

    Each section is heard by itself, because Whisper leaves out repeated words in a long recording.
    """
    length = float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True, timeout=30,
    ).stdout)
    whole = _hear(client, path, 0, length)
    clock, left, least = 0.0, list(marks), 1.0
    for section in sections:
        end = clock + section["duration_ms"] / 1000
        lines = [left.pop(0) for _ in section["text"].splitlines()[1:]]
        due = [clock]
        for line in lines:
            due.append(due[-1] + line_seconds(line["line"]))
        begin, stop = max(0, clock - 0.4), min(length, end + 0.3)
        tries = [
            lambda: _hear(client, path, begin, stop),
            lambda: [word for word in whole if word[2] > begin and word[1] < stop],
            lambda: [
                word for start, finish in zip(due, due[1:])
                for word in _hear(client, path, max(0, start - 0.1), min(length, finish + 0.1))
            ],
            lambda: _hear(client, path, begin, stop, " ".join(line["line"] for line in lines)),
        ]
        best = (-9, 0, [])
        for attempt in tries:
            heard, times = _place(lines, attempt(), clock, min(end, length))
            # The singer keeps close to the planned layout, so a line far from its place was matched to a repeat.
            stray = max(max(0, abs(time[0] - planned) - 1.3) for time, planned in zip(times, due))
            best = max(best, (heard - 0.3 * stray, heard, times))
            if best[0] >= 0.9:
                break
        least = min(least, best[0])
        for line, times in zip(lines, best[2]):
            line["words"] = [{"t": round(time, 3), "word": token} for time, token in zip(times, line["line"].split())]
            line["t"] = line["words"][0]["t"]
        clock = end
    for mark, after in zip(marks, [*marks[1:], None]):
        mark["end"] = after["t"] if after else round(length, 3)
    return length, least
