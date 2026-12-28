from dataclasses import dataclass
from functools import lru_cache
import logging
import re
from unicodedata import normalize

from django.conf import settings

from . import answer_evidence, query_expansion, query_rewrite, reranker
from .answer_evidence import FAMILY
from .recording_tools import QUERY_PREFIX, ToolError, embed, encode_parts

logger = logging.getLogger(__name__)
MIN_SIMILARITY = 0.50
MIN_CONCLUSION_SIMILARITY = 0.55
MAX_RESULTS = 5


def format_time(milliseconds):
    minutes, remaining = divmod(milliseconds, 60_000)
    seconds, millis = divmod(remaining, 1_000)
    return f'{minutes:02d}:{seconds:02d}.{millis // 10:02d}'


@dataclass(frozen=True)
class Hit:
    recording: object
    fragment: object
    reason: str
    sentence: str = ''
    indirect: bool = False
    evidence: str = ''

    @property
    def highlighted_text(self):
        return self.fragment.text.partition(self.sentence) if self.sentence else (self.fragment.text, '', '')


def normalize_query(text):
    return ''.join(char for char in normalize('NFKC', text).casefold() if char.isalnum())


def encode_texts(texts):
    return encode_parts([{'text': text} for text in texts])


temporary_vectors = lru_cache(maxsize=4)(encode_texts)


def request_vectorizer(vectorize):
    """只在当前搜索请求内复用同一句文字的向量，不跨请求保存内容。"""
    cache = {}

    def encode(texts):
        texts = tuple(texts)
        missing = tuple(dict.fromkeys(text for text in texts if text not in cache))
        if missing:
            for text, vector in zip(missing, vectorize(missing), strict=True):
                cache[text] = vector
        return [cache[text] for text in texts]

    return encode


@dataclass(frozen=True)
class UploadFragment:
    index: int
    text: str
    vector: list
    start_ms: int
    end_ms: int
    terms: tuple = ()
    fallback_terms: tuple = ()

    @property
    def time_label(self):
        return format_time(self.start_ms)


def fragment_vectors(fragments, vectorize):
    import numpy as np

    # 新装或旧库可能还没建索引。按原稿内容缓存，访客请求不写数据库。
    missing = tuple(part.text for part in fragments if not part.vector)
    temporary = iter(vectorize(missing)) if missing else iter(())
    return np.asarray([part.vector or next(temporary) for part in fragments], dtype=np.float32)


def semantic_scores(question, fragments, vectorize):
    vectors = fragment_vectors(fragments, vectorize)
    # 同时比较检索指令和用户原句，取两次余弦相似度的平均值。
    queries = embed([QUERY_PREFIX + question, question])
    scores = vectors @ queries.mean(axis=0)
    return scores.tolist()


def bigrams(text):
    return {text[i:i + 2] for i in range(len(text) - 1)}


def question_type(query):
    if re.search(r'多少钱|几块钱|多少元|(?:工资|薪水|票价|价格)(?:是|有)?多少', query):
        return '金额'
    if re.search(r'职业|什么工作|工作是(什么|啥)|(?:做|干)(?:什么|啥)的|谋生|哪一行|哪行', query):
        return '职业'
    if PLACE_WORDS.search(query):
        return '地点'
    if JUDGEMENT_QUESTION.search(query):
        return '判断依据'
    if re.search(r'(?:送|赠|收到|收下|给我买|给我准备|给我带).{0,5}(?:什么|啥)(?:礼物|东西|惊喜)?[呢呀啊吗]?$'
                 r'|礼物是(?:什么|啥)|(?:生日|送的|给我的)礼物$', query):
        return '礼物'
    return ''


PLACE_WORDS = re.compile(r'哪里|哪儿|什么地方|什么位置|在哪|哪能|哪有|何处')
JUDGEMENT_QUESTION = re.compile(
    r'(?:(?:怎么(?:样)?|如何|怎样)(?:才能|能|才|会)?|(?:凭|靠|根据|通过|从|听到|看到|听见|看见)什么.{0,8}?)'
    r'(?:知道|判断|发现|辨别|看出|认出|确定)(?:出|了)?')
