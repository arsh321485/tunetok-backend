import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from catalog.models import Item, Subject
from catalog.recordings import TIMELINES, attach_recording
from catalog.rule_sheet import decode_pairs, hook_tokens, line_marks, load_book, lyric_lines
from studio.rule_audio import record

# One or two stops from each of the eight palaces.
FIRST_TEN = [
    "SCI-01-01", "SCI-02-03", "SCI-05-01", "SCI-05-03", "SCI-05-06",
    "SCI-10-03", "SST-H1-01", "SST-P5-01", "SST-G1-01", "SST-E3-01",
]


class Command(BaseCommand):
    help = "Record the Rule.xlsx mnemonics with the OpenAI voice. Each one costs a little OpenAI credit."

    def add_arguments(self, parser):
        parser.add_argument("--ids", default="", help="Comma-separated IDs such as SCI-01-02,SST-E1-01")
        parser.add_argument("--all", action="store_true", help="Record every mnemonic")

    def handle(self, *args, **options):
        sheet = {row["ID"]: row for row in load_book()["mnemonics"]}
        wanted = list(sheet) if options["all"] else [i.strip() for i in options["ids"].split(",") if i.strip()] or FIRST_TEN
        items = {
            item.source_key: item
            for item in Item.objects.filter(source_key__in=wanted).select_related("chapter__subject", "mnemonic__palace")
        }
        missing = [code for code in wanted if code not in items]
        if missing:
            raise CommandError(f"Not in the catalog: {', '.join(missing)}. Run import_rule_sheet first.")
        TIMELINES.mkdir(exist_ok=True)

        def make(code):
            item = items[code]
            # Start from the sheet: a recorded item already carries the spoken scene lines.
            lyrics = sheet[code]["Song lyrics (mapped)"]
            pairs = hook_tokens(decode_pairs(sheet[code]["Decode key"]), lyric_lines(lyrics)[0][1])
            item.words = line_marks(lyrics, pairs)
            return record(item, Path(settings.MEDIA_ROOT) / "audio" / f"{code}.mp3")

        with ThreadPoolExecutor(3) as pool:
            made = {code: pool.submit(make, code) for code in wanted}
        # A failed one does not lose the others: they are saved first, then it is reported.
        failed = {code: job.exception() for code, job in made.items() if job.exception()}
        for code in [code for code in wanted if code not in failed]:
            item = items[code]
            marks, length, heard = made[code].result()
            (TIMELINES / f"{code}.json").write_text(
                json.dumps({"lyrics": item.lyrics, "duration": round(length, 3), "marks": marks}, ensure_ascii=False, indent=1),
                encoding="utf-8",
            )
            if not attach_recording(item):
                raise CommandError(f"{code} was recorded but its lyrics do not match the catalog. Import the sheet again.")
            self.stdout.write(f"{code} {item.title}: {length:.1f}s, least clear line {heard:.0%}")
            self.stdout.flush()
        for subject in Subject.objects.all():
            subject.video_count = Item.objects.filter(chapter__subject=subject).exclude(audio="").count()
            subject.save(update_fields=["video_count"])
        if failed:
            raise CommandError("\n".join(f"{code}: {error}" for code, error in failed.items()))
        self.stdout.write(self.style.SUCCESS(f"Recorded {len(wanted)}."))
