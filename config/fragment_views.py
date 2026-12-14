from django import forms
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from street_archive.audio import audio_response
from street_archive.models import Recording
from .fragment_search import find_fragments


def published_recordings():
    return Recording.objects.filter(status=Recording.Status.PUBLISHED)


class FragmentSearchForm(forms.Form):
    recording = forms.ChoiceField(
        label='搜索范围', required=False,
        error_messages={'invalid_choice': '请从列表选择录音素材。'},
    )
    q = forms.CharField(
        label='你想找什么？', max_length=100,
        widget=forms.TextInput(attrs={'placeholder': '例如：以前居民去哪儿领米？'}),
        error_messages={'required': '请输入你想找的内容。', 'max_length': '请把问题缩短到 100 个字以内。'},
    )

    def __init__(self, recordings, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['recording'].choices = [('', '全部录音')] + [(row.slug, f'{row.title} · {row.duration_label}') for row in recordings]


@never_cache
@require_safe
def recording_page(request, template_name):
    recordings = list(published_recordings())
    slug = request.GET.get('recording')
    if slug:
        recording = next((item for item in recordings if item.slug == slug), None)
        if recording is None:
            raise Http404('没有这段录音')
    else:
        recording = recordings[0] if recordings else None
    return render(request, template_name, {'recording': recording, 'recordings': recordings})


@never_cache
@require_safe
def recording_audio(request, recording_id):
    return audio_response(get_object_or_404(published_recordings(), slug=recording_id))


@never_cache
@require_safe
def fragment_search(request):
    recordings = published_recordings()
    scope = request.GET.get('recording', '')
    form = FragmentSearchForm(recordings, request.GET if 'q' in request.GET else None, initial={'recording': scope})
    matches = None
    text_only = False
    if form.is_valid():
        scope = form.cleaned_data['recording']
        candidates = recordings.filter(slug=scope) if scope else recordings
        matches, text_only = find_fragments(form.cleaned_data['q'], candidates.prefetch_related('segments'))
    selected = next((recording for recording in recordings if recording.slug == scope), None)
    examples = []
    if selected:
        examples = [f'想听关于{fragment.terms[0]}的那段' for fragment in selected.segments.all()[:2] if fragment.terms]
    elif any(recording.slug == 'east-street' for recording in recordings):
        examples.append('以前居民去哪儿领米？')
    if not selected and any(recording.slug == 'bicycle-shop' for recording in recordings):
        examples.append('怎么找到自行车漏气的地方？')
    return render(request, 'fragment_search.html', {
        'form': form, 'matches': matches, 'examples': examples,
        'searched': matches is not None, 'selected': selected, 'text_only': text_only,
    })


@never_cache
@require_safe
def fragment_audio(request, fragment_id, recording_id):
    recording = get_object_or_404(published_recordings(), slug=recording_id)
    fragment = get_object_or_404(recording.segments, slug=fragment_id)
    return audio_response(recording, fragment)
