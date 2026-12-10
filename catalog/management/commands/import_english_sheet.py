import re
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from catalog.headings import clean_heading, clean_unit
from catalog.models import Chapter, Item, Subject

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
PREFIX = "mnemonics/class-10/english/"
SHEET = Path("media/syllabus/06-Class-10/MNEMONICS_Class-10_English.xlsx")

# Sheet labels mapped onto the board names the app already asks for.
BOARD_MAP = {
    "KBPE / SCERT Kerala": "Kerala",
    "GBSHSE": "Goa",
    "CISCE": "CISCE",
    "Uttarakhand Board of School Education (UBSE)": "Uttarakhand",
    "CIE-India": "CIE-India",
    "RBSE": "Rajasthan",
    "HPBOSE": "Himachal Pradesh",
    "CBSE (Ladakh government schools)": "Ladakh",
    "CGBSE": "Chhattisgarh",
    "WBBSE (Madhyamik)": "West Bengal",
    "UPMSP": "Uttar Pradesh",
    "MBSE": "Mizoram",
    "TN State Board": "Tamil Nadu",
    "UT Directorate / CBSE (CBSE track)": "Dadra and Nagar Haveli and Daman and Diu",
    "NIOS": "NIOS",
    "Kerala Board of Public Examinations (SSLC) — Kerala track, Lakshadweep": "Lakshadweep",
    "CBSE": "CBSE",
    "BSEM (Board of Secondary Education, Manipur)": "Manipur",
    "NBSE (Nagaland)": "Nagaland",
    "BSE Odisha": "Odisha",
    "IB MYP (International Baccalaureate Middle Years Programme)": "IB-India",
    "Directorate of School Education, Puducherry (CBSE Secondary stream)": "Puducherry",
    "BSEH": "Haryana",
    "MSBSHSE": "Maharashtra",
    "JAC (Jharkhand Academic Council)": "Jharkhand",
    "MPBSE": "Madhya Pradesh",
    "BSEB (Bihar)": "Bihar",
    "CBSE-affiliated / UT Directorate (Chandigarh) — CBSE Secondary examination": "Chandigarh",
    "TSBSE (BSE Telangana)": "Telangana",
    "CBSE (Delhi)": "Delhi",
    "JKBOSE": "Jammu and Kashmir",
    "CBSE-affiliated / A&N Directorate of Education": "Andaman and Nicobar",
    "Board of Secondary Education, Tripura (TBSE)": "Tripura",
    "GSEB (Gujarat Secondary and Higher Secondary Education Board)": "Gujarat",
    "SEBA / ASSEB Division-I (HSLC)": "Assam",
    "BSEAP": "Andhra Pradesh",
    "KSEAB": "Karnataka",
    "MBOSE": "Meghalaya",
    "PSEB": "Punjab",
    "TSBSE (BSE Telangana) / TSBIE": "Telangana",
}

SUBJECT_ORDER = {
    "English Language & Literature": 1,
    "English": 2,
    "Mathematics": 3,
    "Science": 4,
    "Social Science": 5,
}


def clean_subject(raw):
    name = re.sub(r"\s*\([^)]*\)", "", raw or "")
    name = re.sub(r"\s+", " ", name).strip(" -–")
    return (name or (raw or "Subject").strip())[:180]


def plain_lyrics(code, sentence, full_form):
    lines = []
    if sentence:
        lines.append(sentence.strip())
    elif code:
        lines.append(code.strip())
    for piece in re.split(r"[;\n]", full_form or ""):
        piece = piece.strip(" .")
        if piece and piece not in lines:
            lines.append(piece)
    return "\n".join(lines)[:4000]


def study_notes(code, sentence, full_form, decoded, notes):
    parts = []
    head = " — ".join(bit.strip() for bit in (code, sentence) if bit and bit.strip())
    if head:
        parts.append(head)
    if decoded and decoded.strip():
        parts.append(decoded.strip())
    elif full_form and full_form.strip():
        parts.append(full_form.strip())
    if notes and notes.strip():
        parts.append(notes.strip()[:12000])
    return "\n\n".join(parts)


def load_rows(path: Path):
    book = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in book.namelist():
        root = ET.fromstring(book.read("xl/sharedStrings.xml"))
        for item in root.findall(f"{NS}si"):
            shared.append("".join(node.text or "" for node in item.iter(f"{NS}t")))
    sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    rows = defaultdict(dict)
    for cell in sheet.iter(f"{NS}c"):
        ref = cell.attrib.get("r") or ""
        column = "".join(ch for ch in ref if ch.isalpha())
        if column not in {"C", "D", "E", "F", "H", "I", "J", "K", "L", "P"}:
            continue
        row_number = int("".join(ch for ch in ref if ch.isdigit()) or "0")
        kind = cell.attrib.get("t")
        value = cell.find(f"{NS}v")
        inline = cell.find(f"{NS}is")
        if kind == "s" and value is not None and value.text:
            text = shared[int(value.text)]
        elif kind == "inlineStr" and inline is not None:
            text = "".join(node.text or "" for node in inline.iter(f"{NS}t"))
        elif value is not None and value.text:
            text = value.text
        else:
            text = ""
        rows[row_number][column] = text.strip()
    loaded = []
    for row_number in sorted(rows):
        data = rows[row_number]
        if data.get("L") in {"", "Board / Programme / Exam"} or not data.get("K"):
            continue
        loaded.append((row_number, data))
    return loaded


