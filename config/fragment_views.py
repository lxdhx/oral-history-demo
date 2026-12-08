from io import BytesIO
import wave

from django import forms
from django.http import FileResponse, Http404
from django.shortcuts import render
from django.views.decorators.http import require_safe

from .fragment_search import DEFAULT_RECORDING, RECORDINGS, RECORDINGS_BY_ID, find_fragments


RECORDING_CHOICES = [(recording.id, recording.title) for recording in RECORDINGS]


class FragmentSearchForm(forms.Form):
    recording = forms.ChoiceField(
        label='搜索范围', required=False, choices=[('', '全部录音'), *RECORDING_CHOICES],
        error_messages={'invalid_choice': '请从列表选择录音素材。'},
    )
    q = forms.CharField(
        label='你想找什么？', max_length=100,
        widget=forms.TextInput(attrs={'placeholder': '例如：以前居民去哪儿领米？'}),
        error_messages={'required': '请输入你想找的内容。', 'max_length': '请把问题缩短到 100 个字以内。'},
    )


def get_recording(recording_id):
    if not recording_id:
        return DEFAULT_RECORDING
    try:
        return RECORDINGS_BY_ID[recording_id]
    except KeyError as exc:
        raise Http404('没有这段录音') from exc


@require_safe
def recording_page(request, template_name):
    recording = get_recording(request.GET.get('recording'))
    return render(request, template_name, {'recording': recording, 'recordings': RECORDINGS})


@require_safe
def recording_audio(request, recording_id=None):
    recording = get_recording(recording_id)
    try:
        audio = recording.audio_path.open('rb')
    except OSError as exc:
        raise Http404('录音暂不可用') from exc
    return FileResponse(audio, content_type='audio/wav')


@require_safe
def fragment_search(request):
    scope = request.GET.get('recording', '')
    form = FragmentSearchForm(request.GET if 'q' in request.GET else None, initial={'recording': scope})
    matches = find_fragments(form.cleaned_data['q'], form.cleaned_data['recording']) if form.is_valid() else None
    selected = RECORDINGS_BY_ID.get(scope)
    if selected:
        examples = [f'想听关于{fragment.terms[0]}的那段' for fragment in selected.fragments[:2]]
    else:
        examples = ['以前居民去哪儿领米？', '怎么找到自行车漏气的地方？']
    return render(request, 'fragment_search.html', {
        'form': form, 'matches': matches, 'examples': examples,
        'searched': matches is not None, 'selected': selected,
    })


@require_safe
def fragment_audio(request, fragment_id, recording_id=None):
    recording = get_recording(recording_id)
    fragment = next((part for part in recording.fragments if part.id == fragment_id), None)
    if fragment is None:
        raise Http404('没有这个录音片段')

    output = BytesIO()
    try:
        with wave.open(str(recording.audio_path), 'rb') as source:
            rate = source.getframerate()
            start = fragment.start_ms * rate // 1000
            end = min(source.getnframes(), fragment.end_ms * rate // 1000)
            if start >= end:
                raise Http404('录音片段暂不可用')
            source.setpos(start)
            frames = source.readframes(end - start)
            with wave.open(output, 'wb') as clip:
                clip.setparams(source.getparams())
                clip.writeframes(frames)
    except (OSError, wave.Error, EOFError) as exc:
        raise Http404('录音片段暂不可用') from exc

    output.seek(0)
    return FileResponse(output, content_type='audio/wav')
