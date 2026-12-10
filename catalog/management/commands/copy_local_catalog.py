import json
import sqlite3

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

from catalog.models import Chapter, Item, Play, Star, Subject, SyllabusDocument, Variant
from studio.models import ExamQuestion


def batches(cursor, size):
    columns = [col[0] for col in cursor.description]
    while True:
        chunk = cursor.fetchmany(size)
        if not chunk:
            break
        yield [dict(zip(columns, row)) for row in chunk]


def as_json(value):
    if not value:
        return []
    if isinstance(value, (list, dict)):
        return value
    return json.loads(value)


class Command(BaseCommand):
    help = "Copy the local sqlite catalog into the database in DATABASE_URL."

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            self.stderr.write("DATABASE_URL is not Postgres. Refusing to copy.")
            return
        source_path = settings.BASE_DIR / "db.sqlite3"
        source = sqlite3.connect(source_path)
        self.stdout.write("Clearing Supabase catalog tables")
        ExamQuestion.objects.all().delete()
        Variant.objects.all().delete()
        Star.objects.all().delete()
        Play.objects.all().delete()
        Item.objects.all().delete()
        Chapter.objects.all().delete()
        Subject.objects.all().delete()
        SyllabusDocument.objects.all().delete()

        self._subjects(source)
        self._documents(source)
        self._chapters(source)
        self._items(source)
        self._questions(source)
        self._sequences()
        self.stdout.write(self.style.SUCCESS(
            f"Copied subjects={Subject.objects.count()} chapters={Chapter.objects.count()} items={Item.objects.count()} pages={SyllabusDocument.objects.count()}"
        ))

    def _subjects(self, source):
        cursor = source.execute("select * from catalog_subject order by id")
        total = 0
        for chunk in batches(cursor, 300):
            Subject.objects.bulk_create([
                Subject(
                    id=row["id"],
                    slug=row["slug"],
                    name=row["name"],
                    board=row["board"],
                    class_name=row["class_name"] or "",
                    programme=row["programme"] or "",
                    stream=row["stream"] or "",
                    scope=row["scope"] or "",
                    source_path=row["source_path"] or None,
                    video_count=row["video_count"] or 0,
                    order=row["order"] or 0,
                )
                for row in chunk
            ])
            total += len(chunk)
            self.stdout.write(f"  subjects {total}")

    def _documents(self, source):
        cursor = source.execute("select * from catalog_syllabusdocument order by id")
        total = 0
        for chunk in batches(cursor, 40):
            SyllabusDocument.objects.bulk_create([
                SyllabusDocument(
                    id=row["id"],
                    class_name=row["class_name"] or "",
                    board=row["board"],
                    scope=row["scope"] or "",
                    stream=row["stream"] or "",
                    title=row["title"],
                    body=row["body"] or "",
                    source_path=row["source_path"],
                )
                for row in chunk
            ])
            total += len(chunk)
            self.stdout.write(f"  pages {total}")

    def _chapters(self, source):
        cursor = source.execute("select * from catalog_chapter order by id")
        total = 0
        for chunk in batches(cursor, 500):
            Chapter.objects.bulk_create([
                Chapter(
                    id=row["id"],
                    subject_id=row["subject_id"],
                    number=row["number"],
                    title=row["title"],
                    summary=row["summary"] or "",
                )
                for row in chunk
            ])
            total += len(chunk)
            self.stdout.write(f"  chapters {total}")

    def _items(self, source):
        cursor = source.execute("select * from catalog_item order by id")
        total = 0
        for chunk in batches(cursor, 80):
            Item.objects.bulk_create([
                Item(
                    id=row["id"],
                    chapter_id=row["chapter_id"],
                    title=row["title"],
                    kind=row["kind"] or "notes",
                    duration_seconds=row["duration_seconds"] or 0,
                    free_this_week=bool(row["free_this_week"]),
                    lyrics=row["lyrics"] or "",
                    study_notes=row["study_notes"] or "",
                    words=as_json(row["words"]),
                    audio=row["audio"] or "",
                )
                for row in chunk
            ])
            total += len(chunk)
            self.stdout.write(f"  items {total}")

    def _questions(self, source):
        exists = source.execute(
            "select name from sqlite_master where type='table' and name='studio_examquestion'"
        ).fetchone()
        if not exists:
            return
        cursor = source.execute("select * from studio_examquestion order by id")
        total = 0
        for chunk in batches(cursor, 200):
            ExamQuestion.objects.bulk_create([
                ExamQuestion(
                    id=row["id"],
                    chapter_id=row["chapter_id"],
                    programme=row["programme"] or "",
                    likelihood=row["likelihood"],
                    marks=row["marks"],
                    prompt=row["prompt"],
                    answer=row["answer"],
                    order=row["order"] or 0,
                )
                for row in chunk
            ])
            total += len(chunk)
        if total:
            self.stdout.write(f"  questions {total}")

    def _sequences(self):
        tables = [
            "catalog_subject",
            "catalog_syllabusdocument",
            "catalog_chapter",
            "catalog_item",
            "studio_examquestion",
        ]
        with connection.cursor() as cursor:
            for table in tables:
                cursor.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), COALESCE((SELECT MAX(id) FROM {table}), 1))"
                )
