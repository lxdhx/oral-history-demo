"""用短问句扩展口述史中的常见主题，保留能回听的原句。"""
from dataclasses import dataclass
import re

from .recording_tools import embed


@dataclass(frozen=True)
class Topic:
    prompts: tuple[str, ...]
    clues: tuple[str, ...]


PARTNER = r'丈夫|妻子|爱人|老伴|配偶|媳妇|老婆|老公'
CHILD = r'儿子|女儿|儿女|子女|孩子|小孩'
GRANDCHILD = r'外?孙子|外?孙女|孙儿|孙辈|外孙'
MARRIAGE = r'成家|结婚|结了婚|婚后|未婚|已婚|单身|离婚|娶了|嫁给|办婚礼'
FAMILY = Topic(
    ('我的婚姻状况如何', '我和配偶的生活', '我有没有子女或孙辈', '我的家人有哪些'),
    (MARRIAGE, PARTNER, CHILD, GRANDCHILD),
)
DESCENDANTS = Topic(
    ('我有没有子女', '我和儿子女儿的生活', '有没有提到我的孙辈'),
    (CHILD, GRANDCHILD),
)
HOUSEHOLD = Topic(
    ('我的家人有哪些', '我与家人的生活', '我和孩子或孙辈的来往'),
    (f'{PARTNER}|{CHILD}|{GRANDCHILD}|爸爸|妈妈|父亲|母亲|爷爷|奶奶|外公|外婆',),
)
WORK = Topic(
    ('我以前做过什么工作', '我在哪里上班', '我学过什么手艺'),
    (r'当过|当了|当(?!时|年|天|场|初|然|地|中|作|成)[一-龥]{2,5}(?=[,，。！]|$)|从事|任职|干过|工作|上班|学徒|学手艺',),
)
HOME = Topic(
    ('我以前住在哪里', '我的家在什么地方', '小时候我住在哪儿'),
    (r'住在|住过|搬到|搬去|家在|家就在',),
)

QUESTIONS = (
    (r'(?:成家|结婚|结了婚|婚配|有家室|(?:有|组建|建立|组成)了?(?:自己的)?家庭)', FAMILY),
    (r'(?:有|育有|生过)(?:孩子|小孩|儿女|子女|后代|后人)', DESCENDANTS),
    (r'的?(?:家人|家庭成员|亲人)(?:有谁|有哪些|都有谁|都有哪些|都有谁呢)|家里有谁', HOUSEHOLD),
    (r'有(?:什么|哪些)工作经历|的?(?:工作|职业)经历|(?:干|做)过(?:什么|哪些)工作', WORK),
    (r'(?:在)?(?:哪里|哪儿|哪|什么地方)(?:居住|生活|住)过|住过哪些地方|的?居住经历', HOME),
)


def topic_for(query):
    subject = re.sub(r'^(?:请问)?(?:我|讲述者|叙述者|说话人|主人公)?', '', query)
    subject = re.sub(r'^(?:是不是|是否|有没有(?=成家|结婚|组建)|已经|曾经|后来|现在)+', '', subject)
    subject = re.sub(r'^有没有', '有', subject)
    subject = re.sub(r'(?:没有|没|了|吗|呢|呀|啊)+$', '', subject)
    return next((topic for pattern, topic in QUESTIONS if re.fullmatch(pattern, subject)), None)


def asks_about_someone_else(query):
    return re.fullmatch(r'.{1,8}(?:结婚|成家)了?(?:吗|没有|没)', query) is not None


def clue_level(topic, sentence):
    if re.search(r'[?？]|假如|如果|将来|打算|希望|想要|等我|要是|问我是否', sentence):
        return None
    for level, pattern in enumerate(topic.clues):
        for match in re.finditer(pattern, sentence):
            prefix = re.split(r'[,，。！!；;]', sentence[:match.start()])[-1].strip()
            if topic in (HOME, WORK) or pattern == MARRIAGE:
                if re.match(r'^(?:那年|后来|当年|以前|如今|小时候|年轻时)?我(?!的|爸|妈|哥|姐|弟|妹|儿|女|朋友|同事|同学|邻居)', prefix):
                    return level
                continue
            if not prefix or re.search(r'我(?:们|家)?(?:的|带着?|和|跟|陪|(?:没?有|养育了?|生了?)[一二三四五六七八九十两0-9]*个?)?$', prefix):
                if topic is FAMILY and prefix.endswith('没有') and pattern in (CHILD, GRANDCHILD):
                    continue
                if match.group() in ('孩子', '小孩') and not prefix:
                    continue
                return level
    return None


def expand(query, topic, candidates, scores, vectorize):
    import numpy as np

    pool = []
    for index, (_, part) in enumerate(candidates):
        for sentence in re.findall(r'[^。！？!?\n]+[。！？!?]?', part.text):
            level = clue_level(topic, sentence)
            if level is not None:
                pool.append((level, index, sentence))
    if not pool:
        return []

    pool.sort(key=lambda row: (row[0], -scores[row[1]]))
    pool = pool[:48]
    vectors = np.asarray(vectorize(tuple(row[2] for row in pool)), dtype=np.float32)
    # 每个问法独立比较原句，再合并最相关的两个问法，避免某个词单独决定结果。
    similarities = vectors @ embed([query, *topic.prompts]).T
    best_two = np.sort(similarities[:, 1:], axis=1)[:, -2:].mean(axis=1)
    combined = 0.4 * similarities[:, 0] + 0.6 * best_two
    results = {}
    for (level, index, sentence), score in zip(pool, combined, strict=True):
        if score < 0.30:
            continue
        strength = (level, -float(score))
        if index not in results or strength < results[index][0]:
            results[index] = (strength, sentence)
    ordered = sorted(results, key=lambda i: results[i][0])
    strongest = {}
    matches = []
    for index in ordered:
        source = candidates[index][0]
        (level, _), sentence = results[index]
        if topic is FAMILY and level > strongest.setdefault(id(source), level):
            continue
        indirect = (topic is FAMILY and level > 0) or (topic is DESCENDANTS and level > 0)
        matches.append((index, sentence, indirect))
    return matches