CLUES = {
    '判断依据': re.compile(
        r'(?:听见|听到|听着|看见|看到|闻到|摸到|发现|根据|凭|靠|通过|一听|一看|声音|动静|气味|迹象|响)'
        r'.{0,24}?(?:知道|判断出?|发现|辨别出?|认出|看出|确定|说明|表明)(?P<result>[^，,。！？]+)'),
    '地点': re.compile(
        r'(?:[里内上旁边下口外前后楼站店街路村巷]|附近|对面)[，,]?(?:以前|原来|现在|曾经|还|就|新)?'
        r'(?:有|设|装了|放着|摆着|可以|能)|位于|就在|放在|挂在|坐落在|开在'),
    '职业': re.compile(
        r'从事|任职|担任|(?:是|当)(?:一名|一个|个|位)|(?:当|做|干)(?!什么|啥)了?[^,，。！？]{2,8}(?:[,，。！？]|$)'
        r'|工作|上班|为生|谋生|开店|经营'),
    '金额': answer_evidence.MONEY,
}


GIFT_ACTION = re.compile(
    r'(?:送给|送了|送我|赠给|赠送|给我买了|给我带了|给我准备了|收到了?|礼物是)(?:给)?(?:我|他|她)?'
    r'(?:一[份件本个双只盒套条张支把袋枚块台封])?([^,，。！？]{1,12})')
PLACED_ITEM = re.compile(r'(?:^|[,，。])([^,，。！？]{1,8}?)(?:放在|摆在|藏在|搁在|放到了)')
OCCASION = re.compile(r'生日|过年|新年|春节|毕业|结婚|纪念日|礼物|惊喜')


def nearby(candidates, index, direction):
    recording, part = candidates[index]
    for step in range(1, 4):
        other = index + direction * step
        if not 0 <= other < len(candidates):
            break
        source, neighbor = candidates[other]
        gap = neighbor.start_ms - part.end_ms if direction > 0 else part.start_ms - neighbor.end_ms
        if source is not recording or gap > 15000:
            break
        yield other, neighbor


def gift_sentences(query, candidates, scores):
    person = next((group for group in FAMILY if any(name in query for name in group)), ())
    occasion = OCCASION.search(query.replace('礼物', '').replace('惊喜', ''))
    evidence = {}
    for index, (_, part) in enumerate(candidates):
        for sentence in re.findall(r'[^。！？\n]+[。！？]?', part.text):
            action = GIFT_ACTION.search(sentence)
            item = action or PLACED_ITEM.search(sentence)
            if not item or re.search(r'什么|啥|哪里|去哪|？', sentence):
                continue
            # 自动转写可能把人物、祝福和物品切成几个短片段。
            previous = [p.text for _, p in nearby(candidates, index, -1)]
            context = ''.join(reversed(previous)) + part.text
            if not action and not OCCASION.search(context):
                continue
            if person:
                lead = context[:context.rfind(sentence) + item.start()]
                nearest = max(FAMILY, key=lambda group: max(lead.rfind(name) for name in group))
                if person != nearest or not any(name in lead for name in person):
                    continue
            if occasion and occasion.group() not in context:
                continue
            if not (person or occasion):
                if scores is not None and scores[index] < 0.40:
                    continue
                if scores is None and not (bigrams(query) & bigrams(normalize_query(context))):
                    continue
            evidence[index] = (sentence, item.group(1))
            if action:
                break
    return evidence


def gift_detail(candidates, index, item):
    # 后文必须再次提及该物品并交代其中的内容，不能只凭相邻就推荐。
    noun = re.sub(r'^(?:新的?|旧的?|那只|这个|一个|这份)', '', item)
    if not noun:
        return None
    for other, part in nearby(candidates, index, 1):
        for sentence in re.findall(r'[^。！？\n]+[。！？]?', part.text):
            if noun in sentence and re.search(r'[里内中].{0,6}[装塞藏放夹有包]', sentence):
                return other, sentence
    return None


