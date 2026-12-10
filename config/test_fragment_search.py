from io import BytesIO
import wave

from django.test import TestCase
from django.urls import reverse

from street_archive.models import Recording


class FragmentSearchTests(TestCase):
    def test_questions_find_the_expected_recording_fragment(self):
        examples = (
            ('以前居民去哪儿领米？', 'grain', '00:02.35'),
            ('从前去哪儿买粮食？', 'grain', '00:02.35'),
            ('粮站后来变成了什么？', 'bookshop', '00:06.75'),
            ('他童年住在哪里？', 'east-street', '00:00.00'),
        )
        for question, fragment_id, start in examples:
            with self.subTest(question=question):
                response = self.client.get(reverse('fragment_search'), {'q': question})
                self.assertContains(response, f'原录音 {start}')
                self.assertContains(response, reverse('fragment_audio', args=['east-street', fragment_id]))
                self.assertEqual(len(response.context['matches']), 1)

    def test_broad_query_can_return_multiple_fragments(self):
        response = self.client.get(reverse('fragment_search'), {'q': '粮站'})
        self.assertEqual([item.fragment.slug for item in response.context['matches']], ['grain', 'bookshop'])

    def test_unrelated_query_returns_no_results(self):
        response = self.client.get(reverse('fragment_search'), {'q': '火车站怎么走？'})
        self.assertContains(response, '没找到相关片段')
        self.assertNotContains(response, '<audio')

    def test_blank_query_displays_a_form_error(self):
        response = self.client.get(reverse('fragment_search'), {'q': '  '})
        self.assertContains(response, '请输入你想找的内容。')

    def test_search_scope_filters_recordings(self):
        search = reverse('fragment_search')
        question = {'q': '怎么找到自行车漏气的地方？'}
        for scope in ('', 'bicycle-shop'):
            response = self.client.get(search, {**question, 'recording': scope})
            self.assertEqual([(hit.recording.slug, hit.fragment.slug) for hit in response.context['matches']],
                             [('bicycle-shop', 'leak')])
        response = self.client.get(search, {**question, 'recording': 'dragon-boat'})
        self.assertContains(response, '没找到相关片段')
        response = self.client.get(search, {**question, 'recording': 'missing'})
        self.assertContains(response, '请从列表选择录音素材。')

    def test_recording_pages_keep_the_selected_source(self):
        for recording in Recording.objects.filter(is_demo=True):
            with self.subTest(recording=recording.slug):
                params = {'recording': recording.slug}
                transcript = self.client.get(reverse('transcript'), params)
                for part in recording.segments.all():
                    self.assertContains(transcript, part.text)
                self.assertContains(transcript, f'/listen/?recording={recording.slug}')
                listen = self.client.get(reverse('listen'), params)
                self.assertContains(listen, reverse('recording_audio', args=[recording.slug]))
                self.assertContains(listen, f'/search/?recording={recording.slug}')

    def test_audio_returns_the_matching_part_of_the_selected_wav(self):
        for recording in Recording.objects.filter(is_demo=True):
            full = self.client.get(reverse('recording_audio', args=[recording.slug]))
            self.assertEqual(full.status_code, 200)
            self.assertEqual(b''.join(full.streaming_content), recording.audio_path.read_bytes())
            with wave.open(str(recording.audio_path)) as original:
                rate = original.getframerate()
                self.assertAlmostEqual(recording.duration_ms, original.getnframes() * 1000 / rate, delta=1)
                for part in recording.segments.all():
                    with self.subTest(recording=recording.slug, part=part.slug):
                        response = self.client.get(reverse('fragment_audio', args=[recording.slug, part.slug]))
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.headers['Content-Type'], 'audio/wav')
                        with wave.open(BytesIO(b''.join(response.streaming_content))) as clip:
                            start = part.start_ms * rate // 1000
                            frames = part.end_ms * rate // 1000 - start
                            self.assertGreater(frames, 0)
                            self.assertEqual(clip.getnframes(), frames)
                            original.setpos(start)
                            self.assertEqual(clip.readframes(frames), original.readframes(frames))

    def test_fragment_cannot_be_played_from_the_wrong_recording(self):
        response = self.client.get(reverse('fragment_audio', args=['dragon-boat', 'grain']))
        self.assertEqual(response.status_code, 404)
