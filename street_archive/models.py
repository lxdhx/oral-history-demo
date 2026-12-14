from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db import models

from config.fragment_search import format_time


def audio_filename(instance, filename):
    return f'street-archive/{uuid4().hex}.wav'


def recording_slug():
    return uuid4().hex


class Recording(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', '草稿'
        PUBLISHED = 'published', '已发布'
        WITHDRAWN = 'withdrawn', '已下架'

    slug = models.SlugField(max_length=64, unique=True, default=recording_slug, editable=False)
    title = models.CharField('标题', max_length=100)
    theme = models.CharField('主题', max_length=60)
    description = models.TextField('简介', max_length=500)
    status = models.CharField('状态', max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    audio = models.FileField('录音文件', upload_to=audio_filename, blank=True)
    sample_filename = models.CharField(max_length=100, blank=True)
    is_demo = models.BooleanField('合成演示', default=False)
    duration_ms = models.PositiveIntegerField(default=0)
    published_at = models.DateTimeField('发布时间', null=True, blank=True)

    class Meta:
        ordering = ['pk']
        verbose_name = '街巷素材'
        verbose_name_plural = '街巷素材'

    def __str__(self):
        return self.title

    @property
    def duration_seconds(self):
        return (self.duration_ms + 500) // 1000

    @property
    def duration_label(self):
        minutes, seconds = divmod(self.duration_seconds, 60)
        return f'{minutes:02d}:{seconds:02d}'

    @property
    def audio_path(self):
        if self.sample_filename:
            return Path(settings.BASE_DIR) / 'samples' / self.sample_filename
        return Path(self.audio.path)


class Segment(models.Model):
    recording = models.ForeignKey(Recording, related_name='segments', on_delete=models.CASCADE)
    slug = models.SlugField(max_length=64)
    start_ms = models.PositiveIntegerField('开始时间（毫秒）')
    end_ms = models.PositiveIntegerField('结束时间（毫秒）')
    text = models.TextField('转写文字', max_length=2000)
    terms = models.JSONField(default=list, blank=True)
    fallback_terms = models.JSONField(default=list, blank=True)
    vector = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ['start_ms', 'pk']
        constraints = [models.UniqueConstraint(fields=['recording', 'slug'], name='archive_unique_segment')]
        verbose_name = '转写片段'
        verbose_name_plural = '转写片段'

    @property
    def time_label(self):
        return format_time(self.start_ms)
