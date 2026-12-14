from io import BytesIO
import json
import logging
from pathlib import Path
import re
from threading import Lock
from time import time
from uuid import uuid4
import wave

from django import forms
from django.conf import settings
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_safe

from .fragment_search import format_time, search_upload
from .recording_tools import MAX_BYTES, ToolError, transcribe, validate_wav

KEY = 'recording_tool_upload'
RETENTION_SECONDS = 24 * 60 * 60
PROCESSING = Lock()
logger = logging.getLogger(__name__)


class UploadForm(forms.Form):
    audio = forms.FileField(label='选择录音', widget=forms.ClearableFileInput(attrs={'accept': '.wav,audio/wav'}),
                            error_messages={'required': '请选择一个 WAV 录音文件。'})

    def clean_audio(self):
        audio = self.cleaned_data['audio']
        if Path(audio.name).suffix.lower() != '.wav' or audio.size > MAX_BYTES:
            raise forms.ValidationError('请选择不超过 30 MB 的 WAV 文件。')
        return audio


def store():
    return Path(getattr(settings, 'RECORDING_TOOL_ROOT', Path(settings.BASE_DIR) / 'media' / 'recording-tools'))


def paths(token):
    return store() / f'{token}.wav', store() / f'{token}.json'


def remove(token):
    if token and re.fullmatch('[0-9a-f]{32}', token):
        for path in paths(token):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                logger.warning('Could not remove a recording tool file', exc_info=True)


def expire_uploads():
    cutoff = time() - RETENTION_SECONDS
    for item in store().iterdir():
        if item.suffix in ('.wav', '.json') and re.fullmatch('[0-9a-f]{32}', item.stem):
            try:
                if item.stat().st_mtime < cutoff:
                    item.unlink()
            except OSError:
                continue


def current(request):
    token = request.session.get(KEY)
    if not token or not re.fullmatch('[0-9a-f]{32}', token):
        return None, None
    audio, data = paths(token)
    try:
        if data.stat().st_mtime < time() - RETENTION_SECONDS or not audio.is_file():
            return token, None
        return token, json.loads(data.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return token, None


def display_part(part, index):
    return {**part, 'index': index, 'time_label': format_time(part['start_ms'])}


@never_cache
@require_http_methods(['GET', 'POST'])
def recording_tool(request):
    token, job = current(request)
    form = UploadForm()
    error = ''
    action = request.POST.get('action') if request.method == 'POST' else None
    if action in ('upload', 'clear'):
        if action == 'clear':
            request.session.pop(KEY, None)
            remove(token)
            return redirect('recording_tool')
        form = UploadForm(request.POST, request.FILES)
        if form.is_valid():
            if not PROCESSING.acquire(blocking=False):
                error = '正在处理另一段录音，请稍后再试。'
            else:
                upload = form.cleaned_data['audio']
                new_token = uuid4().hex
                audio, data = paths(new_token)
                try:
                    store().mkdir(parents=True, exist_ok=True)
                    expire_uploads()
                    with audio.open('xb') as destination:
                        for chunk in upload.chunks():
                            destination.write(chunk)
                    duration = validate_wav(audio)
                    parts, vectors = transcribe(audio, duration)
                    data.write_text(json.dumps({'title': upload.name, 'parts': parts, 'vectors': vectors}, ensure_ascii=False),
                                    encoding='utf-8')
                    request.session[KEY] = new_token
                    remove(token)
                    return redirect('recording_tool')
                except ToolError as exc:
                    remove(new_token)
                    error = str(exc)
                except Exception:
                    remove(new_token)
                    logger.exception('Recording tool upload failed')
                    error = '处理失败，请确认录音可以播放，并检查本机模型是否配置完整。'
                finally:
                    PROCESSING.release()
    question = ''
    results = None
    text_only = False
    transcript = []
    if job:
        transcript = [display_part(part, index) for index, part in enumerate(job['parts'])]
        if action == 'search':
            question = request.POST.get('q', '').strip()
            if not question or len(question) > 100:
                error = '请输入 1 到 100 个字符的查询。'
            else:
                try:
                    results, text_only = search_upload(question, job['parts'], job['vectors'])
                except ToolError as exc:
                    error = str(exc)
                except Exception:
                    logger.exception('Recording tool search failed')
                    error = '搜索暂不可用，请检查本地语义搜索模型。'
    return render(request, 'recording_tool.html', {
        'form': form, 'title': job['title'] if job else '', 'transcript': transcript,
        'question': question, 'results': results, 'text_only': text_only,
        'error': error, 'token': token if job else None,
    })


@never_cache
@require_safe
def tool_audio(request, upload_id, index=None):
    token, job = current(request)
    if not job or token != upload_id:
        raise Http404
    audio, _ = paths(token)
    if index is None:
        try:
            return FileResponse(audio.open('rb'), content_type='audio/wav')
        except FileNotFoundError as exc:
            raise Http404 from exc
    if index >= len(job['parts']):
        raise Http404
    part = job['parts'][index]
    clip = BytesIO()
    try:
        with wave.open(str(audio), 'rb') as source, wave.open(clip, 'wb') as destination:
            rate = source.getframerate()
            start = part['start_ms'] * rate // 1000
            end = min(source.getnframes(), (part['end_ms'] * rate + 999) // 1000)
            if start >= end:
                raise Http404
            source.setpos(start)
            destination.setparams(source.getparams())
            destination.writeframes(source.readframes(end - start))
    except (OSError, wave.Error, EOFError) as exc:
        raise Http404 from exc
    clip.seek(0)
    return FileResponse(clip, content_type='audio/wav')
