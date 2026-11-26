from django.contrib import admin
from django.http import HttpResponse
from django.urls import path


def home(request):
    return HttpResponse('''<!doctype html><html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>社区口述史录音馆</title></head>
<body style="max-width:40rem;margin:5rem auto;padding:0 1.5rem;font-family:system-ui,sans-serif;line-height:1.7">
<h1>社区口述史录音馆</h1><p>本地开发环境已启动。这是网站的起始页。</p>
<p><a href="/admin/">进入 Django 后台</a></p></body></html>''')


urlpatterns = [path('', home, name='home'), path('admin/', admin.site.urls)]
