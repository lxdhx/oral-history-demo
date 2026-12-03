from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, Http404
from django.shortcuts import render
from django.urls import path
from django.views.generic import TemplateView


def home(request):
    return render(request, 'home.html')


def demo_audio(request):
    try:
        sample = (settings.BASE_DIR / 'samples' / 'sample-zh.wav').open('rb')
    except FileNotFoundError as exc:
        raise Http404('示例录音暂不可用') from exc
    return FileResponse(sample, content_type='audio/wav')


urlpatterns = [
    path('', home, name='home'),
    path('listen/', TemplateView.as_view(template_name='listen.html'), name='listen'),
    path('transcript/', TemplateView.as_view(template_name='transcript.html'), name='transcript'),
    path('demo/sample.wav', demo_audio, name='demo_audio'),
    path('admin/', admin.site.urls),
]
