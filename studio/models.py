from django.conf import settings
from django.db import models


class SongifySong(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="songs")
    title = models.CharField(max_length=160, blank=True)
    source_notes = models.TextField()
    style = models.CharField(max_length=40, default="pop")
    speed = models.CharField(max_length=40, default="study")
    voice = models.CharField(max_length=40, default="aria")
    length_label = models.CharField(max_length=40, default="verse")
    lyrics = models.TextField(blank=True)
    words = models.JSONField(default=list, blank=True)
    vtt = models.TextField(blank=True)
    audio = models.FileField(upload_to="songify/", blank=True)
    status = models.CharField(max_length=20, default="ready")
    detail = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ExamQuestion(models.Model):
    chapter = models.ForeignKey("catalog.Chapter", null=True, blank=True, on_delete=models.CASCADE, related_name="questions")
    programme = models.CharField(max_length=80, blank=True)
    prompt = models.TextField()
    marks = models.PositiveSmallIntegerField(default=3)
    likelihood = models.CharField(max_length=40, default="Often asked")
    answer = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]


class DrawEntry(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="draws")
    term_label = models.CharField(max_length=80, default="Term 2")
    timetable = models.JSONField(default=list)
    coverage = models.JSONField(default=dict)
    status = models.CharField(max_length=20, default="draft")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
