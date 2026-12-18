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
        self.enterContext(patch.object(search, 'embed', return_value=np.ones((2, 1))))
        self.enterContext(patch.object(search, 'encode_parts', return_value=[[0.40], [0.70]]))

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
                patch.object(search, 'encode_parts', return_value=[[0.41], [0.42]]), \
                patch.object(reranker, 'pair_scores', return_value=[-3, -4]):
            self.assertEqual(self.ask('谁捡的？'), [])
