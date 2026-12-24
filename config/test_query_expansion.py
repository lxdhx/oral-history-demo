from unittest.mock import patch

import numpy as np
from django.test import SimpleTestCase, override_settings

from . import fragment_search as search, query_rewrite
from .recording_tools import ToolError


class RewriteTests(SimpleTestCase):
    def test_question_keeps_details_and_limits_alternatives(self):
        self.assertEqual(query_rewrite.variants('请问一下小孩子为啥没参加第3次比赛呢'),
                         ('孩子为什么没参加第3次比赛',))
        self.assertEqual(query_rewrite.variants('请问桥梁是由谁修复的'),
                         ('桥梁是由谁修复的', '桥梁由谁修好'))

    def test_avoids_ambiguous_exclusions_and_keywords(self):
        for q in ('除了老爸还有谁去', '不要找修车的那段', '小朋友的相片', '谁开车', '去哪里报名'):
            with self.subTest(q=q):
                self.assertEqual(query_rewrite.variants(q), ())


@override_settings(SEARCH_RERANK_ENABLED=False)
class ExpansionTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(patch.object(search, 'semantic_scores', side_effect=lambda q, parts, v: [0.42] * len(parts)))
        self.enterContext(patch.object(search, 'encode_parts', side_effect=lambda rows: [[1., 0.]] * len(rows)))
        self.prompts = self.enterContext(patch('config.query_expansion.embed',
                                               side_effect=lambda texts: np.array([[0.5, 0.86]] * len(texts))))

    def ask(self, question, *texts):
        parts = [dict(text=text, start_ms=i * 2000, end_ms=i * 2000 + 1900) for i, text in enumerate(texts)]
        return search.search_upload(question, parts, [[1.]] * len(texts))[0]

    def test_indirect_clue_is_scoped_to_speaker_and_not_cached(self):
        cache = search.temporary_vectors.cache_info()
        hits = self.ask('我是否组建了家庭？', '隔壁的孙子回来了。', '前些天很忙。我的外孙女来陪我过节。')
        self.assertEqual([hit.fragment.index for hit in hits], [1])
        self.assertTrue(hits[0].indirect)
        self.assertEqual(hits[0].highlighted_text[1], '我的外孙女来陪我过节。')
        self.assertEqual(search.temporary_vectors.cache_info(), cache)

    def test_expansion_can_recover_weak_original_similarity(self):
        self.prompts.side_effect = lambda texts: np.array([[0.12, 0.99]] + [[0.57, 0.82]] * (len(texts) - 1))
        hits = self.ask('我有后代吗', '女儿问我想吃什么。')
        self.assertEqual(len(hits), 1)
        self.assertFalse(hits[0].indirect)

    def test_direct_negative_takes_priority_over_relatives(self):
        hits = self.ask('我成家了吗', '儿子来信了。', '我还没结婚。', '老同学已经结婚了。')
        self.assertEqual([h.fragment.index for h in hits], [1])
        self.assertFalse(hits[0].indirect)

    def test_do_not_infer_from_a_friend_or_hypothesis(self):
        with patch.object(search, 'semantic_scores', return_value=[0.74, 0.78]):
            self.assertFalse(self.ask('我结婚了吗', '我朋友结婚了。', '如果我结婚了，妈妈应该会很高兴。'))

    def test_specific_question_is_not_broadened(self):
        for q in ['我哪年结婚', '我有几个孩子', '我丈夫叫什么', '同学成家了吗']:
            with self.subTest(q=q):
                self.assertFalse(self.ask(q, '孙女来吃饭了。'))
        self.prompts.assert_not_called()

    def test_unavailable_expansion_keeps_baseline(self):
        self.prompts.side_effect = ToolError('offline')
        with patch.object(search, 'semantic_scores', return_value=[0.72]), self.assertLogs(search.logger):
            self.assertEqual(self.ask('我成家了吗', '我和妻子回乡了。')[0].reason, '语义匹配')
