import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from catalog.models import Chapter, Item, Subject, SyllabusDocument

STATE_NAMES = {
    "AN-Andaman-Nicobar": "Andaman and Nicobar",
    "DNHDD-Dadra-Nagar-Haveli-and-Daman-Diu": "Dadra and Nagar Haveli and Daman and Diu",
    "JK-Jammu-Kashmir": "Jammu and Kashmir",
}
STREAM_HINTS = (
    ("science-pcm", "Science-PCM"),
    ("science-pcb", "Science-PCB"),
    ("humanities", "Humanities-Arts"),
    ("commerce", "Commerce"),
    ("vocational", "Vocational"),
    ("pcm", "Science-PCM"),
    ("pcb", "Science-PCB"),
)


def read_text(path):
    return path.read_text(encoding="utf-8")


def frontmatter(text):
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    data = {}
    for line in text[3:end].splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip().strip('"')
    return data, text[end + 4 :]


def board_token(value):
    value = (value or "").strip()
    if not value or value.lower() == "null":
        return ""
    return re.split(r"[\s(]", value, maxsplit=1)[0]


def norm(value):
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower().replace("&", "and"))


def class_name_from(folder):
    match = re.fullmatch(r"Class-(\d+)", folder)
    if match:
        return str(int(match.group(1)))
    if folder == "Open-Schooling":
        return "open"
    return ""


def state_board(folder):
    if folder in STATE_NAMES:
        return STATE_NAMES[folder]
    code, _, rest = folder.partition("-")
    if code.isupper() and rest:
        return rest.replace("-", " ")
    return folder.replace("-", " ")


def stream_from_filename(stem):
    match = re.search(r"Class-\d+_(.+)$", stem)
    if not match:
        return ""
    return match.group(1)


def stream_hint(stem):
    lowered = stem.lower()
    for needle, stream in STREAM_HINTS:
        if needle in lowered:
            return stream
    return ""


def scheme_names(text):
    marker = text.find("## 2.")
    if marker == -1:
        return []
    nxt = text.find("\n## ", marker + 5)
    chunk = text[marker:] if nxt == -1 else text[marker:nxt]
    names = []
    subject_idx = 0
    header_seen = False
    for line in chunk.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip().replace("*", "") for cell in line.strip().strip("|").split("|")]
        if not cells or set("".join(cells)) <= {"-", ":", " "}:
            continue
        if not header_seen:
            header_seen = True
            for index, cell in enumerate(cells):
                if "subject" in cell.lower():
                    subject_idx = index
                    break
            continue
        cell = cells[subject_idx] if subject_idx < len(cells) else cells[0]
        cell = re.split(r"\(|—|–|\bor\b", cell)[0].strip(" .")
        if cell and cell.lower() not in {"subject", "total"}:
            names.append(cell)
    return names


def sections(text):
    _, body = frontmatter(text)
    parts = re.split(r"\n(?=## )", body)
    found = []
    for part in parts:
        part = part.strip()
        if not part.startswith("## "):
            continue
        title = part.split("\n", 1)[0][3:].strip()
        if title.lower().startswith("how to use"):
            continue
        found.append((title[:160] or "Notes", part))
    if not found:
        found.append(("Study notes", body.strip() or text))
    return found


def title_of(text, fallback):
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()[:200]
    return fallback[:200]


