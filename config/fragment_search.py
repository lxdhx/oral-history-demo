from dataclasses import dataclass
from functools import lru_cache
import logging
import re
from unicodedata import normalize

from .recording_tools import QUERY_PREFIX, ToolError, embed, encode_parts

logger = logging.getLogger(__name__)
MIN_SIMILARITY = 0.50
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

    @property
    def highlighted_text(self):
        return self.fragment.text.partition(self.sentence) if self.sentence else (self.fragment.text, '', '')


def normalize_query(text):
    return ''.join(char for char in normalize('NFKC', text).casefold() if char.isalnum())


def encode_texts(texts):
    return encode_parts([{'text': text} for text in texts])


temporary_vectors = lru_cache(maxsize=4)(encode_texts)


@dataclass(frozen=True)
class UploadFragment:
    index: int
    text: str
    vector: list
    time_label: str
    terms: tuple = ()
    fallback_terms: tuple = ()


def semantic_scores(question, fragments, vectorize):
    import numpy as np

    # 新装或旧库可能还没建索引。按原稿内容缓存，访客请求不写数据库。
    missing = tuple(part.text for part in fragments if not part.vector)
    temporary = iter(vectorize(missing)) if missing else iter(())
    vectors = np.asarray([part.vector or next(temporary) for part in fragments], dtype=np.float32)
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
    return ''


PLACE_WORDS = re.compile(r'哪里|哪儿|什么地方|什么位置|在哪|哪能|哪有|何处')
CLUES = {
    '地点': re.compile(
        r'(?:[里内上旁边下口外前后楼站店街路村巷]|附近|对面)[，,]?(?:以前|原来|现在|曾经|还|就|新)?'
        r'(?:有|设|装了|放着|摆着|可以|能)|位于|就在|放在|挂在|坐落在|开在'),
    '职业': re.compile(
        r'从事|任职|担任|(?:是|当)(?:一名|一个|个|位)|(?:当|做|干)(?!什么|啥)了?[^,，。！？]{2,8}(?:[,，。！？]|$)'
        r'|工作|上班|为生|谋生|开店|经营'),
    '金额': re.compile(r'[零一二两三四五六七八九十百千万\d]+(?:元|块钱|毛钱|角钱|分钱|块(?=[，。！？]|$))|免费|不收钱|不要钱|没收工钱'),
}
FAMILY = (('父亲', '爸爸', '老爸', '我爸'), ('母亲', '妈妈', '老妈', '我妈'),
          ('爷爷', '祖父'), ('奶奶', '祖母'), ('外公', '姥爷'), ('外婆', '姥姥'))


def supporting_sentences(query, candidates, scores, vectorize):
    kind = question_type(query)
    if not kind:
        return kind, {}
    person = next((group for group in FAMILY if any(name in query for name in group)), ())
    topic = PLACE_WORDS.sub(' ', query)
    topic = bigrams(re.sub(r'可以|以前|之前|后来|现在|原来|当时|什么|请问|放在|挂在|摆在|多少钱', ' ', topic))
    sentences = []
    for index, (_, part) in enumerate(candidates):
        for sentence in re.findall(r'[^。！？\n]+[。！？]?', part.text):
            if not CLUES[kind].search(sentence):
                continue
            if kind == '职业' and person and not any(name in sentence for name in person):
                continue
            shared = topic & bigrams(normalize_query(sentence))
            if kind == '地点' and not shared:
                continue
            if shared or (kind == '职业' and person) or (scores is not None and scores[index] >= MIN_SIMILARITY):
                sentences.append((index, sentence))

    evidence = {}
    if not sentences:
        return kind, evidence
    if scores is not None:
        import numpy as np

        # 限制单次重排的句子数，避免长录音库产生过多临时向量。
        if len(sentences) > 64:
            sentences.sort(key=lambda item: scores[item[0]], reverse=True)
            sentences = sentences[:64]
        vectors = vectorize(tuple(text for _, text in sentences))
        similarities = np.asarray(vectors, dtype=np.float32) @ embed([QUERY_PREFIX + query, query]).mean(axis=0)
    else:
        similarities = [0.0] * len(sentences)
    for (index, sentence), similarity in zip(sentences, similarities, strict=True):
        if scores is not None and max(similarity, scores[index]) < (0.36 if kind == '地点' else 0.42):
            continue
        if index not in evidence or similarity > evidence[index][0]:
            evidence[index] = (float(similarity), sentence)
    return kind, evidence


def find_fragments(question, recordings):
    candidates = [(row, part) for row in recordings for part in row.segments.all()]
    return rank_fragments(question, candidates, vectorize=temporary_vectors)


def search_upload(question, parts, vectors):
    # 私人原稿和句子向量仅在当前请求中使用，不进公开素材的进程缓存。
    candidates = [(None, UploadFragment(i, part['text'], vector, format_time(part['start_ms'])))
                  for i, (part, vector) in enumerate(zip(parts, vectors, strict=True))]
    return rank_fragments(question, candidates, vectorize=encode_texts)


def rank_fragments(question, candidates, *, vectorize):
    query = normalize_query(question)
    if query.startswith('想听关于') and query.endswith('的那段'):
        query = query.removeprefix('想听关于').removesuffix('的那段')
    if not query:
        return [], False
    if not candidates:
        return [], False
    try:
        scores = semantic_scores(question, [part for _, part in candidates], vectorize)
        kind, evidence = supporting_sentences(query, candidates, scores, vectorize)
    except (ToolError, ImportError, OSError, RuntimeError, ValueError, TypeError) as exc:
        logger.warning('Semantic search unavailable (%s)', type(exc).__name__)
        scores = None
        kind, evidence = supporting_sentences(query, candidates, scores, vectorize)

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
        if index in evidence:
            sentence_score, sentence = evidence[index]
            similarity = 0.8 * sentence_score + 0.2 * similarity
        elif not exact and (kind == '金额' or (evidence and similarity < 0.60)):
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
        ranked.append(((query == text, exact, score), Hit(recording, part, reason, sentence)))

    ranked.sort(key=lambda item: item[0], reverse=True)
    hits = [hit for _, hit in ranked[:MAX_RESULTS]] or broad[:MAX_RESULTS]
    return hits, scores is None
