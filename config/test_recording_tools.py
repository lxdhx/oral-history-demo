from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import wave

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase
from django.urls import reverse

from .fragment_search import temporary_vectors
from .recording_tools import ToolError


PARTS = [{'start_ms': 250, 'end_ms': 750, 'text': '早市五点开始摆摊。'}]


def wav_upload():
    audio = BytesIO()
    with wave.open(audio, 'wb') as output:
        output.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
        output.writeframes(b'\x01\x00' * 8000)
    return SimpleUploadedFile('早市.wav', audio.getvalue(), content_type='audio/wav')


class RecordingToolTests(SimpleTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Path(directory.name)
        settings = self.settings(
            RECORDING_TOOL_ROOT=self.store,
            SESSION_ENGINE='django.contrib.sessions.backends.signed_cookies',
        )
        settings.enable()
        self.addCleanup(settings.disable)
        self.url = reverse('recording_tool')

    def upload(self):
        with patch('config.recording_tool_views.transcribe', return_value=(PARTS, [[1.0]])):
            return self.client.post(self.url, {'action': 'upload', 'audio': wav_upload()}, follow=True)

    def test_upload_search_and_clip(self):
        result = self.upload()
        self.assertContains(result, '完整转写稿')
        self.assertContains(result, '早市五点开始摆摊。')
        token = result.context['token']
        with patch('config.fragment_search.semantic_scores', return_value=[0.82]):
            result = self.client.post(self.url, {'action': 'search', 'q': '几点出摊？'})
        self.assertContains(result, '语义匹配')
        self.assertContains(result, '原录音 00:00.25')
        clip_url = reverse('tool_clip', args=[token, 0])
        self.assertContains(result, clip_url)
        result = self.client.get(clip_url)
        self.assertEqual(result.status_code, 200)
        with wave.open(BytesIO(b''.join(result.streaming_content))) as clip:
            self.assertEqual(clip.getnframes(), 4000)
            self.assertEqual(clip.readframes(4000), b'\x01\x00' * 4000)

    def test_upload_search_finds_the_right_sentence_without_caching_private_text(self):
        import numpy as np

        parts = [{'start_ms': 0, 'end_ms': 300, 'text': '爸爸回家了。'},
                 {'start_ms': 300, 'end_ms': 950, 'text': '那是前年。我爸爸在车间当电工,白天上班。'}]
        with patch('config.recording_tool_views.transcribe', return_value=(parts, [[0.52], [0.45]])):
            upload = self.client.post(self.url, {'action': 'upload', 'audio': wav_upload()}, follow=True)
        cache = temporary_vectors.cache_info()
        with patch('config.fragment_search.embed', return_value=np.ones((2, 1))), \
                patch('config.fragment_search.encode_parts', return_value=[[0.75]]):
            result = self.client.post(self.url, {'action': 'search', 'q': '父亲的工作是什么'})
        self.assertEqual(temporary_vectors.cache_info(), cache)
        self.assertContains(result, '职业线索')
        self.assertContains(result, '那是前年。<mark>我爸爸在车间当电工,白天上班。</mark>')
        self.assertContains(result, reverse('tool_clip', args=[upload.context['token'], 1]), count=2)
        self.assertEqual([hit.fragment.index for hit in result.context['results']], [1])
        other = Client().post(self.url, {'action': 'search', 'q': '父亲的工作是什么'})
        self.assertNotContains(other, '车间')

    def test_existing_upload_keeps_text_search_when_model_is_unavailable(self):
        self.upload()
        with patch('config.fragment_search.embed', side_effect=ToolError('offline')), \
                self.assertLogs('config.fragment_search', level='WARNING'):
            result = self.client.post(self.url, {'action': 'search', 'q': '五点开始'})
        self.assertContains(result, '仅按转写文字查找')
        self.assertContains(result, '原文匹配')

    def test_recording_is_private_to_session_and_can_be_cleared(self):
        token = self.upload().context['token']
        for name, args in [('tool_audio', [token]), ('tool_clip', [token, 0])]:
            url = reverse(name, args=args)
            self.assertEqual(Client().get(url).status_code, 404)
        response = self.client.post(self.url, {'action': 'clear'}, follow=True)
        self.assertIsNone(response.context['token'])
        self.assertEqual(self.client.get(reverse('tool_audio', args=[token])).status_code, 404)
        self.assertFalse(list(self.store.iterdir()))

    def test_invalid_wav_does_not_replace_existing_result(self):
        token = self.upload().context['token']
        bad_wav = SimpleUploadedFile('bad.wav', b'not an audio file', content_type='audio/wav')
        result = self.client.post(self.url, {'action': 'upload', 'audio': bad_wav})
        self.assertContains(result, '无法读取这个文件')
        self.assertEqual(result.context['token'], token)
        self.assertEqual(len(list(self.store.iterdir())), 2)

    def test_new_upload_replaces_previous_result(self):
        original = self.upload().context['token']
        token = self.upload().context['token']
        self.assertNotEqual(original, token)
        self.assertEqual(self.client.get(reverse('tool_audio', args=[original])).status_code, 404)
        self.assertEqual({path.stem for path in self.store.iterdir()}, {token})
