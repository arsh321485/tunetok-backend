"""The scene as a video: one moving picture for each lyric line, cut on the song's own clock.

Pictures come from OpenAI. Lyrics and names are drawn here, so they are always spelled right.
"""

import base64
import hashlib
import subprocess
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from catalog.palace_book import decode_pairs, hook_tokens

from .song_scenes import LABEL_RIGHT, STYLE, shots_for

MODEL = "gpt-image-2.6-flare"
W, H, FPS = 1280, 720, 25
LIME, WHITE, SOFT = (200, 245, 90), (255, 255, 255), (196, 198, 206)
FONTS = "C:/Windows/Fonts"
FADE = 0.36


def font(size, bold=True):
    return ImageFont.truetype(f"{FONTS}/{'segoeuib' if bold else 'seguisb'}.ttf", size)


def pictures(client, row, verses, cache):
    """The wide shot first. The line shots are drawn from it, so people and places stay the same."""
    prompts = shots_for(row, verses)

    def draw(prompt, wide=None):
        path = cache / f"{hashlib.sha1(f'{MODEL}|{STYLE}|{prompt}'.encode()).hexdigest()[:16]}.jpg"
        if not path.exists():
            options = {"model": MODEL, "size": "1536x864", "quality": "medium", "output_format": "jpeg"}
            if wide:
                with wide.open("rb") as reference:
                    made = client.images.edit(
                        image=reference, **options,
                        prompt=f"{STYLE} A new picture in the same drawing style, with the same people and objects as the reference where they appear. Scene: {prompt}",
                    )
            else:
                made = client.images.generate(prompt=f"{STYLE} Scene: {prompt}", **options)
            path.write_bytes(base64.b64decode(made.data[0].b64_json))
        return path

    wide = draw(prompts[0])
    with ThreadPoolExecutor(3) as pool:
        return [wide, *pool.map(lambda prompt: draw(prompt, wide), prompts[1:])]


def _wrap(tokens, face, width):
    rows, row, used = [], [], 0
    for index, token in enumerate(tokens):
        size = face.getlength(token + " ")
        if row and used + size > width:
            rows.append(row)
            row, used = [], 0
        row.append((index, token, used))
        used += size
    return [*rows, row]


def caption(tokens, now):
    """The lyric line, with sung words white and the word being sung lime."""
    layer = Image.new("RGBA", (W, H))
    pen = ImageDraw.Draw(layer)
    size = 56
    while len(rows := _wrap(tokens, font(size), W - 120)) > 2:
        size -= 4
    face = font(size)
    top = H - 34 - len(rows) * int(size * 1.25)
    for number, row in enumerate(rows):
        left = (W - (row[-1][2] + face.getlength(row[-1][1]))) / 2
        for index, token, at in row:
            colour = LIME if index == now else WHITE if index < now else SOFT
            pen.text((left + at, top + number * size * 1.25), token, font=face, fill=colour, stroke_width=4, stroke_fill=(8, 10, 6))
    return layer


def label(pairs, right=False):
    """"Sword → Garibaldi" on a dark card in a top corner."""
    layer = Image.new("RGBA", (W, H))
    pen = ImageDraw.Draw(layer)
    big, small = font(46), font(36, bold=False)
    top = 34
    for pair in pairs:
        rows = _wrap(pair["item"].split(), small, 600)[:3]
        texts = [" ".join(token for _, token, _ in row) for row in rows]
        width = max(big.getlength(pair["cue"]), *(small.getlength(text) for text in texts)) + 56
        height = 78 + 46 * len(texts)
        left = W - 36 - width if right else 36
        pen.rounded_rectangle((left, top, left + width, top + height), 22, fill=(14, 20, 8, 226), outline=(*LIME, 255), width=3)
        pen.text((left + 28, top + 8), pair["cue"], font=big, fill=LIME)
        for number, text in enumerate(texts):
            pen.text((left + 28, top + 66 + 46 * number), text, font=small, fill=WHITE)
        top += height + 14
    return layer


def card(small_text, big_text):
    """Title and closing words."""
    layer = Image.new("RGBA", (W, H))
    pen = ImageDraw.Draw(layer)
    size = 64
    while len(rows := _wrap(big_text.split(), font(size), W - 200)) > 2:
        size -= 4
    face, kicker = font(size), font(36, bold=False)
    height = 80 + len(rows) * size * 1.25
    top = H - 60 - height
    pen.text((W / 2, top), small_text, font=kicker, fill=LIME, anchor="ma", stroke_width=3, stroke_fill=(8, 10, 6))
    for number, row in enumerate(rows):
        pen.text((W / 2, top + 54 + number * size * 1.25), " ".join(t for _, t, _ in row), font=face, fill=WHITE, anchor="ma", stroke_width=4, stroke_fill=(8, 10, 6))
    return layer


def _split(layer):
    data = np.asarray(layer, dtype=np.float32)
    ys, xs = np.nonzero(data[..., 3])
    box = (ys.min(), ys.max() + 1, xs.min(), xs.max() + 1)
    data = data[box[0]:box[1], box[2]:box[3]]
    return data[..., 2::-1], data[..., 3:] / 255, box


