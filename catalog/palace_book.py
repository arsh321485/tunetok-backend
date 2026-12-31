"""Read every tab of the memory palaces workbook and work out which hook word each lyric line decodes."""

import re
from pathlib import Path

import openpyxl

SHEET = Path(__file__).parents[1] / "media/syllabus/06-Class-10/Class 10 memory palaces - all in one.xlsx"

STOP = {"a", "an", "the", "and", "of", "in", "on", "to", "is", "it", "or", "i", "my", "me", "for", "with", "by"}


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


def _stem(word):
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _matches(pairs, cue_words):
    """Pairs whose cue is in these words. A cue that only shares a word gives way to a better match."""
    heard = {_stem(word) for word in cue_words}
    scores = {}
    for index, pair in enumerate(pairs):
        wanted = {_stem(word) for word in words_of(pair["cue"])}
        shared = wanted & heard
        if wanted <= STOP and cue_words[0] not in words_of(pair["cue"]):
            continue  # A cue such as "A" or "In" only counts as the first word.
        if wanted and (wanted == shared or shared - STOP):
            scores[index] = len(shared) / len(wanted)
    best = max(scores.values(), default=0)
    return [index for index, score in scores.items() if score == best]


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
        elif marks:
            for index, token in enumerate(line.split()):
                found = [n for n, pair in enumerate(pairs) if set(words_of(pair["cue"])) & set(words_of(token))]
                if found and (not parts or parts[-1]["pairs"] != found):
                    parts.append({"from": index, "pairs": found})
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


def _table(sheet):
    rows = [[str(c).strip() if c is not None else "" for c in r] for r in sheet.iter_rows(values_only=True)]
    return [dict(zip(rows[0], row)) for row in rows[1:] if row[0] and row[0] != "Total"]


def _wing(row):
    """The campus has a History wing and a Politics wing, and a walk never mixes them."""
    if row["Memory palace"] != "University campus":
        return ""
    return "History wing" if row["Chapter"].startswith("History") else "Politics wing"


def load_book(path=SHEET):
    """Overview, Rules and key, then one tab per palace with its mnemonics in walking order."""
    book = openpyxl.load_workbook(path, data_only=True)
    palaces = _table(book["Overview"])
    rules = [str(row[0]).strip() for row in book["Rules and key"].iter_rows(min_row=2, values_only=True) if row[0]]
    mnemonics, problems = [], []
    tabs = set(book.sheetnames) - {"Overview", "Rules and key"}
    for palace in palaces:
        name = palace["Memory palace"]
        if name not in tabs:
            problems.append(f"There is no tab for {name}")
            continue
        tabs.discard(name)
        stops = _table(book[name])
        if [int(row["Stop"]) for row in stops] != list(range(1, len(stops) + 1)):
            problems.append(f"The stops in {name} are not numbered 1 to {len(stops)}")
        for row in stops:
            row["Memory palace"] = name
            row["Wing"] = _wing(row)
            problems += [f"{row['ID']} has no {column}" for column, value in row.items() if not value and column != "Wing"]
        mnemonics += stops
    problems += [f"The tab {name} is not on the Overview" for name in tabs]
    codes = [row["ID"] for row in mnemonics]
    problems += [f"{code} is used twice" for code in set(codes) if codes.count(code) > 1]
    return {"rules": rules, "palaces": palaces, "mnemonics": mnemonics, "problems": problems}