class Command(BaseCommand):
    help = "Load the Class 10 English mnemonic sheet. Does not generate audio."

    def handle(self, *args, **options):
        path = Path(SHEET)
        if not path.exists():
            self.stderr.write(f"Missing {path}")
            return
        loaded = load_rows(path)
        grouped = defaultdict(lambda: defaultdict(list))
        skipped = 0
        for row_number, data in loaded:
            board = BOARD_MAP.get(data.get("L", ""))
            if not board:
                skipped += 1
                self.stderr.write(f"Unmapped board on row {row_number}: {data.get('L', '')}")
                continue
            subject_name = clean_subject(data.get("K", ""))
            chapter_title = clean_heading(data.get("I") or data.get("J") or data.get("F") or "Mnemonic")[:160]
            grouped[(board, subject_name)][chapter_title].append((row_number, data))
        with transaction.atomic():
            Subject.objects.filter(source_path__startswith=PREFIX).delete()
            used_slugs = set(Subject.objects.values_list("slug", flat=True))
            used_paths = set(
                Subject.objects.exclude(source_path__isnull=True).exclude(source_path="").values_list("source_path", flat=True)
            )
            subjects = []
            for index, (board, name) in enumerate(sorted(grouped, key=lambda key: (key[0], SUBJECT_ORDER.get(key[1], 50), key[1]))):
                base = slugify(f"c10-{board}-{name}")[:160] or f"c10-{index}"
                slug = base
                n = 2
                while slug in used_slugs:
                    slug = f"{base[:150]}-{n}"
                    n += 1
                used_slugs.add(slug)
                source = f"{PREFIX}{slugify(board)}/{slugify(name) or 'subject'}"[:300]
                path_key = source
                n = 2
                while path_key in used_paths:
                    path_key = f"{source[:290]}-{n}"
                    n += 1
                used_paths.add(path_key)
                subjects.append(Subject(
                    slug=slug,
                    name=name,
                    board=board,
                    class_name="10",
                    source_path=path_key,
                    order=SUBJECT_ORDER.get(name, 50) * 100 + index,
                    video_count=0,
                ))
            Subject.objects.bulk_create(subjects, batch_size=200)
            saved = {
                (row.board, row.name): row
                for row in Subject.objects.filter(source_path__startswith=PREFIX)
            }
            chapters = []
            chapter_keys = {}
            for (board, name), chapter_map in grouped.items():
                subject = saved[(board, name)]
                for number, title in enumerate(chapter_map, start=1):
                    unit = next((data.get("J") or "" for _, data in chapter_map[title] if data.get("J")), "")
                    chapters.append(Chapter(
                        subject=subject,
                        number=number,
                        title=title,
                        summary=clean_unit(unit)[:2000],
                    ))
                    chapter_keys[(subject.id, title)] = number
            Chapter.objects.bulk_create(chapters, batch_size=400)
            saved_chapters = {
                (chapter.subject_id, chapter.number): chapter.id
                for chapter in Chapter.objects.filter(subject__source_path__startswith=PREFIX)
            }
            items = []
            for (board, name), chapter_map in grouped.items():
                subject = saved[(board, name)]
                for title, rows in chapter_map.items():
                    chapter_id = saved_chapters[(subject.id, chapter_keys[(subject.id, title)])]
                    seen_titles = set()
                    for row_number, data in rows:
                        topic = (data.get("F") or data.get("C") or "Mnemonic").strip()[:170]
                        label = topic
                        n = 2
                        while label.lower() in seen_titles:
                            label = f"{topic[:160]} ({n})"
                            n += 1
                        seen_titles.add(label.lower())
                        items.append(Item(
                            chapter_id=chapter_id,
                            title=label,
                            kind="lesson",
                            duration_seconds=0,
                            free_this_week=False,
                            lyrics=plain_lyrics(data.get("C", ""), data.get("E", ""), data.get("D", "")),
                            study_notes=study_notes(
                                data.get("C", ""),
                                data.get("E", ""),
                                data.get("D", ""),
                                data.get("H", ""),
                                data.get("P", ""),
                            ),
                            words=[],
                            source_key=f"en-{row_number}",
                        ))
            Item.objects.bulk_create(items, batch_size=400)
        self.stdout.write(self.style.SUCCESS(
            f"Imported {len(items)} mnemonics, {len(chapters)} chapters, {len(subjects)} subjects. Skipped {skipped}."
        ))
