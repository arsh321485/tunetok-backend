import re

SCHOOL = {
    "5": [("english", "English", 12), ("maths", "Mathematics", 18), ("science", "Science", 16), ("social", "Social Science", 14)],
    "6": [("english", "English", 14), ("maths", "Mathematics", 20), ("science", "Science", 18), ("social", "Social Science", 16)],
    "7": [("english", "English", 16), ("maths", "Mathematics", 22), ("science", "Science", 20), ("social", "Social Science", 16)],
    "8": [("english", "English", 16), ("maths", "Mathematics", 24), ("science", "Science", 22), ("social", "Social Science", 18)],
    "9": [("english", "English Language & Literature", 18), ("maths", "Mathematics", 28), ("science", "Science", 30), ("social", "Social Science", 24)],
    "10": [
        ("english", "English Language & Literature", 20),
        ("maths", "Mathematics", 37),
        ("science", "Science", 44),
        ("social", "Social Science", 31),
    ],
    "11-science": [("english", "English", 12), ("physics", "Physics", 18), ("chemistry", "Chemistry", 16), ("maths", "Mathematics", 20)],
    "11-commerce": [("english", "English", 10), ("accounts", "Accountancy", 16), ("business", "Business Studies", 14), ("economics", "Economics", 14)],
    "11-humanities": [("english", "English", 10), ("history", "History", 14), ("geography", "Geography", 12), ("politics", "Political Science", 12)],
}

SCIENCE_10 = [
    (1, "Chemical Reactions and Equations", 5),
    (2, "Acids, Bases and Salts", 6),
    (3, "Metals and Non-metals", 5),
    (4, "Carbon and its Compounds", 7),
    (5, "Life Processes", 8),
    (6, "Control and Coordination", 5),
    (7, "How do Organisms Reproduce?", 5),
    (8, "Heredity", 3),
    (9, "Light: Reflection and Refraction", 7),
    (10, "The Human Eye and the Colourful World", 4),
    (11, "Electricity", 7),
    (12, "Magnetic Effects of Electric Current", 5),
    (13, "Our Environment", 3),
]

PHOTO_NOTES = (
    "Photosynthesis uses sunlight, water and carbon dioxide to make glucose and oxygen. "
    "Chlorophyll in the leaf traps light. In the light reaction, water splits and oxygen is released, "
    "while ATP and NADPH store energy. The Calvin cycle in the stroma uses that energy to fix carbon dioxide into sugar."
)

PHOTO_LYRICS = [
    "Sunlight on the leaf, the green begins to glow",
    "Water from the roots and CO two in the flow",
    "Split it in the light and let the oxygen go",
    "Sugar in the stroma, that's how green things grow",
]

PHOTO_WORDS = [
    {"t": 0.4, "word": "Sunlight", "stands": "Energy that starts the light reaction", "room": "Gate", "locus": "the lamp by the gate"},
    {"t": 3.2, "word": "Leaf", "stands": "The organ where photosynthesis happens", "room": "Gate", "locus": "the leaf print on the gate"},
    {"t": 6.4, "word": "Chlorophyll", "stands": "The green pigment that traps light", "room": "Living room", "locus": "the green sofa"},
    {"t": 10.0, "word": "Water", "stands": "Split during the light reaction", "room": "Kitchen", "locus": "the tap"},
    {"t": 13.2, "word": "Oxygen", "stands": "Released when water splits", "room": "Kitchen", "locus": "the open window"},
    {"t": 16.6, "word": "ATP", "stands": "Energy carrier made in the light", "room": "Study", "locus": "the battery on the desk"},
    {"t": 20.0, "word": "NADPH", "stands": "Carries hydrogen into the Calvin cycle", "room": "Study", "locus": "the notebook"},
    {"t": 24.0, "word": "Calvin", "stands": "The sugar-making cycle in the stroma", "room": "Study", "locus": "the sugar jar"},
]


def subjects_for_track(track):
    if not track:
        return []
    from django.db.models import Count

    from .models import Subject

    if track.kind == "exam":
        rows = Subject.objects.filter(programme=track.programme).annotate(chapter_count=Count("chapters"))
        return [_row(s, True, s.chapter_count) for s in rows]
    if track.kind == "school":
        imported = _imported_subjects(track, Subject, Count)
        if imported:
            return imported
        if str(track.class_name) == "10":
            rows = Subject.objects.filter(class_name="10", programme="", source_path__isnull=True).annotate(chapter_count=Count("chapters"))
            if rows:
                return [_row(s, True, s.chapter_count) for s in rows]
        key = str(track.class_name)
        if key in {"11", "12"}:
            stream = (track.stream or "science").lower()
            if stream not in {"science", "commerce", "humanities"}:
                stream = "science"
            key = f"11-{stream}"
        return [
            {"slug": f"{slug}-{key}", "name": name, "video_count": count, "chapter_count": 0, "ready": False}
            for slug, name, count in SCHOOL.get(key, SCHOOL["10"])
        ]
    return [{"slug": "programme", "name": track.programme or "Your programme", "video_count": 0, "chapter_count": 0, "ready": False}]


def _imported_subjects(track, Subject, Count):
    class_name = "open" if str(track.class_name).lower() == "open" else str(track.class_name)
    board = (track.board or "").strip()
    qs = Subject.objects.exclude(source_path__isnull=True).exclude(source_path="").filter(programme="")
    if class_name == "open" and board.upper() == "NIOS":
        qs = qs.filter(board__iexact="NIOS", class_name__in=["open", "10"])
    else:
        qs = qs.filter(class_name=class_name)
        if board:
            qs = qs.filter(board__iexact=board)
    stream = (track.stream or "").strip().lower()
    qs = qs.annotate(chapter_count=Count("chapters")).order_by("order", "name")
    rows = [row for row in qs if _matches_stream(row.stream, stream)]
    if stream:
        rows = _prefer_stream(rows, stream)
    if not rows:
        return []
    return [_row(s, s.chapter_count > 0, s.chapter_count) for s in rows]


def _matches_stream(stored, stream):
    if not stream or not stored:
        return True
    return any(part.lower().startswith(stream) for part in stored.split(","))


def _prefer_stream(rows, stream):
    chosen = {}
    for row in rows:
        key = re.sub(r"[^a-z0-9]+", "", row.name.lower().replace("&", "and"))
        current = chosen.get(key)
        if current is None or _more_specific(row, current, stream):
            chosen[key] = row
    return sorted(chosen.values(), key=lambda row: (row.order, row.name))


def _more_specific(row, current, stream):
    def specific(subject):
        return bool(subject.stream) and "," not in subject.stream and subject.stream.lower().startswith(stream)
    return specific(row) and not specific(current)


def _row(subject, ready, chapter_count=0):
    return {
        "slug": subject.slug,
        "name": subject.name,
        "video_count": subject.video_count,
        "chapter_count": chapter_count,
        "ready": ready,
    }
