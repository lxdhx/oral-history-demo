from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import wave

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from .models import Recording


class ArchiveWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.admin = users.create_superuser('archive-editor')
        cls.staff = users.create_user('other-staff', is_staff=True)

    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(self.settings(MEDIA_ROOT=Path(folder)))
        self.client.force_login(self.admin)
        self.visitor = Client()

    def upload(self, filename='street.wav', valid=True):
        wav = BytesIO()
        with wave.open(wav, 'wb') as audio:
            audio.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
            audio.writeframes(bytes(8000 * 2))
        return self.client.post(reverse('admin:street_archive_recording_add'), {
            'title': '石桥边的老茶摊', 'theme': '旧街记忆', 'description': '测试录音',
            'audio': SimpleUploadedFile(filename, wav.getvalue() if valid else b'not a WAV'),
            '_continue': '1',
        })

    def test_upload_rejects_invalid_wav(self):
        response = self.upload(valid=False)
        self.assertContains(response, '无法读取这个文件')
        self.assertFalse(Recording.objects.filter(is_demo=False).exists())

    def test_uploaded_recording_can_be_corrected_published_and_withdrawn(self):
        response = self.upload()
        self.assertEqual(response.status_code, 302)
        recording = Recording.objects.get(is_demo=False)
        self.assertEqual(recording.status, Recording.Status.DRAFT)
        self.assertEqual(recording.duration_ms, 1000)
        self.assertTrue(recording.audio_path.is_file())
        slug = recording.slug
        detail = reverse('admin:street_archive_recording_change', args=[recording.pk])
        private_audio = reverse('admin:street_archive_recording_audio', args=[recording.pk])
        public_audio = reverse('recording_audio', args=[slug])
        listen = reverse('listen')
        transcript = reverse('transcript')
        search = reverse('fragment_search')

        def workflow(action):
            return reverse('admin:street_archive_recording_workflow', args=[recording.pk, action])

        self.assertContains(self.client.get(detail), '生成转写稿')
        self.assertEqual(self.client.get(workflow('generate')).status_code, 405)
        self.assertEqual(self.visitor.get(private_audio).status_code, 302)
        staff_browser = Client()
        staff_browser.force_login(self.staff)
        self.assertEqual(staff_browser.get(private_audio).status_code, 403)
        self.assertEqual(staff_browser.post(workflow('generate')).status_code, 403)
        audio = self.client.get(private_audio)
        self.assertEqual(audio.status_code, 200)
        audio.close()
        self.assertContains(self.client.post(workflow('publish'), follow=True), '请先生成并保存完整的转写稿')
        self.assertNotContains(self.visitor.get(listen), recording.title)
        self.assertEqual(self.visitor.get(transcript, {'recording': slug}).status_code, 404)
        self.assertEqual(self.visitor.get(public_audio).status_code, 404)

        parts = [{'start_ms': 100, 'end_ms': 700, 'text': '以前桥头有个茶坛。'}]
        with patch('street_archive.admin.transcribe_parts', return_value=parts) as transcribe:
            self.assertContains(self.client.post(workflow('generate'), follow=True), '转写稿已生成')
            transcribe.assert_called_once_with(recording.audio_path, 1.0)
        segment = recording.segments.get()
        private_clip = reverse('admin:street_archive_recording_clip', args=[recording.pk, segment.pk])
        public_clip = reverse('fragment_audio', args=[slug, segment.slug])
        response = self.client.get(private_clip)
        self.assertEqual(response.status_code, 200)
        with wave.open(BytesIO(b''.join(response.streaming_content))) as audio:
            self.assertEqual(audio.getnframes(), 4800)
        self.assertEqual(self.visitor.get(public_clip).status_code, 404)
        self.assertContains(self.client.get(detail), private_clip)

        corrected = '以前桥头有个茶摊，天刚亮就烧水。'
        form_data = {
            'title': recording.title, 'theme': recording.theme, 'description': recording.description,
            'segments-TOTAL_FORMS': '1', 'segments-INITIAL_FORMS': '1', 'segments-MIN_NUM_FORMS': '0',
            'segments-MAX_NUM_FORMS': '0', 'segments-0-id': str(segment.pk), 'segments-0-text': corrected,
            '_continue': '1',
        }
        response = self.client.post(detail, form_data)
        self.assertEqual(response.status_code, 302)
        segment.refresh_from_db()
        self.assertEqual(segment.text, corrected)
        self.assertContains(self.client.post(workflow('generate'), follow=True), '这段录音已有转写稿')

        with patch('street_archive.admin.encode_parts', return_value=[[1.0]]) as encode:
            self.assertContains(self.client.post(workflow('publish'), follow=True), '已发布，访客现在可以试听')
            encode.assert_called_once_with([{'text': corrected}])
        self.assertContains(self.visitor.get(listen), recording.title)
        self.assertContains(self.visitor.get(transcript, {'recording': slug}), corrected)
        audio = self.visitor.get(public_audio)
        self.assertEqual(audio.status_code, 200)
        self.assertIn('no-store', audio.headers['Cache-Control'])
        audio.close()
        self.assertEqual(self.visitor.head(public_clip).status_code, 200)
        with patch('config.fragment_search.semantic_scores', return_value=[0.85]) as find:
            result = self.visitor.get(search, {'q': '茶摊什么时候开始准备？', 'recording': slug})
            self.assertContains(result, corrected)
            self.assertContains(result, public_clip)
            find.assert_called_once()
            self.assertEqual(find.call_args.args[:2], ('茶摊什么时候开始准备？', [segment]))
            self.assertEqual(find.call_args.args[1][0].vector, [1.0])

        self.assertContains(self.client.post(detail, {**form_data, 'title': '不应保存'}, follow=True), '请先下架再修改')
        recording.refresh_from_db()
        self.assertEqual(recording.title, form_data['title'])
        self.assertContains(self.client.post(workflow('withdraw'), follow=True), '已下架，访客无法再访问这段录音')
        self.assertNotContains(self.visitor.get(listen), recording.title)
        self.assertEqual(self.visitor.get(transcript, {'recording': slug}).status_code, 404)
        self.assertEqual(self.visitor.get(public_audio).status_code, 404)
        self.assertEqual(self.visitor.get(public_clip).status_code, 404)
        self.assertContains(self.visitor.get(search, {'q': corrected, 'recording': slug}), '请从列表选择录音素材')
        with patch('config.fragment_search.semantic_scores', side_effect=lambda q, parts, vectorize: [0.1] * len(parts)):
            all_results = self.visitor.get(search, {'q': corrected}).context['matches']
        self.assertNotIn(slug, [hit.recording.slug for hit in all_results])

        revised = '桥头的茶摊每天六点开始烧水。'
        response = self.client.post(detail, {**form_data, 'segments-0-text': revised})
        self.assertEqual(response.status_code, 302)
        segment.refresh_from_db()
        self.assertEqual(segment.text, revised)
        self.assertIsNone(segment.vector)
        with patch('street_archive.admin.encode_parts', return_value=[[0.5]]) as encode:
            self.assertEqual(self.client.post(workflow('publish')).status_code, 302)
            encode.assert_called_once_with([{'text': revised}])
        self.assertContains(self.visitor.get(transcript, {'recording': slug}), revised)

    def test_republishing_a_demo_indexes_segments_with_keywords(self):
        demo = Recording.objects.get(slug='east-street')
        self.client.post(reverse('admin:street_archive_recording_workflow', args=[demo.pk, 'withdraw']))
        texts = [{'text': part.text} for part in demo.segments.all()]
        with patch('street_archive.admin.encode_parts', return_value=[[1.0]] * len(texts)) as encode:
            self.client.post(reverse('admin:street_archive_recording_workflow', args=[demo.pk, 'publish']))
            encode.assert_called_once_with(texts)
        demo.refresh_from_db()
        self.assertEqual(demo.status, Recording.Status.PUBLISHED)
        self.assertFalse(demo.segments.filter(vector__isnull=True).exists())

    def test_withdrawn_demo_is_inaccessible_via_legacy_links(self):
        demo = Recording.objects.get(slug='east-street')
        response = self.client.post(reverse('admin:street_archive_recording_workflow', args=[demo.pk, 'withdraw']))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.visitor.get(reverse('demo_audio')).status_code, 404)
        self.assertEqual(self.visitor.get(reverse('legacy_fragment_audio', args=['grain'])).status_code, 404)
        self.assertNotContains(self.visitor.get(reverse('home')), demo.title)
