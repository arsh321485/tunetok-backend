import json
from pathlib import Path

import requests
from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from catalog.models import Item, Subject
from studio.genre_plans import build_study_song, check_spread
from studio.mnemonic_tracks import TRACKS
from studio.services import render_plan

PLAN_DIR = Path(__file__).resolve().parents[3] / "song_plans"


def line_marks(text, seconds=40):
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return []
    step = seconds / len(lines)
    return [
        {"t": round(index * step, 2), "word": line.split()[0], "line": line}
        for index, line in enumerate(lines)
    ]


class Command(BaseCommand):
    help = "Record the ten mnemonic songs, each in its own genre."

    def add_arguments(self, parser):
        parser.add_argument("--keys", default="", help="Comma-separated source keys, such as en-3,en-15")
        parser.add_argument("--plans-only", action="store_true", help="Write the plans and skip the paid render")

    def handle(self, *args, **options):
        wanted = [key.strip() for key in (options["keys"] or "").split(",") if key.strip()] or list(TRACKS)
        built = []
        for key in wanted:
            spec = TRACKS.get(key)
            if not spec:
                self.stderr.write(f"No track for {key}")
                return
            song = build_study_song(spec["parts"], spec["genre"], spec["hook_line"])
            song["source_key"] = key
            built.append(song)
            for problem in song["problems"]:
                self.stderr.write(f"{key}: {problem}")
        if any(song["problems"] for song in built):
            return
        for problem in check_spread(built):
            self.stderr.write(problem)
            return
        PLAN_DIR.mkdir(parents=True, exist_ok=True)
        for song in built:
            path = PLAN_DIR / f"{song['source_key']}_{song['genre']}_{song['bpm']}bpm.json"
            path.write_text(json.dumps(song["plan"], indent=2), encoding="utf-8")
            self.stdout.write(
                f"Plan {song['source_key']} {song['name']} {song['bpm']} BPM {song['key']} · {song['vocal']}"
            )
        if options["plans_only"]:
            self.stdout.write(self.style.SUCCESS(f"Wrote {len(built)} plans."))
            return
        if not settings.ELEVENLABS_API_KEY:
            self.stderr.write("ElevenLabs key is required to render.")
            return
        made = 0
        for song in built:
            key = song["source_key"]
            item = Item.objects.filter(source_key=key).select_related("chapter__subject").first()
            if not item:
                self.stderr.write(f"Missing row for {key}")
                continue
            self.stdout.write(f"Singing {key} as {song['name']}")
            self.stdout.flush()
            dest = Path(settings.MEDIA_ROOT) / "audio" / f"item-{item.id}.mp3"
            try:
                ok = render_plan(song["plan"], dest)
            except requests.RequestException as exc:
                self.stderr.write(f"Music failed for {key}: {exc}")
                return
            if not ok:
                self.stderr.write(f"No audio for {key}")
                return
            previous = item.audio.name
            item.lyrics = song["display_lyrics"]
            item.words = line_marks(song["display_lyrics"], song["duration_seconds"])
            item.kind = "lesson"
            item.free_this_week = True
            item.duration_seconds = song["duration_seconds"]
            item.genre = song["genre"]
            item.genre_bpm = song["bpm"]
            with dest.open("rb") as handle:
                item.audio.save(f"item-{item.id}.mp3", File(handle), save=False)
            item.save()
            if previous and previous != item.audio.name:
                old = Path(settings.MEDIA_ROOT) / previous
                if old.exists():
                    old.unlink()
            if dest.exists() and Path(item.audio.path) != dest:
                dest.unlink()
            made += 1
            self.stdout.write(self.style.SUCCESS(f"Saved {key} {song['name']} audio={item.audio.name}"))
        subjects = Subject.objects.filter(chapters__items__source_key__in=wanted).distinct()
        for subject in subjects:
            subject.video_count = Item.objects.filter(chapter__subject=subject).exclude(audio="").count()
            subject.save(update_fields=["video_count"])
        self.stdout.write(self.style.SUCCESS(f"Recorded {made} songs."))
