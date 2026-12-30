from django.conf import settings
from django.db import models


class Subject(models.Model):
    slug = models.SlugField(max_length=180, unique=True)
    name = models.CharField(max_length=180)
    board = models.CharField(max_length=80, default="CBSE")
    class_name = models.CharField(max_length=20, blank=True)
    programme = models.CharField(max_length=80, blank=True)
    stream = models.CharField(max_length=80, blank=True)
    scope = models.CharField(max_length=20, blank=True)
    source_path = models.CharField(max_length=300, blank=True, null=True, unique=True)
    video_count = models.PositiveIntegerField(default=0)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]


class SyllabusDocument(models.Model):
    """Class-level syllabus page from the notes folders. One file, one row."""

    class_name = models.CharField(max_length=20, blank=True)
    board = models.CharField(max_length=80)
    scope = models.CharField(max_length=20, blank=True)
    stream = models.CharField(max_length=80, blank=True)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    source_path = models.CharField(max_length=300, unique=True)

    class Meta:
        ordering = ["class_name", "board", "stream"]


class Chapter(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="chapters")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=160)
    summary = models.TextField(blank=True)

    class Meta:
        ordering = ["number"]
        unique_together = [("subject", "number")]


class Item(models.Model):
    chapter = models.ForeignKey(Chapter, on_delete=models.CASCADE, related_name="items")
    title = models.CharField(max_length=180)
    kind = models.CharField(max_length=20, default="palace")
    duration_seconds = models.PositiveIntegerField(default=180)
    free_this_week = models.BooleanField(default=False)
    lyrics = models.TextField(blank=True)
    study_notes = models.TextField(blank=True)
    words = models.JSONField(default=list, blank=True)
    audio = models.FileField(upload_to="audio/", blank=True)
    # The sung lyrics with the scene as pictures. video_words is its clock, line by line and word by word.
    video = models.FileField(upload_to="video/", blank=True)
    video_words = models.JSONField(default=list, blank=True)
    source_key = models.CharField(max_length=40, blank=True, db_index=True)
    genre = models.CharField(max_length=40, blank=True)
    genre_bpm = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["id"]


class Star(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="stars")
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="stars")
    voice = models.CharField(max_length=40, default="original")
    style = models.CharField(max_length=40, default="pop")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("user", "item")]


class Play(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="plays")
    item = models.ForeignKey(Item, on_delete=models.CASCADE)
    position_seconds = models.FloatField(default=0)
    updated_at = models.DateTimeField(auto_now=True)


class Variant(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="variants")
    voice = models.CharField(max_length=40)
    style = models.CharField(max_length=40, default="original")
    audio = models.FileField(upload_to="variants/", blank=True)
    words = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("item", "voice", "style")]


class PalaceRequest(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    note = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)


class HookRule(models.Model):
    """One line of the "Rules and key" tab: how a memory hook has to be written."""

    order = models.PositiveIntegerField(unique=True)
    text = models.TextField()

    class Meta:
        ordering = ["order"]


class Palace(models.Model):
    """A row of the "Overview" tab. Its stops come from the tab with its name."""

    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=80)
    subjects = models.TextField(blank=True)
    spine = models.TextField(blank=True)
    walk = models.TextField(blank=True)
    route = models.TextField(blank=True)
    landmarks = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order"]


class Mnemonic(models.Model):
    """The memory hook behind an item, and the stop where it lives in its palace."""

    item = models.OneToOneField(Item, on_delete=models.CASCADE, related_name="mnemonic")
    palace = models.ForeignKey(Palace, on_delete=models.CASCADE, related_name="mnemonics")
    code = models.CharField(max_length=20, unique=True)
    wing = models.CharField(max_length=60, blank=True)
    station = models.CharField(max_length=120, blank=True)
    station_order = models.PositiveIntegerField(default=0)
    hook = models.TextField()
    remember = models.TextField(blank=True)
    decode_key = models.TextField(blank=True)
    pairs = models.JSONField(default=list, blank=True)
    understand = models.TextField(blank=True)
    explain = models.TextField(blank=True)
    gaps = models.TextField(blank=True)
    reference = models.TextField(blank=True)
    spot = models.CharField(max_length=160, blank=True)
    scene = models.TextField(blank=True)
    walk = models.TextField(blank=True)
    builds_on = models.TextField(blank=True)
    hook_type = models.CharField(max_length=40, blank=True)
    priority = models.CharField(max_length=20, blank=True)
    priority_basis = models.TextField(blank=True)
    example = models.TextField(blank=True)

    class Meta:
        ordering = ["palace__order", "station_order"]