def judgement_target(query):
    match = JUDGEMENT_QUESTION.search(query)
    target = query[match.end():].rstrip('呢吗呀啊')
    target = re.sub(r'^有没有', '有', target)
    return target if len(target) >= 2 else ''


def supporting_sentences(query, candidates, scores, vectorize, kind, target):
    if kind not in CLUES:
        return {}
    person = next((group for group in FAMILY if any(name in query for name in group)), ())
    if kind == '判断依据':
        if not target:
            return {}
        topic = bigrams(target)
    else:
        topic = PLACE_WORDS.sub(' ', query)
        topic = bigrams(re.sub(r'可以|以前|之前|后来|现在|原来|当时|什么|请问|放在|挂在|摆在|多少钱', ' ', topic))
    sentences = []
    for index, (_, part) in enumerate(candidates):
        for sentence in re.findall(r'[^。！？\n]+[。！？]?', part.text):
            clue = CLUES[kind].search(sentence)
            if not clue:
                continue
            if target:
                if re.search(r'怎么|如何|怎样|不知|没(?:有)?(?:听|看|发现)|无法判断|[?？]', sentence):
                    continue
                result = normalize_query(clue['result'])
                if result and (scores is not None or topic & bigrams(result)):
                    sentences.append((index, sentence, result))
                continue
            if kind == '职业' and person and not any(name in sentence for name in person):
                continue
            shared = topic & bigrams(normalize_query(sentence))
            if kind == '地点' and not shared:
                continue
            if shared or (kind == '职业' and person) or (scores is not None and scores[index] >= MIN_SIMILARITY):
                sentences.append((index, sentence, ''))

    evidence = {}
    if not sentences:
        return evidence
    if scores is not None:
        import numpy as np

        # 限制单次重排的句子数，避免长录音库产生过多临时向量。
        if len(sentences) > 64:
            sentences.sort(key=lambda item: scores[item[0]], reverse=True)
            sentences = sentences[:64]
        if target:
            # 先比较要判断的事情，避免同一人物谈到别的事也被当成依据。
            conclusions = vectorize(tuple(result for _, _, result in sentences))
            agreement = np.asarray(conclusions, dtype=np.float32) @ embed([target])[0]
            sentences = [item for item, score in zip(sentences, agreement, strict=True)
                         if score >= MIN_CONCLUSION_SIMILARITY]
            if not sentences:
                return {}
        vectors = vectorize(tuple(text for _, text, _ in sentences))
        similarities = np.asarray(vectors, dtype=np.float32) @ embed([QUERY_PREFIX + query, query]).mean(axis=0)
    else:
        similarities = [0.0] * len(sentences)
    for (index, sentence, _), similarity in zip(sentences, similarities, strict=True):
        if scores is not None and max(similarity, scores[index]) < (0.36 if kind == '地点' else 0.42):
            continue
        if index not in evidence or similarity > evidence[index][0]:
            evidence[index] = (float(similarity), sentence)
    return evidence


def boundary_text(candidates, index):
    current = candidates[index][1]
    previous = next(nearby(candidates, index, -1), None)
    sentences = r'[^。！？\n]+[。！？]?'
    first = re.search(sentences, current.text)
    if not previous or not first:
        return ''
    ending = re.findall(sentences, previous[1].text)
    return ending[-1][-64:] + first.group()[:96] if ending else ''


def sentence_matches(candidates, order, vectorize, query_vector):
    import numpy as np

    # 按原稿顺序编码，同一批公开录音换个问题仍能复用向量。个人录音传入的是无缓存函数。
    rows = []
    for i in sorted(order[:64]):
        sentences = re.findall(r'[^。！？!?\n]+[。！？!?]?', candidates[i][1].text)
        if len(sentences) > 1:
            rows.extend((i, text) for text in sentences[:4] if len(normalize_query(text)) >= 4)
    if not rows:
        return {}
    vectors = vectorize(tuple(text for _, text in rows))
    similarities = np.asarray(vectors, dtype=np.float32) @ query_vector
    best = {}
    for (i, text), score in zip(rows, similarities, strict=True):
        if i not in best or score > best[i][0]:
            best[i] = (float(score), text)
    return best


