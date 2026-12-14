from io import BytesIO, StringIO
from unittest.mock import patch
import wave

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from street_archive.models import Recording, Segment
from .fragment_search import temporary_vectors
from .recording_tools import ToolError


class FragmentSearchTests(TestCase):
    def setUp(self):
        self.enterContext(patch('config.fragment_search.semantic_scores', side_effect=ToolError('offline')))
        self.enterContext(patch('config.fragment_search.logger.warning'))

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
                self.assertContains(response, '当前仅按原文和关键词查找')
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


class HybridSearchTests(TestCase):
    def setUp(self):
        self.addCleanup(temporary_vectors.cache_clear)
        self.market = Recording.objects.get(slug='morning-market')
        self.school = Recording.objects.create(title='社区入学', status='published')
        self.part = self.school.segments.create(slug='signup', start_ms=0, end_ms=1000,
                                                text='桥头的幼儿园报名要先在网上登记。', vector=[0.90, 0.44])

    def search(self, question, scope=''):
        return self.client.get(reverse('fragment_search'), {'q': question, 'recording': scope})

    def test_new_and_demo_recordings_compete_without_duplicates(self):
        import numpy as np

        Segment.objects.filter(recording__is_demo=True).update(vector=[0.10, 0.99])
        self.market.segments.filter(slug='setup').update(vector=[0.62, 0.78])
        with patch('config.fragment_search.embed', return_value=np.array([[1., 0.], [1., 0.]])):
            response = self.search('桥头的幼儿园怎么报名？')
            hits = response.context['matches']
            self.assertEqual([h.fragment.slug for h in hits], ['signup', 'setup'])
            self.assertFalse(response.context['text_only'])
            self.part.vector = [0.1, 0.99]
            self.part.save()
            self.assertEqual(self.search(self.part.text).context['matches'][0].fragment, self.part)
            self.assertEqual(self.search('去哪里登记入园？', self.school.slug).context['matches'], [])

    def test_missing_index_can_match_paraphrases_without_writing_on_get(self):
        import numpy as np

        vectors = [[0.1, 0.99], [0.8, 0.6], [0.1, 0.99]]
        with patch('config.fragment_search.encode_parts', return_value=vectors) as encode, \
                patch('config.fragment_search.embed', return_value=np.array([[1., 0.], [1., 0.]])):
            result = self.search('船上的人靠什么信号统一动作？', 'dragon-boat')
            self.assertEqual([h.fragment.slug for h in result.context['matches']], ['drum'])
            self.assertContains(result, '语义匹配')
            self.search('队员们如何协调？', 'dragon-boat')
            encode.assert_called_once()
        self.assertFalse(Segment.objects.filter(recording__is_demo=True, vector__isnull=False).exists())

    def test_place_query_prefers_facility_over_related_action(self):
        import numpy as np

        self.part.text = '我去买邮票，碰到一个朋友。'
        self.part.save()
        place = self.school.segments.create(slug='location', start_ms=1000, end_ms=5000,
                                            text='到巷口往右拐。邮局里有卖邮票的柜台。')
        with patch('config.fragment_search.semantic_scores', return_value=[0.55, 0.44]), \
                patch('config.fragment_search.encode_parts', return_value=[[0.6, 0.8]]), \
                patch('config.fragment_search.embed', return_value=np.array([[1., 0.], [1., 0.]])):
            response = self.search('哪里能买邮票', self.school.slug)
        self.assertEqual(response.context['matches'][0].fragment, place)
        self.assertContains(response, '到巷口往右拐。<mark>邮局里有卖邮票的柜台。</mark>')

    def test_occupation_uses_the_requested_person_and_preserves_context(self):
        self.part.text = '爸爸在工厂当电工。妈妈是一名护士。下班一起回家。'
        self.part.save()
        with patch('config.fragment_search.semantic_scores', side_effect=ToolError('offline')), \
                self.assertLogs('config.fragment_search', level='WARNING'):
            response = self.search('母亲的职业是什么', self.school.slug)
            self.assertContains(response, '爸爸在工厂当电工。<mark>妈妈是一名护士。</mark>下班一起回家。')
            self.assertContains(self.search('母亲的工资是多少', self.school.slug), '没找到相关片段')

    def test_suggested_topic_survives_low_similarity(self):
        with patch('config.fragment_search.semantic_scores', return_value=[0.35, 0.2, 0.4]):
            response = self.search('想听关于桥头的那段', self.market.slug)
            self.assertEqual([h.fragment.slug for h in response.context['matches']], ['setup'])
            response = self.search('想听关于桥头幼儿园报名的那段', self.market.slug)
            self.assertEqual(response.context['matches'], [])

    def test_one_place_name_does_not_force_a_match(self):
        with patch('config.fragment_search.semantic_scores', return_value=[0.25, 0.2, 0.4]):
            result = self.search('桥头的幼儿园怎么报名？', self.market.slug)
        self.assertContains(result, '没找到相关片段')

    def test_text_fallback_also_searches_new_recordings(self):
        with patch('config.fragment_search.semantic_scores', side_effect=ToolError('offline')), \
                self.assertLogs('config.fragment_search', level='WARNING'):
            response = self.search('网上登记')
        self.assertContains(response, '语义搜索暂时不可用')
        self.assertEqual([h.fragment for h in response.context['matches']], [self.part])

    def test_index_command_skips_withdrawn_and_existing_vectors(self):
        Recording.objects.filter(pk=self.market.pk).update(status=Recording.Status.WITHDRAWN)
        with patch('street_archive.management.commands.index_recordings.encode_parts',
                   side_effect=lambda parts: [[1., 0.] for _ in parts]) as encode:
            call_command('index_recordings', stdout=StringIO())
            encode.reset_mock()
            call_command('index_recordings', stdout=StringIO())
            encode.assert_not_called()
            self.part.refresh_from_db()
            self.assertEqual(self.part.vector, [0.90, 0.44])
            published = Segment.objects.filter(recording__is_demo=True, recording__status='published')
            self.assertFalse(published.filter(vector__isnull=True).exists())
            call_command('index_recordings', rebuild=True, stdout=StringIO())
            self.part.refresh_from_db()
            self.assertEqual(self.part.vector, [1., 0.])
            self.assertFalse(self.market.segments.filter(vector__isnull=False).exists())
