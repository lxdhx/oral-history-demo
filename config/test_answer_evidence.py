from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from . import fragment_search as search
from .recording_tools import ToolError


@override_settings(SEARCH_RERANK_ENABLED=False)
class UploadEvidenceTests(SimpleTestCase):
    def ask(self, question, *texts, interval=3000):
        parts = [dict(text=text, start_ms=i * interval, end_ms=i * interval + 2500)
                 for i, text in enumerate(texts)]
        with patch.object(search, 'semantic_scores', return_value=[0.89] * len(parts)):
            return search.search_upload(question, parts, [[1.0]] * len(parts))[0]

    def test_same_topic_is_not_an_answer(self):
        for question, sentence in [
            ('妈妈当护士当了几年？', '妈妈在医院当护士，我那年八岁。'),
            ('父亲当工人有多少年了？', '爸爸在车间当工人。妈妈在那里干了十二年。'),
            ('妈妈的工资是多少？', '妈妈的工资没说。爸爸的工资是五千元。'),
            ('这辆自行车是什么牌子？', '自行车是蓝色的，前面带个车筐。'),
            ('这把尺子有多长？', '这把尺子用了十年。'),
            ('工厂几点下班？', '工厂七点上班。'),
            ('晚会为什么取消？', '晚会为什么取消？'),
            ('面包店什么时候开门？', '水果店八点开门。'),
            ('爸爸什么时候退休？', '爸爸还在工作，妈妈去年退休了。'),
            ('爷爷干木工干了多少年？', '爷爷在1995年干木工。'),
        ]:
            with self.subTest(question=question):
                self.assertFalse(self.ask(question, sentence))

    def test_units_and_sentence_highlight(self):
        for question, answer in [
            ('包裹有多重？', '包裹重三公斤。'),
            ('围巾有多长？', '围巾长1.5米。'),
            ('这台收音机是什么牌子？', '这台收音机是海棠牌的。'),
            ('新校服是什么颜色？', '新校服是浅蓝色的。'),
            ('妈妈做护士做了几年？', '妈妈做了十二年护士。'),
            ('车间几点下班？', '车间17:30下班。'),
        ]:
            with self.subTest(question=question):
                hits = self.ask(question, '隔壁有三个人。' + answer)
                self.assertEqual(hits[0].highlighted_text[1], answer)
                self.assertFalse(hits[0].indirect)

    def test_split_answer_requires_same_recording_and_short_gap(self):
        texts = ('爸爸刚回到家。', '他晚上八点下班。')
        q = '爸爸几点下班？'
        before = search.temporary_vectors.cache_info()
        self.assertEqual([h.fragment.index for h in self.ask(q, *texts)], [1])
        self.assertFalse(self.ask(q, *texts, interval=21000))
        self.assertEqual(before, search.temporary_vectors.cache_info())
        parts = [search.UploadFragment(i, text, [], i * 3000, i * 3000 + 2500)
                 for i, text in enumerate(texts)]
        candidates = [(object(), part) for part in parts]
        hits = [search.Hit(*candidates[1], '语义匹配')]
        self.assertFalse(search.verify_hits(q, candidates, hits))

    def test_price_is_not_another_items_price(self):
        with patch.object(search, 'semantic_scores', side_effect=ToolError('offline')), \
                self.assertLogs(search.logger, level='WARNING'):
            parts = [dict(text='茶壶放在架子上，茶杯六元。茶壶十二元。', start_ms=0, end_ms=5000)]
            hits, fallback = search.search_upload('茶壶多少钱？', parts, [[1.]])
            self.assertTrue(fallback)
            self.assertEqual(hits[0].sentence, '茶壶十二元。')

    def test_query_quote_and_unknown_value_are_not_evidence(self):
        self.assertFalse(self.ask('鞋是什么牌子', '鞋是什么牌子？', '我不知道牌子是什么。'))
        self.assertTrue(self.ask('鞋子', '鞋子放在柜子里。'))
        self.assertTrue(self.ask('想听关于几本书的那段', '我买了几本书。'))

    def test_answer_existence_requires_the_requested_object(self):
        cases = [
            ('东街一共有多少户人家？', '我小时候住在东街。'),
            ('端午那天来了多少观众？', '每年一到端午，河边就挤满了人。'),
            ('老许开车开了几年？', '车一停稳，老许就从驾驶室里跳下来。'),
            ('图书车司机是不是老许的父亲？', '车一停稳，老许就从驾驶室里跳下来。'),
            ('方阿姨是不是这部电话的老板娘？', '接电话的是开店的方阿姨。'),
            ('那间小书屋有没有空调？', '小书屋里摆着三排书架。'),
        ]
        for question, sentence in cases:
            with self.subTest(question=question):
                self.assertFalse(self.ask(question, sentence))

    def test_boolean_and_relation_questions_need_explicit_evidence(self):
        self.assertTrue(self.ask('小书屋有没有空调？', '小书屋里没有空调，只有三排书架。'))
        self.assertTrue(self.ask('老许是不是我的父亲？', '老许是我的父亲，后来负责图书车。'))
        self.assertFalse(self.ask('老许是不是我的父亲？', '老许从驾驶室里跳下来。'))

    def test_yes_no_accepts_explicit_actions_and_reordered_objects(self):
        for question, sentence in [
            ('第一次报名有没有带证件？', '头一回报名，我没带证件。'),
            ('工厂有没有停水？', '昨天工厂停了水。'),
            ('有没有停水？', '昨天停水了。'),
            ('礼堂有没有风扇？', '礼堂里有两台风扇。'),
            ('老师有没有让我用电脑？', '老师连电脑都没让我用。'),
            ('我有没有收修车的费用？', '那次修车我没收费用。'),
            ('小陈是不是负责登记的人？', '登记的是值班的小陈。'),
            ('借来的相机是不是一天就得还？', '每人能借一台相机，隔三天还。'),
        ]:
            with self.subTest(question=question):
                self.assertEqual(self.ask(question, sentence)[0].sentence, sentence)

    def test_attributes_can_contradict_the_question_but_must_describe_the_subject(self):
        answer = '桌上有一只蓝色的闹钟。'
        for color in ('蓝色', '红色'):
            hits = self.ask(f'闹钟是不是{color}的？', '桌上有个红色的杯子。' + answer)
            self.assertEqual(hits[0].highlighted_text[1], answer)

    def test_boolean_requires_a_statement_about_the_requested_subject(self):
        for question, sentence in [
            ('学校有没有停水？', '隔壁工厂停了水。'),
            ('学校有没有停水？', '如果学校停了水，大家就回家。'),
            ('我有没有带证件？', '我有证件，但没带钱包。'),
            ('我有没有带证件？', '小陈带了证件。'),
            ('小陈是不是负责登记的人？', '小陈说登记的是小李。'),
            ('闹钟是不是红色的？', '红色的杯子旁边摆着闹钟。'),
            ('小李是不是老师？', '小李的父亲是老师。'),
            ('借来的相机是不是一天就得还？', '相机用了三天。'),
        ]:
            with self.subTest(question=question):
                self.assertFalse(self.ask(question, sentence))

    def test_equivalent_counters_preserve_action_and_object(self):
        for question, sentence in [
            ('上山时换了几回车？', '上山时换了两次车。'),
            ('进站查了几次票？', '进站查了三回票。'),
            ('查几次票？', '查了三回票。'),
            ('进门要经过几道闸机才能上车？', '进门要经过两道闸机。'),
            ('参观队伍有几名老师？', '参观队伍有三位老师。'),
        ]:
            with self.subTest(question=question):
                self.assertEqual(self.ask(question, sentence)[0].sentence, sentence)
        self.assertFalse(self.ask('进站查了几次票？', '进站买了两回票。'))
        self.assertFalse(self.ask('进站查了几次票？', '进站查了两回证件。'))
        self.assertFalse(self.ask('进门要经过几道闸机？', '进门要经过两道门。'))

    def test_sentence_final_ma_questions_use_relation_evidence(self):
        cases = [
            ('小卖部里的电话是夹在两个玻璃罐之间吗？',
             '电话就夹在两个罐子中间。'),
            ('侦探故事缺的是最后四页吗？',
             '最后四页叫人撕走了，连个纸角都没留下。'),
            ('爸爸是不是在本地做木工？',
             '我爸爸在外地的工地上做木工。'),
            ('这张留言是不是方奶奶写的？',
             '字是巷口卖糖的方奶奶写的。'),
            ('深色布是不是用蓝色划粉？',
             '深色布用白的，浅色布用蓝的。'),
            ('修补袖口时是不是把里面翻到外面？',
             '我把里外翻了个面，沿着原来的针脚重新缝了一圈。'),
            ('书屋钥匙是不是大家轮流保管？',
             '大家商量好，一家管一个星期。'),
            ('粮站后来是不是改成了药店？',
             '后来，粮站改成了一家书店。'),
        ]
        for question, sentence in cases:
            with self.subTest(question=question):
                hits = self.ask(question, sentence)
                self.assertEqual(hits[0].sentence, sentence)

    def test_boolean_does_not_promote_assumptions_or_related_roles(self):
        for question, sentence in [
            ('学校有没有停水？', '如果学校停了水，大家就回家。'),
            ('小花猫是不是孩子们一开始猜的动物？', '孩子们猜仓库里有一头大象。'),
            ('小李是不是老师？', '小李的父亲是老师。'),
        ]:
            with self.subTest(question=question):
                self.assertFalse(self.ask(question, sentence))

    def test_relation_question_expands_to_adjacent_object_context(self):
        parts = [
            {'start_ms': 0, 'end_ms': 2500, 'text': '县里有辆绿色的流动图书车，开到我们院子门口。'},
            {'start_ms': 2500, 'end_ms': 5000, 'text': '车一停稳，老许就从驾驶室里跳下来。'},
        ]
        with patch.object(search, 'semantic_scores', return_value=[0.86, 0.31]):
            hits, _ = search.search_upload('流动图书车是谁开的', parts, [[1.0], [1.0]])
        self.assertEqual([hit.fragment.index for hit in hits], [1])
        self.assertTrue(hits[0].indirect)
        self.assertEqual(hits[0].reason, '上下文补查')

    def test_relation_expansion_stays_inside_the_same_recording(self):
        parts = [
            {'start_ms': 0, 'end_ms': 2500, 'text': '县里有辆绿色的流动图书车。'},
            {'start_ms': 2500, 'end_ms': 5000, 'text': '老许从驾驶室里跳下来。'},
        ]
        other = [
            {'start_ms': 0, 'end_ms': 2500, 'text': '另一辆公交车的司机姓周。'},
        ]
        with patch.object(search, 'semantic_scores', return_value=[0.86, 0.31]):
            hits, _ = search.search_upload('流动图书车是谁开的', parts, [[1.0], [1.0]])
            self.assertEqual([hit.fragment.index for hit in hits], [1])
            self.assertTrue(search.search_upload('流动图书车是谁开的', other, [[1.0]])[0] == [])


class EvidencePageTests(TestCase):
    def search(self, question, recording):
        def scores(q, parts, vec):
            return [0.9 if '七点' in p.text or '驾驶室' in p.text else 0.6 for p in parts]

        with patch.object(search, 'semantic_scores', side_effect=scores):
            return self.client.get('/search/', {'q': question, 'recording': recording})

    def test_empty_and_confirmed_search(self):
        response = self.search('爸爸买的鞋是什么牌子？', 'alley-phone')
        self.assertContains(response, '足够的回答依据')
        self.assertNotContains(response, '<audio')
        response = self.search('爸爸约好几点来电？', 'alley-phone')
        self.assertContains(response, '<mark>说好了每个星期天晚上七点来电话。</mark>')
        self.assertContains(response, '时刻依据')
        self.assertContains(response, '<audio', count=1)

    def test_clue_has_its_own_label(self):
        response = self.search('谁开图书车', 'library-cart')
        self.assertContains(response, '间接线索')
        self.assertContains(response, '<details')
        self.assertContains(response, '驾驶室')
        self.assertNotContains(response, '家庭关系')
