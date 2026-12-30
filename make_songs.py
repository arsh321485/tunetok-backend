"""Make the sung audio and the scene video for mnemonics in the memory palaces workbook.

Runs outside Django, on a computer with numpy, scipy, opencv-python, pillow, openpyxl, openai and ffmpeg:

    python make_songs.py                 the first ten
    python make_songs.py SCI-05-01 ...   only these
    python make_songs.py --audio-only    leave the videos alone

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

from dotenv import load_dotenv
from openai import OpenAI

from catalog.palace_book import decode_pairs, hook_tokens, line_marks, load_book, lyric_lines
from studio.song_music import OUT, compose
from studio.song_voice import VOICES, speak, spoken

BASE = Path(__file__).parent
CACHE = BASE / ".song-cache"
# One or two stops from each palace, each with its own groove.
FIRST_TEN = {
    "SCI-01-01": "pop", "SCI-02-03": "hiphop", "SCI-05-01": "pop", "SCI-05-03": "hiphop", "SCI-05-06": "lofi",
    "SCI-10-03": "pop", "SST-H1-01": "hiphop", "SST-P5-01": "lofi", "SST-G1-01": "pop", "SST-E3-01": "lofi",
}


def voice_line(client, line, voice):
    """Speak a line, or reuse the clip from an earlier run."""
    path = CACHE / f"{hashlib.sha1(f'{voice}|{line}'.encode()).hexdigest()[:16]}.json"
    if path.exists():
        data = json.loads(path.read_text())
        return data["heard"], array.array("h", bytes.fromhex(data["pcm"])), data["starts"]
    heard, samples, starts = speak(client, line, voice)
    path.write_text(json.dumps({"line": line, "heard": heard, "starts": starts, "pcm": samples.tobytes().hex()}))
    return heard, samples, starts


def make_audio(client, row, groove):
    lyrics = row["Song lyrics"]
    pairs = hook_tokens(decode_pairs(row["Decode key"]), lyric_lines(lyrics)[0][1])
    marks = line_marks(lyrics, pairs)
    voice = VOICES[row["Subject"]]
    CACHE.mkdir(exist_ok=True)
    unique = list(dict.fromkeys(mark["line"] for mark in marks))
    with ThreadPoolExecutor(4) as pool:
        clips = dict(zip(unique, pool.map(lambda line: voice_line(client, line, voice), unique)))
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
    timeline = {
        "lyrics": "\n".join(line for _, line in lyric_lines(lyrics)),
        "duration": round(seconds, 3), "bpm": bpm, "groove": groove, "marks": marks,
    }
    (BASE / "catalog/timelines" / f"{row['ID']}.json").write_text(
        json.dumps(timeline, ensure_ascii=False, indent=1), encoding="utf-8")
    return min(clip[0] for clip in clips.values()), timeline, (vocal, sung, tonic)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--audio-only", action="store_true")
    options = parser.parse_args()
    load_dotenv(BASE / ".env", override=True)
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], timeout=120, max_retries=4)
    CACHE.mkdir(exist_ok=True)
    rows = {row["ID"]: row for row in load_book()["mnemonics"]}
    for code in options.ids or FIRST_TEN:
        heard, timeline, _ = make_audio(client, rows[code], FIRST_TEN.get(code, "pop"))
        print(f"{code} song {timeline['duration']:.1f}s at {timeline['bpm']} BPM, least clear line {heard:.0%}", flush=True)
        if not options.audio_only:
            from studio.song_video import make_video

            size = make_video(client, rows[code], timeline, BASE / "media/audio" / f"{code}.mp3",
                              BASE / "media/video" / f"{code}.mp4", CACHE)
            print(f"{code} video {size / 1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    main()