def supported_leader(query, part, scores, top, direct, sentences):
    """弱匹配只在整段和重排都选中同一段，且与其他段有差距时放行。"""
    if len(top) < 2 or len(query) < 5 or direct[0] < -4:
        return False
    i = top[0]
    margin = direct[0] - max(direct[1:])
    gap = scores[i] - scores[top[1]]
    if margin <= 0 or gap < 0.01:
        return False
    # 已有同名人、地或其他字面线索时，不能只凭话题相似降低门槛。
    if bigrams(query) & bigrams(normalize_query(part.text)):
        return False
    sentence_score = sentences.get(i, (scores[i], ''))[0]
    threshold = MIN_SIMILARITY - min(0.04, gap * 0.6 + 0.012 * margin)
    return scores[i] >= threshold and (sentence_score >= 0.44 or gap >= 0.04)


def context_choice(question, query, candidates, scores, vectorize, query_vector, top, best,
                   direct_score, allow_fallback, sentences):
    import numpy as np

    # 跨段复查仍限前六段，另补重排看好的弱候选及其下文。
    top = top[:6]
    expand = direct_score >= 0 and scores[best] < MIN_SIMILARITY
    if expand and best not in top:
        top.append(best)
    following = next(nearby(candidates, best, 1), None)
    if expand and following and following[0] not in top:
        top.append(following[0])
    windows = [boundary_text(candidates, i) for i in top]
    passages = [window or candidates[i][1].text.split('。')[0] + '。' for i, window in zip(top, windows)]
    vectors = np.asarray(vectorize(tuple(passages)), dtype=np.float32)
    context = vectors @ query_vector
    joined = reranker.pair_scores(question, passages)

    order = sorted(range(len(top)), key=joined.__getitem__, reverse=True)
    for pos in order if expand else order[:1]:
        gain = context[pos] - scores[top[pos]]
        if not windows[pos] or context[pos] < 0.50 or gain < 0.04 or joined[pos] < 0:
            continue
        if joined[pos] > direct_score or (expand and gain >= 0.10 and joined[pos] >= direct_score - 1):
            # 前段末句可能已经给出答案，也可能只是提出问题，后者仍要播放下文。
            if best == top[pos] - 1 and direct_score >= 0:
                strength, sentence = sentences.get(best, (scores[best], candidates[best][1].text))
                if (strength >= 0.50 and windows[pos].startswith(sentence[-64:])
                        and not sentence.rstrip().endswith(('?', '？'))):
                    return best, max(joined)
            return top[pos], max(joined)
    if allow_fallback and len(top) > 1:
        first, second = np.argsort(-context)[:2]
        if (3 <= len(query) <= 4 and windows[first] and scores[top[first]] >= 0.40
                and context[first] >= 0.38 and (top[first] == best or context[first] - context[second] >= 0.05)):
            return top[first], max(joined)
        if first == 0 and best == top[0] and scores[best] >= 0.48 and context[first] >= 0.50:
            return best, max(joined)
    return None, max(joined)


