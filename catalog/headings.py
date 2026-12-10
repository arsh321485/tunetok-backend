import re

CODE = re.compile(r"^(?:[A-Z](?:\.\d+)+|\d+(?:\.\d+)*)\s+")
UNIT = re.compile(r"^(?:Section|Unit)\s+[A-Z0-9IVX]+\s*[—–-]\s*", re.IGNORECASE)
MARKS = re.compile(r"\s*\([^)]*\bmarks\b[^)]*\)", re.IGNORECASE)


def clean_heading(value):
    """Drop syllabus codes such as A.1, C.4.1 and 5.1 from a chapter title."""
    text = CODE.sub("", (value or "").strip()).strip()
    return text or (value or "").strip()


def clean_unit(value):
    """Drop unit numbers, section letters and mark counts from a unit label."""
    text = MARKS.sub("", value or "")
    text = UNIT.sub("", text)
    text = CODE.sub("", text)
    return text.strip(" —-")
