from django.contrib import admin
from django.shortcuts import render
from django.urls import path
from django.views.decorators.cache import never_cache

from .fragment_views import fragment_audio, fragment_search, published_recordings, recording_audio, recording_page
from .recording_tool_views import recording_tool, tool_audio


@never_cache
def home(request):
    recordings = published_recordings()
    featured = recordings.filter(slug='east-street').first()
    segment_count = sum(recording.segments.count() for recording in recordings)
    duration_seconds = sum(recording.duration_seconds for recording in recordings)
    minutes, seconds = divmod(duration_seconds, 60)
    return render(request, 'home.html', {
        'recordings': recordings, 'recording_count': recordings.count(),
        'segment_count': segment_count,
        'total_duration': f'{minutes}分{seconds:02d}秒',
        'featured': featured,
        'excerpt': featured.segments.filter(slug='grain').first() if featured else None,
    })


urlpatterns = [
    path('', home, name='home'),
    path('listen/', recording_page, {'template_name': 'listen.html'}, name='listen'),
    path('transcript/', recording_page, {'template_name': 'transcript.html'}, name='transcript'),
    path('search/', fragment_search, name='fragment_search'),
    path('tools/', recording_tool, name='recording_tool'),
    path('tools/audio/<slug:upload_id>.wav', tool_audio, name='tool_audio'),
    path('tools/audio/<slug:upload_id>/<int:index>.wav', tool_audio, name='tool_clip'),
    path('demo/recordings/<slug:recording_id>.wav', recording_audio, name='recording_audio'),
    path('demo/recordings/<slug:recording_id>/<slug:fragment_id>.wav', fragment_audio, name='fragment_audio'),
    path('demo/fragments/<slug:fragment_id>.wav', fragment_audio, {'recording_id': 'east-street'}, name='legacy_fragment_audio'),
    path('demo/sample.wav', recording_audio, {'recording_id': 'east-street'}, name='demo_audio'),
    path('admin/', admin.site.urls),
]