def _lay(frame, layer, strength=1.0, drop=0):
    colour, alpha, (top, bottom, left, right) = layer
    top, bottom = top + drop, bottom + drop
    if top < 0 or bottom > H:
        return
    area = frame[top:bottom, left:right]
    area += (colour - area) * alpha * strength


def _camera(picture, progress, move, pulse):
    """A slow push, pull or pan across the picture."""
    height, width = picture.shape[:2]
    ease = progress * progress * (3 - 2 * progress)
    zoom, x, y = [
        (1.01 + 0.10 * ease, 0.5, 0.42), (1.11, 0.40 + 0.20 * ease, 0.42),
        (1.12 - 0.10 * ease, 0.5, 0.42), (1.11, 0.60 - 0.20 * ease, 0.42),
    ][move % 4]
    scale = W / width * zoom * (1 + pulse)
    dx = np.clip(W / 2 - x * width * scale, W - width * scale, 0)
    dy = np.clip(H / 2 - y * height * scale, H - height * scale, 0)
    return cv2.warpAffine(picture, np.float32([[scale, 0, dx], [0, scale, dy]]), (W, H), flags=cv2.INTER_LINEAR)


def make_video(client, row, timeline, audio, dest, cache):
    marks, length, beat = timeline["marks"], timeline["duration"], 60 / timeline["bpm"]
    pairs = hook_tokens(decode_pairs(row["Decode key"]), marks[0]["line"])
    verses = [mark["line"] for mark in marks if mark["section"] == "verse"]
    stills = [cv2.imread(str(path)) for path in pictures(client, row, verses, cache)]
    if any(still is None for still in stills):
        raise RuntimeError(f"{row['ID']}: a picture could not be read")

    # One shot for the title, one for each line and one to walk on.
    shots, verse = [(0.0, stills[0], None)], 0
    for mark in marks:
        if mark["section"] == "verse":
            verse += 1
        shots.append((mark["t"] - 0.1, stills[verse if mark["section"] == "verse" else 0], mark))
    close = marks[-1]["end"] + 0.1
    shots.append((close, stills[0], None))
    ends = [shot[0] for shot in shots[1:]] + [length]
    walk = row["Palace walk (follows the song)"].rsplit("Leave (hook):", 1)[-1].strip().rstrip(".")
    title = _split(card(f"{row['Memory palace']} · Stop {row['Stop']}", row["Spot"]))
    closing = _split(card(row["Topic"], walk[:1].upper() + walk[1:]))
    captions = {(i, w): _split(caption(mark["line"].split(), w)) for i, mark in enumerate(marks) for w in range(len(mark["words"]))}
    labels = {(i, n): _split(label([pairs[p] for p in part["pairs"]], mark["line"] in LABEL_RIGHT)) for i, mark in enumerate(marks) for n, part in enumerate(mark["parts"])}
    shade = np.ones((H, 1, 1), np.float32)
    shade[int(H * 0.62):, 0, 0] = np.linspace(1, 0.3, H - int(H * 0.62))
    dots = np.random.default_rng(5).uniform(size=(26, 4))

    dest.parent.mkdir(parents=True, exist_ok=True)
    encoder = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "30", "-pix_fmt", "yuv420p",
         "-g", str(FPS * 2), "-threads", "3", "-c:a", "aac", "-b:a", "128k", "-t", f"{length:.3f}", "-movflags", "+faststart", str(dest)],
        stdin=subprocess.PIPE)
    for number in range(int(length * FPS)):
        time = number / FPS
        at = max(i for i, shot in enumerate(shots) if shot[0] <= time)
        begin, still, mark = shots[at]
        pulse = 0.007 * np.exp(-7 * (time % (2 * beat)))

        def view(i, when):
            return _camera(shots[i][1], np.clip((when - shots[i][0]) / (ends[i] + FADE - shots[i][0]), 0, 1), i, pulse)

        frame = view(at, time).astype(np.float32)
        since = time - begin
        if at and since < FADE:
            old = view(at - 1, time).astype(np.float32)
            frame = old + (frame - old) * (since / FADE)
        for x, y, size, speed in dots:
            height = (y - time * (0.02 + 0.03 * speed)) % 1
            cv2.circle(frame, (int((x + 0.01 * np.sin(time + 9 * y)) * W), int(height * H)), 1 + int(2 * size), (190, 240, 255), -1, cv2.LINE_AA)
        frame *= shade
        if mark:
            line = at - 1
            word = max(0, sum(entry["t"] <= time for entry in mark["words"]) - 1)
            _lay(frame, captions[(line, word)])
            live = [n for n, part in enumerate(mark["parts"]) if mark["words"][part["from"]]["t"] <= time + 0.04]
            if live:
                shown = time + 0.04 - mark["words"][mark["parts"][live[-1]]["from"]]["t"]
                _lay(frame, labels[(line, live[-1])], min(1, shown / 0.2), int(18 * max(0, 1 - shown / 0.25)))
        else:
            _lay(frame, closing if at else title, min(1, max(0.0, since) / 0.4) if at else 1)
        encoder.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
    encoder.stdin.close()
    if encoder.wait():
        raise RuntimeError(f"{row['ID']}: ffmpeg could not write the video")
    return dest.stat().st_size