def refine(question, query, candidates, scores, vectorize, ranked, evidence):
    """返回原问的排序，以及是否需要用改写复查。"""
    order = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)
    query_vector = embed([QUERY_PREFIX + question, question]).mean(axis=0)
    sentences = sentence_matches(candidates, order, vectorize, query_vector)
    sentence_order = sorted(sentences, key=lambda i: 0.6 * sentences[i][0] + 0.4 * scores[i], reverse=True)
    top = order[:6]
    top.extend(i for i in sentence_order[:3] if i not in top)
    if not ranked and len(query) >= 5:
        top = list(dict.fromkeys(top + order[:12]))[:12]
    direct = reranker.pair_scores(question, [candidates[i][1].text for i in top])
    best_score = max(direct)
    best = top[direct.index(best_score)]
    baseline = [hit for _, _, hit in ranked]
    if evidence and best_score < 3.0:
        return baseline, True

    strong_sentence = sentences.get(best, (0, ''))[0] >= 0.55
    direct_ok = best_score >= 0 and scores[best] >= (0.40 if strong_sentence else 0.45)
    index, context_score = context_choice(question, query, candidates, scores, vectorize, query_vector,
                                          top, best, best_score, not ranked and not direct_ok, sentences)
    # 原问已有明确的重排结果或跨段依据时，不能让更宽泛的近义词覆盖它。
    if index is not None:
        recheck = context_score < 1 and not direct_ok
    else:
        recheck = not direct_ok or (best != top[0] and best_score - direct[0] < 0.4)
    reason = '上下文线索'
    if index is None and direct_ok:
        index = best
        reason = '语义重排'
    if index is None and not evidence and supported_leader(
            query, candidates[top[0]][1], scores, top, direct, sentences):
        index = top[0]
        reason = '语义互证'
    if index is None:
        if (ranked and ranked[0][1] in top and scores[top[0]] < 0.55
                and max(best_score, context_score) < -2.0):
            return [], True
        return baseline, True

    recording, part = candidates[index]
    existing = next((hit for _, i, hit in ranked if i == index), None)
    strength, sentence = sentences.get(index, (0, ''))
    if strength >= max(0.50, scores[index] + 0.04) and not (existing and existing.sentence):
        primary = Hit(recording, part, '单句语义匹配', sentence)
    else:
        primary = existing or Hit(recording, part, reason)
    return [primary] + [hit for _, i, hit in ranked if i != index], recheck


def reconsider(query, candidates, scores, vectorize, hits):
    if hits and hits[0].sentence:
        return hits
    forms = query_rewrite.variants(query)
    if not forms:
        return hits

    import numpy as np

    vectors = fragment_vectors([p for _, p in candidates], vectorize)
    questions = embed([text for form in forms for text in (QUERY_PREFIX + form, form)])
    alternatives = vectors @ questions.reshape(len(forms), 2, -1).mean(axis=1).T
    combined = 0.5 * np.asarray(scores) + 0.5 * alternatives.mean(axis=1)
    pool = np.argsort(-combined, kind='stable')[:4].tolist()
    current = None
    if hits:
        current = next(i for i, (_, p) in enumerate(candidates) if p is hits[0].fragment)
        if current not in pool:
            pool.append(current)

    # 仅用最后一种改写做一次小范围重排，原问法也必须支持新片段。
    direct = reranker.pair_scores(forms[-1], [candidates[i][1].text for i in pool])
    strength = max(direct)
    best = pool[direct.index(strength)]
    if best == current or scores[best] < 0.40 or combined[best] < 0.45:
        return hits
    lead = strength - max((d for i, d in zip(pool, direct) if i != best), default=0)
    if strength < 0 and not (best == pool[0] and combined[best] >= 0.52
                             and strength >= -2 and lead >= 0.5):
        return hits
    if current is not None:
        consistent = scores[best] > scores[current] and (alternatives[best] > alternatives[current]).all()
        if lead < 0.4 and not (consistent and lead > 0):
            return hits
        if combined[best] < combined[current] - 0.04 and alternatives[best, -1] <= alternatives[current, -1]:
            return hits
    recording, part = candidates[best]
    existing = next((h for h in hits if h.fragment is part), None)
    primary = Hit(recording, part, '问句改写', existing.sentence if existing else '')
    return [primary] + [h for h in hits if h.fragment is not part]


def find_fragments(question, recordings):
    candidates = [(row, part) for row in recordings for part in row.segments.all()]
    return rank_fragments(question, candidates, vectorize=temporary_vectors)


def search_upload(question, parts, vectors):
    # 私人原稿和句子向量仅在当前请求中使用，不进公开素材的进程缓存。
    candidates = [(None, UploadFragment(i, part['text'], vector, part['start_ms'], part['end_ms']))
                  for i, (part, vector) in enumerate(zip(parts, vectors, strict=True))]
    return rank_fragments(question, candidates, vectorize=encode_texts)