class Command(BaseCommand):
    help = "Import tunetok-frontend/01-School into subjects, chapters, and syllabus pages."

    def add_arguments(self, parser):
        parser.add_argument("--path", default="")

    def handle(self, *args, **options):
        root = Path(options["path"]) if options["path"] else Path(settings.BASE_DIR).parent / "tunetok-frontend" / "01-School"
        if not root.exists():
            self.stderr.write(f"Folder not found: {root}")
            return
        notes = sorted(path for path in root.rglob("*_Notes.md") if path.is_file())
        pages = sorted(
            path for path in root.rglob("*.md")
            if path.is_file() and (path.name == "_INDEX.md" or not path.name.endswith("_Notes.md"))
        )
        self.stdout.write(f"Importing {len(pages)} syllabus pages and {len(notes)} note files from {root}")
        streams = self._streams(root)
        page_count = 0
        for path in pages:
            self._page(root, path)
            page_count += 1
        subject_count = 0
        chapter_count = 0
        for index, path in enumerate(notes, start=1):
            chapters = self._notes(root, path, streams)
            subject_count += 1
            chapter_count += chapters
            if index % 100 == 0:
                self.stdout.write(f"  notes {index}/{len(notes)}")
        self.stdout.write(self.style.SUCCESS(
            f"Stored {page_count} syllabus pages, {subject_count} subjects, {chapter_count} chapters"
        ))

    def _streams(self, root):
        """Map a board folder to {normalized subject name: stream} when only one stream lists it."""
        found = {}
        for path in root.rglob("*.md"):
            if "Notes" in path.parts:
                continue
            if path.parent.name in {"National", "State", "01-School"}:
                continue
            text = read_text(path)
            meta, _ = frontmatter(text)
            stream = stream_from_filename(path.stem) or ("" if (meta.get("stream") or "").lower() == "null" else meta.get("stream") or "")
            if not stream:
                continue
            key = str(path.parent.relative_to(root))
            bucket = found.setdefault(key, {})
            for name in scheme_names(text):
                bucket.setdefault(norm(name), set()).add(stream)
        return found

    def _locate(self, root, path):
        relative = path.relative_to(root)
        parts = relative.parts
        class_name = class_name_from(parts[0]) if parts else ""
        scope = ""
        board = ""
        if "National" in parts:
            scope = "National"
            board = parts[parts.index("National") + 1]
        elif "State" in parts:
            scope = "State"
            board = state_board(parts[parts.index("State") + 1])
        elif parts and parts[0] == "Open-Schooling":
            scope = "Open"
            class_name = "open"
            meta, _ = frontmatter(read_text(path))
            board = board_token(meta.get("board")) or path.stem
        return class_name, scope, board, relative.as_posix()

    def _page(self, root, path):
        text = read_text(path)
        meta, _ = frontmatter(text)
        class_name, scope, board, source = self._locate(root, path)
        stream = stream_from_filename(path.stem)
        if (meta.get("stream") or "").lower() == "null":
            stream = stream or ""
        elif meta.get("stream") and not stream:
            stream = meta["stream"]
        if not board:
            board = board_token(meta.get("board")) or "School"
        SyllabusDocument.objects.update_or_create(
            source_path=source,
            defaults={
                "class_name": class_name,
                "board": board[:80],
                "scope": scope[:20],
                "stream": (stream or "")[:80],
                "title": title_of(text, path.stem),
                "body": text,
            },
        )

    def _notes(self, root, path, streams):
        text = read_text(path)
        meta, _ = frontmatter(text)
        class_name, scope, board, source = self._locate(root, path)
        if scope == "Open":
            board = board_token(meta.get("board")) or board
        name = (meta.get("subject") or path.stem.replace("_Notes", "").replace("-", " ")).strip()
        name = re.split(r"\(|—", name)[0]
        name = re.sub(r"\s+", " ", name).strip(" .")[:180]
        stream = stream_hint(path.stem)
        if not stream:
            folder_key = str(path.parent.parent.relative_to(root))
            stream = ",".join(sorted(streams.get(folder_key, {}).get(norm(name), [])))
        if not stream:
            stream = ",".join(self._mentioned(path.parent.parent, name))
        subject = self._subject(class_name, board, scope, stream, name, source)
        pieces = sections(text)
        with transaction.atomic():
            Chapter.objects.filter(subject=subject, summary="imported").delete()
            chapters = [
                Chapter(subject=subject, number=1000 + index, title=title, summary="imported")
                for index, (title, _body) in enumerate(pieces, start=1)
            ]
            Chapter.objects.bulk_create(chapters)
            saved = list(Chapter.objects.filter(subject=subject, summary="imported").order_by("number"))
            Item.objects.bulk_create(
                [
                    Item(
                        chapter=chapter,
                        title=chapter.title[:180],
                        kind="notes",
                        duration_seconds=0,
                        study_notes=pieces[index][1],
                    )
                    for index, chapter in enumerate(saved)
                ]
            )
            songs = subject.chapters.exclude(summary="imported").count()
            subject.video_count = songs
            subject.save(update_fields=["video_count"])
        return len(pieces)

    def _mentioned(self, folder, name):
        if len(name) < 5 or not folder.exists():
            return []
        cache = getattr(self, "_syllabus_text", None)
        if cache is None:
            cache = {}
            self._syllabus_text = cache
        texts = cache.get(folder)
        if texts is None:
            texts = []
            for page in folder.glob("*.md"):
                stream = stream_from_filename(page.stem)
                if stream:
                    texts.append((stream, read_text(page)))
            cache[folder] = texts
        pattern = re.compile(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])")
        return sorted({stream for stream, text in texts if pattern.search(text)})

    def _subject(self, class_name, board, scope, stream, name, source):
        existing = Subject.objects.filter(source_path=source).first()
        if existing:
            existing.name = name
            existing.board = board[:80]
            existing.class_name = class_name
            existing.stream = (stream or "")[:80]
            existing.scope = scope[:20]
            existing.programme = ""
            existing.save(update_fields=["name", "board", "class_name", "stream", "scope", "programme"])
            return existing
        match = None
        for row in Subject.objects.filter(class_name=class_name, board__iexact=board, programme="", source_path__isnull=True):
            if norm(row.name) == norm(name):
                match = row
                break
        if match:
            match.source_path = source
            match.stream = (stream or "")[:80]
            match.scope = scope[:20]
            match.save(update_fields=["source_path", "stream", "scope"])
            return match
        base = slugify(f"{board}-{class_name}-{stream}-{name}")[:160] or "subject"
        slug = base
        suffix = 2
        while Subject.objects.filter(slug=slug).exists():
            slug = f"{base[:150]}-{suffix}"
            suffix += 1
        return Subject.objects.create(
            slug=slug,
            name=name,
            board=board[:80],
            class_name=class_name,
            programme="",
            stream=(stream or "")[:80],
            scope=scope[:20],
            source_path=source,
            order=0,
        )
