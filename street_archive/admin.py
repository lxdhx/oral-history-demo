import logging
from pathlib import Path

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.utils import unquote
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import router, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html
from django.views.decorators.http import require_POST, require_safe

from config.recording_tools import MAX_BYTES, ToolError, encode_parts, transcribe_parts, validate_wav
from .audio import audio_response
from .models import Recording, Segment

logger = logging.getLogger(__name__)


class RecordingForm(forms.ModelForm):
    class Meta:
        model = Recording
        fields = ('title', 'theme', 'description', 'audio')
        widgets = {'audio': forms.FileInput(attrs={'accept': '.wav,audio/wav'})}
        help_texts = {'audio': '16 位 PCM WAV，最长 5 分钟，最大 30 MB。请先保存为草稿。'}

    def clean_audio(self):
        audio = self.cleaned_data['audio']
        if not audio or audio.size > MAX_BYTES or Path(audio.name).suffix.lower() != '.wav':
            raise forms.ValidationError('请选择不超过 30 MB 的 WAV 录音。')
        try:
            self.instance.duration_ms = round(validate_wav(audio) * 1000)
        except ToolError as exc:
            raise forms.ValidationError(str(exc)) from exc
        finally:
            audio.seek(0)
        return audio


def player(recording, segment=None):
    if segment is None:
        url = reverse('admin:street_archive_recording_audio', args=[recording.pk])
    else:
        url = reverse('admin:street_archive_recording_clip', args=[recording.pk, segment.pk])
    return format_html('<audio controls preload="none" src="{}"></audio>', url)


class SegmentInline(admin.StackedInline):
    model = Segment
    extra = 0
    fields = ('preview', 'text')
    readonly_fields = ('preview',)
    can_delete = False
    formfield_overrides = {Segment._meta.get_field('text').__class__: {'widget': forms.Textarea(attrs={'rows': 3})}}

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return obj is not None and obj.status != Recording.Status.PUBLISHED and super().has_change_permission(request, obj)

    @admin.display(description='时间与试听')
    def preview(self, segment):
        return format_html('{} – {} 秒<br>{}', f'{segment.start_ms / 1000:.2f}', f'{segment.end_ms / 1000:.2f}',
                           player(segment.recording, segment))