def rank_fragments(question, candidates, *, vectorize):
    hits, text_only = retrieve(question, candidates, vectorize=vectorize)
    if not hits:
        return [], text_only
    request = answer_evidence.parse(normalize_query(question))
    verified = verify_hits(question, candidates, hits, request)
    if verified or not request or request.kind != '人物':
        return verified, text_only
    expanded = expand_relation_context(question, candidates, hits)
    if not expanded:
        return [], text_only
    return verify_hits(question, candidates, expanded, request), text_only


RELATION_WORDS = re.compile(
    r'谁|谁是|哪位|什么人|哪个人|由|为|负责|管理|保管|接听|接待|驾驶|开车|开的|开了|司机|'
    r'师傅|老师傅|请问|告诉我|想知道|一下|吗|呢|呀|啊')


def relation_focus(question):
    """提取对象词，不绑定某个对象或某种关系。"""
    normalized = answer_evidence.standardize(question)
    prefix = re.split(r'谁|哪位|什么人|哪个人', normalized, maxsplit=1)[0]
    prefix = RELATION_WORDS.sub('', prefix)
    return normalize_query(prefix)


def expand_relation_context(question, candidates, hits):
    """主题片段没有答案时，补查同录音的邻近片段和同对象片段。"""
    focus = relation_focus(question)
    positions = {id(part): index for index, (_, part) in enumerate(candidates)}
    selected = {id(hit.fragment): hit for hit in hits}
    indices = []

    for hit in hits:
        index = positions.get(id(hit.fragment))
        if index is None:
            continue
        indices.extend(other for other, _ in nearby(candidates, index, -1))
        indices.extend(other for other, _ in nearby(candidates, index, 1))

    if len(focus) >= 2:
        focus_pairs = bigrams(focus)
        for index, (_, part) in enumerate(candidates):
            if id(part) in selected:
                continue
            text = normalize_query(part.text)
            if focus_pairs & bigrams(text):
                indices.append(index)

    for index in dict.fromkeys(indices):
        if not 0 <= index < len(candidates):
            continue
        recording, part = candidates[index]
        if id(part) not in selected:
            selected[id(part)] = Hit(recording, part, '上下文补查')

    return list(selected.values())


def verify_hits(question, candidates, hits, request=None):
    request = request or answer_evidence.parse(normalize_query(question))
    if not request:
        return hits
    positions = {id(part): i for i, (_, part) in enumerate(candidates)}

    def previous(hit):
        before = next(nearby(candidates, positions[id(hit.fragment)], -1), None)
        sentences = answer_evidence.SENTENCE.findall(before[1].text[-128:]) if before else []
        return sentences[-1] if sentences else ''

    return answer_evidence.verify(request, hits, previous)


