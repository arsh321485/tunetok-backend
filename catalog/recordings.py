"""Finished songs on disk: media/audio/<ID>.mp3, media/video/<ID>.mp4 and their clock in catalog/timelines/<ID>.json."""

import json
from pathlib import Path

from django.conf import settings

TIMELINES = Path(__file__).with_name("timelines")
# The groove each song was made with, as the name shown in the player.
GENRES = {"pop": "classroom_pop", "hiphop": "boom_bap", "lofi": "lofi"}


def attach_recording(item):
    """Link a finished song to its item. False when there is none, or the lyrics changed since."""
    timeline = TIMELINES / f"{item.source_key}.json"
    audio, video = f"audio/{item.source_key}.mp3", f"video/{item.source_key}.mp4"
    media = Path(settings.MEDIA_ROOT)
    if not timeline.exists() or not (media / audio).exists():
        return False
    data = json.loads(timeline.read_text(encoding="utf-8"))
    if data["lyrics"] != item.lyrics:
        return False
    item.audio.name = audio
    item.words = data["marks"]
    if (media / video).exists():
        item.video.name = video
        item.video_words = data["marks"]
    item.genre = GENRES[data["groove"]]
    item.genre_bpm = data["bpm"]
    item.duration_seconds = round(data["duration"])
    item.free_this_week = True
    item.save(update_fields=["audio", "words", "video", "video_words", "genre", "genre_bpm", "duration_seconds", "free_this_week"])
    return True
