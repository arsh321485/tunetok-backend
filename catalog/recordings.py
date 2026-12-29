"""Recorded audio on disk: media/audio/<ID>.mp3 with its word timings in catalog/timelines/<ID>.json."""

import json
from pathlib import Path

from django.conf import settings

TIMELINES = Path(__file__).with_name("timelines")


def attach_recording(item):
    """Link a finished recording to its item. False when there is none, or the lyrics changed since."""
    timeline = TIMELINES / f"{item.source_key}.json"
    name = f"audio/{item.source_key}.mp3"
    if not timeline.exists() or not (Path(settings.MEDIA_ROOT) / name).exists():
        return False
    data = json.loads(timeline.read_text(encoding="utf-8"))
    if data["lyrics"] != item.lyrics:
        return False
    item.audio.name = name
    item.words = data["marks"]
    item.duration_seconds = round(data["duration"])
    item.free_this_week = True
    item.save(update_fields=["audio", "words", "duration_seconds", "free_this_week"])
    return True