def retrieve(question, candidates, *, vectorize):
    vectorize = request_vectorizer(vectorize)
    query = normalize_query(question)
    if query.startswith('想听关于') and query.endswith('的那段'):
        query = query.removeprefix('想听关于').removesuffix('的那段')
    if not query:
        return [], False
    if not candidates:
        return [], False
    enabled = settings.SEARCH_RERANK_ENABLED and reranker.WEIGHTS.is_file() and reranker.TOKENIZER.is_file()
    if enabled and len(query) <= 4:
        question = question.strip().rstrip('？?。！!')
    kind = question_type(query)
    target = judgement_target(query) if kind == '判断依据' else ''
    target_scores = None
    try:
        fragments = [part for _, part in candidates]
        scores = semantic_scores(question, fragments, vectorize)
        evidence = supporting_sentences(query, candidates, scores, vectorize, kind, target)
        if target and not evidence:
            target_scores = semantic_scores(target, fragments, vectorize)
    except (ToolError, ImportError, OSError, RuntimeError, ValueError, TypeError) as exc:
        logger.warning('Semantic search unavailable (%s)', type(exc).__name__)
        scores = None
        evidence = supporting_sentences(query, candidates, scores, vectorize, kind, target)

    gifts = gift_sentences(query, candidates, scores) if kind == '礼物' else {}
    require_evidence = kind == '金额' or (kind == '判断依据' and bool(evidence))
    pairs = bigrams(query)
    ranked = []
    broad = []
    for index, (recording, part) in enumerate(candidates):
        text = normalize_query(part.text)
        exact = query == text or (len(query) >= 2 and query in text)
        keywords = [term for term in part.terms if term in query]
        alias = query in part.terms or query in part.fallback_terms
        overlap = len(pairs & bigrams(text)) / max(len(pairs), 1)
        similarity = scores[index] if scores is not None else 0.0
        keyword_share = max(map(len, keywords), default=0) / len(query)
        sentence = ''
        if index in gifts:
            sentence = gifts[index][0]
        elif kind == '礼物' and not exact:
            continue
        elif index in evidence:
            sentence_score, sentence = evidence[index]
            similarity = 0.8 * sentence_score + 0.2 * similarity
        elif not exact and (require_evidence or (evidence and similarity < 0.60)):
            continue
        elif target_scores is not None and not (exact or alias) and target_scores[index] < MIN_SIMILARITY:
            continue
        elif scores is None:
            if not (exact or alias or keywords or overlap >= 0.5):
                if any(term in query for term in part.fallback_terms):
                    broad.append(Hit(recording, part, '关键词匹配'))
                continue
        else:
            supported = similarity >= 0.45 and max(overlap, keyword_share) >= 0.25
            if not (exact or alias or supported or similarity >= MIN_SIMILARITY):
                continue

        if exact:
            reason = '原文匹配'
        elif sentence:
            reason = f'{kind}线索'
        elif scores is None or (alias and similarity < MIN_SIMILARITY):
            reason = '关键词匹配'
        elif keywords or alias or overlap >= 0.25:
            reason = '文字和语义匹配'
        else:
            reason = '语义匹配'
        score = similarity + 0.12 * overlap + 0.05 * keyword_share
        ranked.append(((query == text, exact, score), index, Hit(recording, part, reason, sentence)))

    ranked.sort(key=lambda item: item[0], reverse=True)
    hits = [hit for _, _, hit in ranked[:MAX_RESULTS]] or broad[:MAX_RESULTS]
    topic = query_expansion.topic_for(query) if scores is not None else None
    protected = kind in ('金额', '礼物', '判断依据', '职业') and topic is None
    if ranked:
        first = ranked[0][2].fragment
        protected |= ranked[0][0][1] or query in first.terms or query in first.fallback_terms
    if topic and not protected:
        try:
            related = query_expansion.expand(query, topic, candidates, scores, vectorize)
            if related or topic in (query_expansion.FAMILY, query_expansion.DESCENDANTS, query_expansion.HOUSEHOLD):
                return [Hit(*candidates[i], '扩展检索', sentence, indirect)
                        for i, sentence, indirect in related[:MAX_RESULTS]], False
        except (ToolError, ImportError, OSError, RuntimeError, ValueError, TypeError) as exc:
            logger.warning('Query expansion unavailable (%s)', type(exc).__name__)
    if enabled and scores is not None and not protected:
        try:
            refined, recheck = refine(question, query, candidates, scores, vectorize, ranked, evidence)
            hits = refined[:MAX_RESULTS]
            if recheck and not topic and not query_expansion.asks_about_someone_else(query):
                hits = reconsider(query, candidates, scores, vectorize, hits)[:MAX_RESULTS]
        except (ToolError, ImportError, OSError, RuntimeError, ValueError, TypeError) as exc:
            logger.warning('Reranking unavailable (%s)', type(exc).__name__)
    if ranked and ranked[0][1] in gifts:
        first = ranked[0][1]
        detail = gift_detail(candidates, first, gifts[first][1])
        if detail and detail[0] not in gifts:
            other, sentence = detail
            recording, part = candidates[other]
            if not any(hit.fragment is part for hit in hits):
                hits.insert(1, Hit(recording, part, '后续补充', sentence))
                hits = hits[:MAX_RESULTS]
    if not topic and not protected and query_expansion.asks_about_someone_else(query):
        hits = [hit for hit in hits if re.search(query_expansion.MARRIAGE, hit.fragment.text)]
    return hits, scores is None
