"""Make the songs for mnemonics in the memory palaces workbook.

Runs outside Django, on a computer with numpy, scipy, opencv-python, pillow, openpyxl, openai and ffmpeg:

    python make_songs.py                 the first ten
    python make_songs.py SCI-05-01 ...   only these
    python make_songs.py --sing          real singing from ElevenLabs, about 300 of its credits a song
                                         (Starter plans allow two at a time)
    python make_songs.py --video         also make the scene videos (the app is not using them now)

Then load them with: manage.py import_palaces --attach
Voice clips and pictures are kept in .song-cache, so a second run does not pay for them again.
"""

import argparse
import array
import hashlib
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from dotenv import load_dotenv
from openai import OpenAI

from catalog.palace_book import decode_pairs, hook_tokens, line_marks, load_book, lyric_lines
from studio.song_lyrics import arranged
from studio.song_music import OUT, compose
from studio.song_singer import plan, time_words
from studio.song_voice import STYLE, VOICE, speak, spoken

BASE = Path(__file__).parent
CACHE = BASE / ".song-cache"
FIRST_TEN = [
    "SCI-01-01", "SCI-02-03", "SCI-05-01", "SCI-05-03", "SCI-05-06",
    "SCI-10-03", "SST-H1-01", "SST-P5-01", "SST-G1-01", "SST-E3-01",
]


def voice_line(client, line):
    """Speak a line, or reuse the clip from an earlier run."""
    path = CACHE / f"{hashlib.sha1(f'{VOICE}|{STYLE}|{line}'.encode()).hexdigest()[:16]}.json"
    if path.exists():
        data = json.loads(path.read_text())
        return data["heard"], array.array("h", bytes.fromhex(data["pcm"])), data["starts"]
    heard, samples, starts = speak(client, line, VOICE)
    path.write_text(json.dumps({"line": line, "heard": heard, "starts": starts, "pcm": samples.tobytes().hex()}))
    return heard, samples, starts


def song_marks(row):
    """The lines to sing, each with the hook words it decodes."""
    text = arranged(row["ID"], row["Song lyrics"])
    pairs = hook_tokens(decode_pairs(row["Decode key"]), lyric_lines(text)[0][1])
    return line_marks(text, pairs)


def save_timeline(row, seconds, bpm, marks):
    timeline = {
        "lyrics": "\n".join(line for _, line in lyric_lines(row["Song lyrics"])),
        "duration": round(seconds, 3), "bpm": bpm, "groove": "pop", "marks": marks,
    }
    (BASE / "catalog/timelines" / f"{row['ID']}.json").write_text(
        json.dumps(timeline, ensure_ascii=False, indent=1), encoding="utf-8")
    return timeline


def make_sung(client, row):
    """ElevenLabs sings it, Whisper times it. The old song stays if any of this fails."""
    dest = BASE / "media/audio" / f"{row['ID']}.mp3"
    fresh = CACHE / f"{row['ID']}-sung.mp3"
    CACHE.mkdir(exist_ok=True)
    song = plan(arranged(row["ID"], row["Song lyrics"]))
    answer = requests.post(
        "https://api.elevenlabs.io/v1/music", params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]},
        json={"model_id": "music_v2_5", "composition_plan": song}, timeout=240,
    )
    if answer.status_code >= 400:
        raise SystemExit(f"ElevenLabs could not sing {row['ID']}: {answer.text[:300]}")
    fresh.write_bytes(answer.content)
    marks = song_marks(row)
    seconds, heard = time_words(client, fresh, marks, song["chunks"])
    if heard < 0.7:
        raise SystemExit(f"{row['ID']}: only {heard:.0%} of the words came through. Listen to {fresh}")
    dest.write_bytes(answer.content)
    return heard, save_timeline(row, seconds, 112, marks)


def make_audio(client, row, groove="pop"):
    marks = song_marks(row)
    CACHE.mkdir(exist_ok=True)
    unique = list(dict.fromkeys(mark["line"] for mark in marks))
    with ThreadPoolExecutor(4) as pool:
        clips = dict(zip(unique, pool.map(lambda line: voice_line(client, line), unique)))
    lines = [
        {**mark, "samples": clips[mark["line"]][1], "starts": clips[mark["line"]][2],
         "spoken": [spoken(token) for token in mark["line"].split()]}
        for mark in marks
    ]
    mix, vocal, marks, seconds, bpm, sung, tonic = compose(lines, groove)
    dest = BASE / "media/audio" / f"{row['ID']}.mp3"
    with tempfile.TemporaryDirectory() as temp:
        raw = Path(temp) / "mix.f32"
        raw.write_bytes(mix.T.astype("<f4").tobytes())
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(OUT), "-ac", "2", "-i", str(raw),
             "-af", "loudnorm=I=-14:TP=-1.2:LRA=11", "-ar", "44100", "-b:a", "128k", str(dest)],
            check=True, capture_output=True, text=True, timeout=120,
        )
    timeline = save_timeline(row, seconds, bpm, marks)
    return min(clip[0] for clip in clips.values()), timeline, (vocal, sung, tonic)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--sing", action="store_true")
    parser.add_argument("--video", action="store_true")
    options = parser.parse_args()
    load_dotenv(BASE / ".env", override=True)
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=120, max_retries=4)
    CACHE.mkdir(exist_ok=True)
    rows = {row["ID"]: row for row in load_book()["mnemonics"]}
    for code in options.ids or FIRST_TEN:
        heard, timeline = make_sung(client, rows[code]) if options.sing else make_audio(client, rows[code])[:2]
        print(f"{code} song {timeline['duration']:.1f}s at {timeline['bpm']} BPM, least clear line {heard:.0%}", flush=True)
        if options.video:
            from studio.song_video import make_video

            size = make_video(client, rows[code], timeline, BASE / "media/audio" / f"{code}.mp3",
                              BASE / "media/video" / f"{code}.mp4", CACHE)
            print(f"{code} video {size / 1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    main()
