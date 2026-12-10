import re
from pathlib import Path

import requests
from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from catalog.models import Item
from studio.services import align_words, synthesize

SAMPLE_IDS = [69306, 69310, 69323, 69326]


def mnemonic_lines(notes):
    blocks = re.findall(r"> \*\*🧠 Mnemonic[^\n]*\n(?:>[^\n]*\n?)+", notes or "")
    lines = []
    for block in blocks:
        for raw in block.splitlines():
            line = raw.lstrip("> ").strip().replace("**", "").replace("*", "").replace("🧠", "").strip()
            if line:
                lines.append(line)
    return lines


class Command(BaseCommand):
    help = "Sing the written chapter mnemonics for four Class 10 CBSE samples."

    def handle(self, *args, **options):
        if not settings.ELEVENLABS_API_KEY:
            self.stderr.write("ElevenLabs key is required.")
            return
        items = Item.objects.filter(id__in=SAMPLE_IDS).select_related("chapter__subject")
        for item in items:
            lines = mnemonic_lines(item.study_notes)
            self.stdout.write(f"Mnemonics: {item.chapter.subject.name} — {item.chapter.title} ({len(lines)} lines)")
            if not lines:
                self.stderr.write(f"No mnemonic block in {item.id}")
                continue
            lyrics = "\n".join(lines)
            dest = Path(settings.MEDIA_ROOT) / "audio" / f"item-{item.id}.mp3"
            try:
                made = synthesize(lyrics, "original", dest)
            except requests.RequestException as exc:
                self.stderr.write(f"ElevenLabs failed for {item.id}: {exc}")
                continue
            if not made or not dest.exists():
                self.stderr.write(f"No audio file for {item.id}")
                continue
            words = align_words(dest)
            item.lyrics = lyrics
            item.words = words
            item.kind = "palace"
            item.free_this_week = True
            item.duration_seconds = int((words[-1]["t"] if words else 45) + 2)
            with dest.open("rb") as handle:
                item.audio.save(f"item-{item.id}.mp3", File(handle), save=False)
            item.save()
            self.stdout.write(self.style.SUCCESS(
                f"Saved {item.id} {item.chapter.title} words={len(words)} audio={item.audio.name}"
            ))
