from io import BytesIO, StringIO
from unittest.mock import patch
import wave

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from street_archive.models import Recording, Segment
from .fragment_search import request_vectorizer, search_upload, temporary_vectors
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


class RequestVectorizerTests(SimpleTestCase):
    def test_reuses_text_only_inside_one_search_request(self):
        calls = []

        def vectorize(texts):
            calls.append(tuple(texts))
            return [[len(text)] for text in texts]

        cached = request_vectorizer(vectorize)
        self.assertEqual(cached(('甲句', '甲句', '乙句话')), [[2], [2], [3]])
        self.assertEqual(cached(('乙句话', '甲句')), [[3], [2]])
        self.assertEqual(calls, [('甲句', '乙句话')])

        other_request = request_vectorizer(vectorize)
        other_request(('甲句',))
        self.assertEqual(calls, [('甲句', '乙句话'), ('甲句',)])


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


class GiftSearchTests(TestCase):
    def test_story_distinguishes_gift_from_birthday_background(self):
        def search(question):
            return self.client.get(reverse('fragment_search'), {'recording': 'alley-phone', 'q': question})

        with patch('config.fragment_search.semantic_scores', return_value=[0.1] * 6 + [0.71, 0.54, 0.4] + [0.1] * 3):
            response = search('生日那天爸爸送了我什么')
            self.assertEqual([h.fragment.slug for h in response.context['matches']], ['note', 'shoes'])
            self.assertContains(response, '<mark>新鞋放在衣柜顶上。</mark>')
            self.assertContains(response, '后续补充')
            self.assertContains(search('生日那天妈妈送了我什么'), '没找到相关片段')
            self.assertEqual(search('生日那天发生了什么').context['matches'][0].fragment.slug, 'missed')

    def test_upload_follows_split_sentences_but_ignores_unrelated_and_distant_clips(self):
        parts = [{'start_ms': i * 3000, 'end_ms': i * 3000 + 2500, 'text': text} for i, text in enumerate([
            '毕业时，妈妈特意赶了回来。', '妈妈送给我一本相册。', '桌子里藏着备用钥匙。', '相册里夹着全家福。'])]
        with patch('config.fragment_search.semantic_scores', return_value=[0.8, 0.5, 0.3, 0.2]):
            hits, _ = search_upload('毕业时母亲送了我什么', parts, [[1.0]] * 4)
            self.assertEqual([h.fragment.index for h in hits], [1, 3])
            parts[3].update(start_ms=45000, end_ms=48000)
            hits, _ = search_upload('毕业时母亲送了我什么', parts, [[1.0]] * 4)
            self.assertEqual([h.fragment.index for h in hits], [1])

    def test_supplement_must_belong_to_the_same_recording(self):
        for text in ['爷爷送了我一个书包。', '书包里装着两支铅笔。']:
            recording = Recording.objects.create(title='回忆', status='published')
            recording.segments.create(slug='part', text=text, start_ms=0, end_ms=5000)
        with patch('config.fragment_search.semantic_scores', side_effect=ToolError('offline')), \
                self.assertLogs('config.fragment_search', level='WARNING'):
            response = self.client.get(reverse('fragment_search'), {'q': '爷爷送了我什么'})
        self.assertContains(response, '爷爷送了我一个书包。')
        self.assertNotContains(response, '两支铅笔')


class JudgementSearchTests(TestCase):
    def test_evidence_beats_shared_words_but_not_a_measurement_question(self):
        import numpy as np

        scores = [0.49, 0.54, 0.1, 0.71] + [0.1] * 8
        with patch('config.fragment_search.semantic_scores', return_value=scores), \
                patch('config.fragment_search.encode_parts', side_effect=lambda parts: [[0.6, 0.8]] * len(parts)), \
                patch('config.fragment_search.embed', side_effect=lambda texts: np.array([[1., 0.]] * len(texts))):
            for question in ('老师傅怎么知道有没有客人？', '师傅如何判断有人进门？', '师傅靠什么发现客人？',
                             '他听到什么才知道有人来了？'):
                with self.subTest(question=question):
                    response = self.client.get('/search/', {'recording': 'tailor-shop', 'q': question})
                    self.assertEqual([h.fragment.slug for h in response.context['matches']], ['curtain'])
                    self.assertContains(response, '<mark>风一吹，两枚铜钱碰在一起响，师傅听见动静，就知道有人进门了。</mark>')
            response = self.client.get('/search/', {'recording': 'tailor-shop', 'q': '老师傅怎么量客人的尺寸？'})
            self.assertEqual(response.context['matches'][0].fragment.slug, 'measure')

    def test_upload_compares_the_conclusion_before_ranking_sentences(self):
        import numpy as np

        parts = [{'start_ms': 0, 'end_ms': 2000, 'text': '护士听到铃声，就知道病人醒了。'},
                 {'start_ms': 2000, 'end_ms': 5000, 'text': '护士看到指示灯闪烁，就知道电池快没电了。'}]
        vectors = {'病人醒了': [0., 1.], '电池快没电了': [1., 0.]}

        def encode(rows):
            return [vectors.get(row['text'], [0.6, 0.8]) for row in rows]

        with patch('config.fragment_search.semantic_scores', return_value=[0.83, 0.45]), \
                patch('config.fragment_search.encode_parts', side_effect=encode), \
                patch('config.fragment_search.embed', side_effect=lambda texts: np.array([[1., 0.]] * len(texts))):
            hits, _ = search_upload('护士根据什么判断电量不足？', parts, [[1.]] * 2)
        self.assertEqual([h.fragment.index for h in hits], [1])
        self.assertEqual(hits[0].sentence, parts[1]['text'])

    def test_no_evidence_keeps_the_normal_semantic_result(self):
        parts = [{'start_ms': 0, 'end_ms': 2000, 'text': '地上的脚印暴露了他的行踪。'},
                 {'start_ms': 2000, 'end_ms': 4000, 'text': '大家在门口整理衣服。'}]
        with patch('config.fragment_search.semantic_scores', side_effect=[[0.63, 0.70], [0.59, 0.37]]):
            hits, _ = search_upload('大家怎么发现他来过？', parts, [[1.]] * len(parts))
        self.assertEqual([h.fragment.index for h in hits], [0])
        self.assertEqual(hits[0].sentence, '')

    def test_text_only_checks_the_event_and_preserves_exact_phrases(self):
        parts = [{'start_ms': i * 3000, 'end_ms': i * 3000 + 2500, 'text': text} for i, text in enumerate([
            '看到乌云，就知道快下雨了。', '听到响声，我也不知道快下雨了。', '听到汽笛，才知道船靠岸了。',
            '谁知道快下雨了？'])]
        with patch('config.fragment_search.semantic_scores', side_effect=ToolError('offline')), \
                self.assertLogs('config.fragment_search', level='WARNING'):
            hits, text_only = search_upload('你怎么知道快下雨了？', parts, [[1.]] * len(parts))
            self.assertTrue(text_only)
            self.assertEqual([h.fragment.index for h in hits], [0])
            parts.append({'start_ms': 13000, 'end_ms': 15000, 'text': '你怎么知道快下雨了？'})
            hits, _ = search_upload('你怎么知道快下雨了？', parts, [[1.]] * len(parts))
            self.assertEqual(hits[0].reason, '原文匹配')
