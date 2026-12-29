"""Read every sheet of Rule.xlsx and work out which hook word each lyric line decodes."""

import re
from pathlib import Path

import openpyxl
from django.conf import settings

SHEET = Path(settings.BASE_DIR) / "media/syllabus/06-Class-10/Rule.xlsx"

STOP = {"a", "an", "the", "and", "of", "in", "on", "to", "is", "it", "or", "i", "my", "me", "for", "with", "by"}
CODE = re.compile(r"(?:(SCI|SST)-)?([A-Z]?\d+)-(\d+)")
STEP = re.compile(r"\s*(.+?)\s*\(([^()]*\d+-\d+[^()]*)\)\s*$")


def words_of(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower().replace("'", "").replace("’", ""))


def lyric_lines(lyrics):
    """[(section, line)] with the [Hook] and [Verse] headers taken out."""
    section, lines = "hook", []
    for raw in (lyrics or "").splitlines():
        line = raw.strip()
        header = re.fullmatch(r"\[(\w+)\]", line)
        if header:
            section = header.group(1).lower()
        elif line:
            lines.append((section, line))
    return lines


def decode_pairs(decode_key):
    """Split "Join → Combination; Split → Decomposition" into cue and answer pairs."""
    pairs = []
    # An arrow inside brackets belongs to an equation: "by heat (CaCO₃ → CaO + CO₂)".
    decode_key = re.sub(r"\([^)]*\)", lambda found: found.group().replace("→", "\0"), decode_key or "")
    for part in re.split(r";\s+|\.\s+(?=[^.;→]+→)", decode_key):
        pieces = re.split(r",\s+(?=[^,→]+→)", part) if part.count("→") > 1 else [part]
        for piece in pieces:
            if "→" not in piece:
                if pairs and piece.strip():
                    pairs[-1]["item"] += f"; {piece.strip()}"
                continue
            cue, item = piece.split("→", 1)
            pairs.append({"cue": cue.split(": ")[-1].strip(), "item": item.strip()})
    for pair in pairs:
        pair["item"] = pair["item"].replace("\0", "→")
    return pairs


def _matches(pairs, cue_words):
    found = []
    for index, pair in enumerate(pairs):
        wanted = words_of(pair["cue"])
        if not wanted:
            continue
        shared = set(wanted) & set(cue_words)
        if set(wanted) <= set(cue_words) or shared - STOP:
            found.append(index)
    return found


def line_marks(lyrics, pairs):
    """One mark per lyric line. Each verse part names the pairs it decodes and the word it starts on."""
    marks = []
    for section, line in lyric_lines(lyrics):
        parts, start = [], 0
        if section == "verse":
            for segment in line.split(";"):
                cue = segment.split(":", 1)[0] if ":" in segment else segment
                found = _matches(pairs, words_of(cue))
                if found:
                    parts.append({"from": start, "pairs": found})
                start += len(segment.split())
        marks.append({"section": section, "line": line, "parts": parts})
    return marks


def hook_tokens(pairs, hook_line):
    """Attach to each pair the positions of its cue words inside the hook."""
    tokens = [words_of(token) for token in hook_line.split()]
    used = set()
    for pair in pairs:
        wanted = [word for word in words_of(pair["cue"])]
        spots = []
        for word in wanted:
            for index, token in enumerate(tokens):
                if index not in used and index not in spots and word in token:
                    spots.append(index)
                    break
        if len(wanted) > 1:
            spots = [i for i in spots if set(tokens[i]) - STOP]
        used.update(spots)
        pair["hook"] = sorted(spots)
    return pairs


def _codes(text):
    """"SST-H2-01 to H2-05" and "SST-H5-01, H5-02" as full IDs."""
    prefix, codes = "", []
    for chunk in text.split(","):
        ends = []
        for found in CODE.finditer(chunk):
            prefix = found.group(1) or prefix
            ends.append((found.group(2), int(found.group(3))))
        if " to " in chunk and len(ends) == 2 and ends[0][0] == ends[1][0]:
            ends = [(ends[0][0], n) for n in range(ends[0][1], ends[1][1] + 1)]
        codes += [f"{prefix}-{unit}-{n:02d}" for unit, n in ends]
    return codes


def route_stops(route):
    """{ID: (wing, station, order)} from a "Palaces" route."""
    stops, wing, order = {}, "", 0
    for piece in re.split(r"→|\.\s+(?=[A-Z][a-z]+ wing:)", route):
        found = STEP.match(piece.strip().rstrip("."))
        if not found:
            raise ValueError(f"Cannot read route step: {piece!r}")
        name = found.group(1)
        head = re.match(r"([A-Z][a-z]+ wing):\s*(.+)", name)
        if head:
            wing, name = head.groups()
        for code in _codes(found.group(2)):
            order += 1
            stops[code] = (wing, name, order)
    return stops


def _table(sheet):
    rows = [[str(c).strip() if c is not None else "" for c in r] for r in sheet.iter_rows(values_only=True)]
    return [dict(zip(rows[0], row)) for row in rows[1:] if row[0] and row[0] != "Total"]


def load_book(path=SHEET):
    book = openpyxl.load_workbook(path)
    rules = [str(row[0]).strip() for row in book["Rule"].iter_rows(values_only=True) if row[0]]
    places = {row["Environment"]: row for row in _table(book["Environments"])}
    palaces, stops = [], {}
    for row in _table(book["Palaces"]):
        name = row["Memory palace"]
        place = places[name]
        route = row["Route (stations in walking order, with mnemonic IDs)"]
        palaces.append({
            "name": name,
            "subjects": place["Subjects and chapters"],
            "spine": place["Spine (what carries the chapters)"],
            "route": place["Walking route"],
            "landmarks": place["Must-have landmarks"],
            "walk": row["How to walk it"],
        })
        for code, stop in route_stops(route).items():
            stops[code] = (name, *stop)
    mnemonics = _table(book["Mnemonics"])
    problems = []
    for row in mnemonics:
        stop = stops.get(row["ID"])
        if not stop:
            problems.append(f"{row['ID']} is on no palace route")
        elif stop[0] != row["Memory palace"]:
            problems.append(f"{row['ID']} is in {row['Memory palace']} but on the {stop[0]} route")
    known = {row["ID"] for row in mnemonics}
    problems += [f"{code} is on a route but has no mnemonic" for code in stops if code not in known]
    return {"rules": rules, "palaces": palaces, "stops": stops, "mnemonics": mnemonics, "problems": problems}