@admin.register(Recording)
class RecordingAdmin(admin.ModelAdmin):
    form = RecordingForm
    change_list_template = 'admin/street_archive/recording/change_list.html'
    object_history_template = 'admin/street_archive/recording/object_history.html'
    change_form_template = 'admin/street_archive/recording/change_form.html'
    inlines = [SegmentInline]
    list_display = ('title', 'theme', 'status_badge', 'is_demo', 'published_at')
    list_filter = ('status', 'theme', 'is_demo')
    search_fields = ('title', 'description')

    @admin.display(description='状态', ordering='status')
    def status_badge(self, recording):
        return format_html('<span class="recording-status status-{}">{}</span>',
                           recording.status, recording.get_status_display())

    def has_delete_permission(self, request, obj=None):
        return False

    def get_fields(self, request, obj=None):
        if obj is None:
            return 'title', 'theme', 'description', 'audio'
        return 'title', 'theme', 'description', 'status', 'is_demo', 'published_at', 'preview'

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.status == Recording.Status.PUBLISHED:
            return self.get_fields(request, obj)
        return 'status', 'is_demo', 'published_at', 'preview'

    def get_inline_instances(self, request, obj=None):
        return super().get_inline_instances(request, obj) if obj else []

    @admin.display(description='完整录音')
    def preview(self, recording):
        return player(recording)

    def save_formset(self, request, form, formset, change):
        for segment in formset.save(commit=False):
            segment.terms = []
            segment.fallback_terms = []
            segment.vector = None
            segment.save()
        formset.save_m2m()

    def change_view(self, request, object_id, form_url='', extra_context=None):
        recording = self.get_object(request, object_id)
        context = dict(extra_context or {})
        if recording and self.has_change_permission(request, recording):
            context['workflow'] = True
            context['has_transcript'] = recording.segments.exists()
        return super().change_view(request, object_id, form_url, context)

    def changeform_view(self, request, object_id=None, form_url='', extra_context=None):
        if request.method != 'POST' or object_id is None:
            return super().changeform_view(request, object_id, form_url, extra_context)

        try:
            pk = self.model._meta.pk.to_python(unquote(object_id))
        except ValidationError:
            return super().changeform_view(request, object_id, form_url, extra_context)
        alias = router.db_for_write(self.model)
        with transaction.atomic(using=alias):
            if pk is not None:
                recording = self.get_queryset(request).using(alias).select_for_update().filter(pk=pk).first()
                if recording and recording.status == Recording.Status.PUBLISHED:
                    if not self.has_change_permission(request, recording):
                        raise PermissionDenied
                    self.message_user(request, '这段录音已发布。请先下架再修改。', messages.ERROR)
                    return redirect('admin:street_archive_recording_change', pk)
            return super().changeform_view(request, object_id, form_url, extra_context)

    def get_urls(self):
        return [
            path('<int:pk>/workflow/<str:action>/', self.admin_site.admin_view(require_POST(self.workflow)),
                 name='street_archive_recording_workflow'),
            path('<int:pk>/preview.wav', self.admin_site.admin_view(require_safe(self.play)),
                 name='street_archive_recording_audio'),
            path('<int:pk>/preview/<int:segment_id>.wav', self.admin_site.admin_view(require_safe(self.play)),
                 name='street_archive_recording_clip'),
        ] + super().get_urls()

    def play(self, request, pk, segment_id=None):
        recording = get_object_or_404(Recording, pk=pk)
        if not self.has_view_or_change_permission(request, recording):
            raise PermissionDenied
        segment = None
        if segment_id is not None:
            can_preview_clip = request.user.has_perm('street_archive.view_segment') or request.user.has_perm(
                'street_archive.change_segment')
            if not can_preview_clip:
                raise PermissionDenied
            segment = get_object_or_404(recording.segments, pk=segment_id)
        return audio_response(recording, segment)

    def workflow(self, request, pk, action):
        if action not in ('generate', 'publish', 'withdraw'):
            raise Http404
        try:
            alias = router.db_for_write(self.model)
            with transaction.atomic(using=alias):
                recording = get_object_or_404(Recording.objects.using(alias).select_for_update(), pk=pk)
                if not self.has_change_permission(request, recording):
                    raise PermissionDenied
                if action == 'generate':
                    message = self.generate(recording)
                elif action == 'publish':
                    message = self.publish(recording)
                else:
                    if recording.status != Recording.Status.PUBLISHED:
                        raise ToolError('只有已发布的录音可以下架。')
                    recording.status = Recording.Status.WITHDRAWN
                    recording.save(update_fields=['status'])
                    message = '已下架，访客无法再访问这段录音。'
                self.log_change(request, recording, message)
        except (ToolError, OSError) as exc:
            self.message_user(request, str(exc), messages.ERROR)
        except (RuntimeError, ImportError):
            logger.exception('Street archive workflow failed')
            self.message_user(request, '处理失败，请检查本机模型文件后重试。', messages.ERROR)
        else:
            self.message_user(request, message, messages.SUCCESS)
        return redirect('admin:street_archive_recording_change', pk)

    @staticmethod
    def generate(recording):
        if recording.status == Recording.Status.PUBLISHED or recording.segments.exists():
            raise ToolError('这段录音已有转写稿，请直接校对。')
        parts = transcribe_parts(recording.audio_path, recording.duration_ms / 1000)
        Segment.objects.bulk_create([
            Segment(recording=recording, slug=f'part-{index}', **part)
            for index, part in enumerate(parts, start=1)
        ])
        return '转写稿已生成。请逐段试听、校对文字并保存。'

    @staticmethod
    def publish(recording):
        if recording.status == Recording.Status.PUBLISHED:
            raise ToolError('这段录音已发布。')
        if not recording.audio_path.is_file():
            raise ToolError('找不到录音文件，无法发布。')
        segments = list(recording.segments.all())
        if not segments or any(not segment.text.strip() for segment in segments):
            raise ToolError('请先生成并保存完整的转写稿。')
        pending = [segment for segment in segments if segment.vector is None
                   and not (segment.terms or segment.fallback_terms)]
        if pending:
            for segment, vector in zip(pending, encode_parts([{'text': part.text} for part in pending])):
                segment.vector = vector
            Segment.objects.bulk_update(pending, ['vector'])
        recording.status = Recording.Status.PUBLISHED
        recording.published_at = timezone.now()
        recording.save(update_fields=['status', 'published_at'])
        return '已发布，访客现在可以试听、阅读原稿和搜索。'
