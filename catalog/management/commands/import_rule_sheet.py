import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from catalog.models import (
    Chapter, HookRule, Item, Mnemonic, Palace, Play, Star, Subject, SyllabusDocument, Variant,
)
from catalog.recordings import attach_recording
from catalog.rule_sheet import decode_pairs, hook_tokens, line_marks, load_book, lyric_lines
from studio.models import ExamQuestion

SUBJECTS = {"Science": "science-10", "Social Science": "social-10"}


def split_chapter(label):
    """"History 1 The Rise…" → ("History · Chapter 1", "The Rise…")."""
    found = re.match(r"(?:([A-Za-z ]+) )?(\d+) (.+)", label)
    branch, number, title = found.groups()
    return (f"{branch} · Chapter {number}" if branch else "", title)


def notes_text(row):
    return "\n\n".join([
        f"Memory hook: {row['Memory hook']}",
        f"What to remember: {row['What to remember']}",
        f"Decode key: {row['Decode key']}",
        row["Understand this mnemonic"],
        f"In simple words: {row['Feynman: explain it simply']}",
        f"Example: {row['Real-world example']}",
    ])


class Command(BaseCommand):
    help = "Replace the whole catalog with Rule.xlsx (all sheets). Accounts and Songify songs are kept."

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Confirm deleting the catalog that is there now")

    def handle(self, *args, **options):
        book = load_book()
        if book["problems"]:
            raise CommandError("\n".join(book["problems"]))
        # Children first: their rows point at items and chapters.
        old = [ExamQuestion, Variant, Star, Play, Mnemonic, Item, Chapter, Subject, SyllabusDocument, Palace, HookRule]
        counts = {model.__name__: model.objects.count() for model in old}
        if any(counts.values()):
            self.stdout.write(f"In the catalog now: {counts}")
            if not options["yes"]:
                raise CommandError("This deletes the catalog above. Run again with --yes to go ahead.")
        with transaction.atomic():
            for model in old:
                model.objects.all().delete()
            recorded = self.load(book)
        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(book['mnemonics'])} mnemonics, {len(book['palaces'])} palaces, "
            f"{len(book['rules'])} rules. {recorded} have audio."
        ))

    def load(self, book):
        HookRule.objects.bulk_create(HookRule(order=n, text=text) for n, text in enumerate(book["rules"]))
        palaces = {
            row["name"]: Palace.objects.create(slug=slugify(row["name"]), order=n, **row)
            for n, row in enumerate(book["palaces"], start=1)
        }
        subjects, chapters, recorded = {}, {}, 0
        for row in book["mnemonics"]:
            name = row["Subject"]
            if name not in subjects:
                subjects[name] = Subject.objects.create(
                    slug=SUBJECTS[name], name=name, board="CBSE", class_name="10",
                    source_path=f"rule-sheet/{SUBJECTS[name]}", order=len(subjects) + 1,
                )
            label = row["Chapter / Unit"]
            if (name, label) not in chapters:
                summary, title = split_chapter(label)
                chapters[(name, label)] = Chapter.objects.create(
                    subject=subjects[name], title=title, summary=summary,
                    number=sum(1 for key in chapters if key[0] == name) + 1,
                )
            lyrics = row["Song lyrics (mapped)"]
            lines = [line for _, line in lyric_lines(lyrics)]
            pairs = hook_tokens(decode_pairs(row["Decode key"]), lines[0])
            item = Item.objects.create(
                chapter=chapters[(name, label)], title=row["Topic"], kind="palace", duration_seconds=0,
                lyrics="\n".join(lines), study_notes=notes_text(row),
                words=line_marks(lyrics, pairs), source_key=row["ID"],
            )
            palace, wing, station, order = book["stops"][row["ID"]]
            Mnemonic.objects.create(
                item=item, palace=palaces[palace], code=row["ID"], wing=wing, station=station, station_order=order,
                hook=row["Memory hook"], remember=row["What to remember"], decode_key=row["Decode key"], pairs=pairs,
                understand=row["Understand this mnemonic"], explain=row["Feynman: explain it simply"],
                gaps=row["Feynman: find your gaps"], reference=row["Reference"], spot=row["Spot in the palace"],
                scene=row["What the student sees (the scene)"], builds_on=row["Builds on (check this first)"],
                hook_type=row["Hook type"], priority=row["Priority"], priority_basis=row["Priority basis"],
                example=row["Real-world example"],
            )
            recorded += attach_recording(item)
        for subject in subjects.values():
            subject.video_count = Item.objects.filter(chapter__subject=subject).exclude(audio="").count()
            subject.save(update_fields=["video_count"])
        return recorded
