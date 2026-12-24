from unittest.mock import Mock, patch

import numpy as np
from django.test import SimpleTestCase, override_settings

from . import fragment_search as search, reranker
from .recording_tools import ToolError


@override_settings(SEARCH_RERANK_ENABLED=True)
class RerankingTests(SimpleTestCase):
    def setUp(self):
        self.parts = [
            {'start_ms': 0, 'end_ms': 3000, 'text': '天快黑了。大家发现钥匙丢了。'},
            {'start_ms': 3100, 'end_ms': 5000, 'text': '小周在门外捡到了它。天亮后送了回来。'},
        ]
        self.enterContext(patch.object(reranker, 'WEIGHTS', Mock(is_file=lambda: True)))
        self.enterContext(patch.object(reranker, 'TOKENIZER', Mock(is_file=lambda: True)))
        self.enterContext(patch.object(search, 'semantic_scores', return_value=[0.58, 0.42]))
        self.enterContext(patch.object(search, 'embed', side_effect=lambda texts: np.ones((len(texts), 1))))
        self.enterContext(patch.object(search, 'encode_parts', side_effect=lambda rows: [
            [0.70 if row['text'].startswith('大家发现钥匙丢了。小周') else 0.40] for row in rows]))

    def ask(self, text='谁捡到了钥匙'):
        hits, text_only = search.search_upload(text, self.parts, [[1.0], [1.0]])
        self.assertFalse(text_only)
        return [h.fragment.index for h in hits]

    def test_recover_answer_after_background_without_public_cache(self):
        before = search.temporary_vectors.cache_info()
        with patch.object(reranker, 'pair_scores', side_effect=[[0.5, -2], [-2, 3]]) as model:
            self.assertEqual(self.ask(), [1, 0])
            self.assertEqual(model.call_args.args[1][1], '大家发现钥匙丢了。小周在门外捡到了它。')
        self.assertEqual(before, search.temporary_vectors.cache_info())

    def test_windows_stop_at_recording_and_time_boundaries(self):
        a, b = [search.UploadFragment(i, p['text'], [], p['start_ms'], p['end_ms'])
                for i, p in enumerate(self.parts)]
        self.assertFalse(search.boundary_text([(object(), a), (object(), b)], 1))
        late = search.UploadFragment(1, b.text, [], 19000, 22000)
        self.assertFalse(search.boundary_text([(None, a), (None, late)], 1))

    def test_missing_or_disabled_model_keeps_original_search(self):
        with patch.object(reranker, 'pair_scores') as model:
            with override_settings(SEARCH_RERANK_ENABLED=False):
                self.assertEqual(self.ask(), [0])
            with patch.object(reranker.WEIGHTS, 'is_file', return_value=False):
                self.assertEqual(self.ask(), [0])
            model.assert_not_called()

    def test_rewrite_promotes_one_existing_upload_hit_without_caching_or_duplicates(self):
        scores = [0.54, 0.51]
        before = search.temporary_vectors.cache_info()
        with patch.object(search, 'semantic_scores', return_value=scores), \
                patch.object(reranker, 'pair_scores', side_effect=[[-1, -1.5], [-4, -4], [2, -2]]) as model:
            hits, _ = search.search_upload('麻烦帮我找找钥匙是在啥地方捡到的呀', self.parts, [[0.52], [0.60]])
        self.assertEqual([h.fragment.index for h in hits], [1, 0])
        self.assertEqual(hits[0].reason, '问句改写')
        self.assertEqual(hits[0].fragment.start_ms, 3100)
        self.assertEqual(model.call_args.args[0], '钥匙是在哪里捡到的')
        self.assertEqual(before, search.temporary_vectors.cache_info())

    def test_rewritten_question_cannot_win_without_original_support(self):
        with patch.object(reranker, 'pair_scores', return_value=[5, -3]):
            parts = [(None, search.UploadFragment(i, p['text'], [v], p['start_ms'], p['end_ms']))
                     for i, (p, v) in enumerate(zip(self.parts, [0.5, 0.99]))]
            original = [search.Hit(*parts[0], '语义匹配')]
            self.assertEqual(search.reconsider('谁捡到了啥东西', parts, [0.55, 0.2], search.encode_texts,
                                               original), original)

    def test_rewrite_failure_keeps_refined_result(self):
        with patch.object(reranker, 'pair_scores', side_effect=[[0, 0.2], [-4, -4], ToolError('offline')]), \
                patch.object(search, 'semantic_scores', return_value=[0.55, 0.52]), \
                self.assertLogs(search.logger, level='WARNING'):
            self.assertEqual(self.ask('小周捡到了啥'), [1, 0])

    def test_clear_original_result_does_not_trigger_rewrite(self):
        with patch.object(reranker, 'pair_scores', side_effect=[[0, 3], [-4, -4]]), \
                patch.object(search, 'semantic_scores', return_value=[0.55, 0.52]), \
                patch.object(search, 'reconsider') as rewrite:
            self.assertEqual(self.ask('小周捡到了啥'), [1, 0])
            rewrite.assert_not_called()

    def test_nonfinite_output_falls_back_without_losing_results(self):
        session = Mock()
        session.get_inputs.return_value = []
        session.run.return_value = [np.array([np.nan, 0.7])]
        with patch.object(reranker, 'load_model', return_value=(Mock(), session)), \
                self.assertLogs(search.logger, level='WARNING'):
            self.assertEqual(self.ask(), [0])

    def test_exact_text_and_amount_cannot_be_overridden(self):
        with patch.object(reranker, 'pair_scores', side_effect=ToolError()) as model:
            self.assertEqual(self.ask('小周在门外捡到了它')[0], 1)
            self.assertEqual(self.ask('配钥匙多少钱'), [])
            model.assert_not_called()

    def test_weak_short_question_needs_corroboration(self):
        with patch.object(search, 'semantic_scores', return_value=[0.44, 0.42]), \
                patch.object(search, 'encode_parts', side_effect=lambda rows: [[0.41]] * len(rows)), \
                patch.object(reranker, 'pair_scores', return_value=[-3, -4]):
            self.assertEqual(self.ask('谁捡的？'), [])

    def test_weak_paraphrase_needs_two_models_and_a_lead(self):
        self.parts[0]['text'] = '村里从井里打水。'
        self.parts[1]['text'] = '路边种了一棵树。'
        for scores, direct, expected in [
            ([0.48, 0.37], [-2.5, -5], [0]),
            ([0.48, 0.479], [-2.5, -5], []),
            ([0.48, 0.37], [-3, -2], []),
            ([0.38, 0.10], [-2, -6], []),
        ]:
            with self.subTest(scores=scores, direct=direct), \
                    patch.object(search, 'semantic_scores', return_value=scores), \
                    patch.object(reranker, 'pair_scores', side_effect=[direct, [-5, -5], [-5, -5]]):
                self.assertEqual(self.ask('居民靠什么解渴'), expected)

    def test_boundary_does_not_move_an_answer_to_the_next_clip(self):
        self.parts[1]['text'] = '第二天大家去植树。'
        strengths = {'大家发现钥匙丢了。': 0.71, '大家发现钥匙丢了。第二天大家去植树。': 0.80}
        with patch.object(search, 'encode_parts', side_effect=lambda rows: [
                [strengths.get(row['text'], 0.3)] for row in rows]), \
                patch.object(reranker, 'pair_scores', side_effect=[[2, -3], [-4, 3]]):
            self.assertEqual(self.ask('大家丢了什么东西'), [0])

    def test_question_at_end_of_previous_clip_is_not_the_answer(self):
        self.parts[0]['text'] = '晚饭过后。到底谁捡了钥匙？'
        self.parts[1]['text'] = '是小周，他在门口捡到的。'
        with patch.object(search, 'encode_parts', side_effect=lambda rows: [
                [0.75 if '钥匙' in row['text'] else 0.3] for row in rows]), \
                patch.object(reranker, 'pair_scores', side_effect=[[2, -3], [-4, 3]]):
            self.assertEqual(self.ask('捡到钥匙的是谁')[0], 1)

    def test_sentence_recovers_below_top_six_and_keeps_original_highlight(self):
        texts = [f'周末第{i}次去广场散步。' for i in range(6)] + ['散步后回家了。灯泡烧坏了。']
        parts = [dict(text=t, start_ms=i * 2000, end_ms=i * 2000 + 1900) for i, t in enumerate(texts)]
        with patch.object(search, 'semantic_scores', return_value=[0.53] * 6 + [0.43]), \
                patch.object(search, 'encode_parts', side_effect=lambda rows: [
                    [0.69 if row['text'] == '灯泡烧坏了。' else 0.31] for row in rows]), \
                patch.object(reranker, 'pair_scores', side_effect=[[-3] * 6 + [2], [-4] * 7]):
            hits, _ = search.search_upload('屋里怎么突然黑了', parts, [[1.]] * 7)
        self.assertEqual(hits[0].fragment.index, 6)
        self.assertEqual(hits[0].highlighted_text[1], '灯泡烧坏了。')
