from pathlib import Path

import requests
from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand

from catalog.models import Item, Subject
from studio.services import compose_song

# Ten Class 10 CBSE rows from the English sheet. Lyrics state the fact, then the letter code.
SONGS = {
    "en-3": "\n".join([
        "[Verse]",
        "Questions first, then skim the gist",
        "Answer from the text, don't miss",
        "Review the words you didn't know",
        "Questions first, questions first",
        "[Chorus]",
        "Q S A R, Q S A R",
        "Questions, skim, answer",
        "Questions, skim, answer",
        "Q S A R, that's how you go",
    ]),
    "en-5": "\n".join([
        "[Verse]",
        "Title the chart, then the overview",
        "Points with the figures, high and low",
        "A summary says what the numbers do",
        "Title the chart, title the chart",
        "[Chorus]",
        "T O P S, T O P S",
        "Title, overview, points",
        "Title, overview, points",
        "T O P S, and the paragraph shows",
    ]),
    "en-6": "\n".join([
        "[Verse]",
        "Point the idea, evidence next",
        "Explain the line from the extract",
        "Link it back to the theme you read",
        "Point, evidence, point, evidence",
        "[Chorus]",
        "P E E L, P E E L",
        "Point, evidence, explain",
        "Point, evidence, explain",
        "P E E L, and the answer connects",
    ]),
    "en-8": "\n".join([
        "[Verse]",
        "Sine is opposite over hypotenuse",
        "Cosine adjacent, the same rule applies",
        "Tangent is opposite over the side you choose",
        "Sine, cosine, tangent",
        "[Chorus]",
        "S O H, C A H, T O A",
        "Sine, cosine, tangent",
        "Sine, cosine, tangent",
        "S O H C A H T O A",
    ]),
    "en-11": "\n".join([
        "[Verse]",
        "Mazzini thought it, Young Italy's plan",
        "Cavour the diplomat, Garibaldi the man",
        "Victor Emmanuel wore the crown",
        "Mazzini, Cavour, Mazzini, Cavour",
        "[Chorus]",
        "M C G V, M C G V",
        "Mazzini, Cavour, Garibaldi",
        "Mazzini, Cavour, Garibaldi",
        "M C G V, say the four names now",
    ]),
    "en-12": "\n".join([
        "[Verse]",
        "Champaran first, nineteen seventeen",
        "Kheda that year, the peasants were seen",
        "Ahmedabad next, nineteen eighteen",
        "Champaran, Kheda, Champaran, Kheda",
        "[Chorus]",
        "C K A, C K A",
        "Champaran, Kheda, Ahmedabad",
        "Champaran, Kheda, Ahmedabad",
        "C K A, three satyagrahas in a row",
    ]),
    "en-15": "\n".join([
        "[Verse]",
        "Alluvial soil, then black soil too",
        "Red and yellow, laterite through",
        "Arid soil, and forest soil last",
        "Alluvial, black, alluvial, black",
        "[Chorus]",
        "A B R L A F",
        "Six soils, six soils",
        "Alluvial, black, red",
        "Alluvial, black, red",
        "A B R L A F, six soils holding fast",
    ]),
    "en-18": "\n".join([
        "[Verse]",
        "Rabi in winter, wheat in the row",
        "Kharif in monsoon, rice starts to grow",
        "Zaid in summer, watermelon shows",
        "Rabi, kharif, zaid",
        "[Chorus]",
        "R K Z, R K Z",
        "Rabi, kharif, zaid",
        "Rabi, kharif, zaid",
        "R K Z, three seasons you know",
    ]),
    "en-20": "\n".join([
        "[Verse]",
        "Bhilai and Durgapur, Bokaro too",
        "Rourkela, Jamshedpur, Salem for you",
        "Bhilai, Durgapur, Bhilai, Durgapur",
        "[Chorus]",
        "B D B R J S",
        "Six cities, six cities",
        "Bhilai, Durgapur, Bokaro",
        "Bhilai, Durgapur, Bokaro",
        "Six cities of steel across the land",
    ]),
    "en-2884": "\n".join([
        "[Verse]",
        "Red is live, the current flows",
        "Black is neutral, home it goes",
        "Green is ground, it keeps you sound",
        "Red, black, green",
        "[Chorus]",
        "Red, black, green",
        "Red, black, green",
        "Live, neutral, ground",
        "Live, neutral, ground",
        "Red, black and green around the house",
    ]),
}


def display_lyrics(lyrics):
    lines = []
    for line in lyrics.splitlines():
        stripped = line.strip()
        if stripped and not (stripped.startswith("[") and stripped.endswith("]")):
            lines.append(stripped)
    return "\n".join(lines)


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
    help = "Record up to ten rhythmic mnemonic songs from the imported English sheet."

    def add_arguments(self, parser):
        parser.add_argument("--keys", default="", help="Comma-separated source keys, such as en-3,en-15")

    def handle(self, *args, **options):
        if not settings.ELEVENLABS_API_KEY:
            self.stderr.write("ElevenLabs key is required.")
            return
        wanted = [key.strip() for key in (options["keys"] or "").split(",") if key.strip()] or list(SONGS)
        made = 0
        for key in wanted:
            lyrics = SONGS.get(key)
            item = Item.objects.filter(source_key=key).select_related("chapter__subject").first()
            if not lyrics or not item:
                self.stderr.write(f"Missing lyrics or row for {key}")
                continue
            self.stdout.write(f"Singing {key} {item.chapter.subject.name} — {item.title}")
            self.stdout.flush()
            dest = Path(settings.MEDIA_ROOT) / "audio" / f"item-{item.id}.mp3"
            try:
                ok = compose_song(lyrics, dest, duration_ms=40000)
            except requests.RequestException as exc:
                self.stderr.write(f"Music failed for {key}: {exc}")
                return
            if not ok:
                self.stderr.write(f"No audio for {key}")
                return
            shown = display_lyrics(lyrics)
            previous = item.audio.name
            item.lyrics = shown
            item.words = line_marks(shown, 40)
            item.kind = "lesson"
            item.free_this_week = True
            item.duration_seconds = 40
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
            self.stdout.write(self.style.SUCCESS(f"Saved {key} lines={len(item.words)} audio={item.audio.name}"))
        subjects = Subject.objects.filter(chapters__items__source_key__in=wanted).distinct()
        for subject in subjects:
            subject.video_count = Item.objects.filter(chapter__subject=subject).exclude(audio="").count()
            subject.save(update_fields=["video_count"])
        self.stdout.write(self.style.SUCCESS(f"Recorded {made} songs."))
