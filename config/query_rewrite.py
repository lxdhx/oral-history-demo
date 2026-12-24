"""生成有限的检索问法，不向原问题补入人物、地点或答案。"""
import re


LEAD = re.compile(
    r'^(?:能不能|可不可以|可以)?(?:麻烦你?|请你?)?'
    r'(?:帮我(?:找找|查查|搜搜|(?:找|查|搜)(?:一下|下))|我想(?:知道|问问|问一下|问下)|'
    r'问一下|问下|请问(?:一下|下)?|谁能告诉我|能告诉我)'
)
QUESTION = re.compile(r'谁|啥|什么|哪|几|多少|多[久大远长高重]|多会儿|为嘛|怎么|如何|怎样|咋|何时|何处|是否|吗')
SPOKEN = {
    '为啥': '为什么', '干啥': '干什么', '啥时候': '什么时候', '啥时': '什么时候',
    '啥': '什么', '咋样': '怎么样', '咋': '怎么', '哪儿': '哪里', '哪边儿': '哪里',
    '何时': '什么时候', '何处': '哪里', '为嘛': '为什么',
    '大伙儿': '大家', '大伙': '大家', '老爸': '爸爸', '老妈': '妈妈',
    '小孩子': '孩子', '小孩儿': '孩子', '小孩': '孩子', '小朋友': '孩子', '礼拜几': '星期几',
    '哪会儿': '什么时候', '多会儿': '什么时候', '多长时间': '多久',
}
ALTERNATIVES = {
    '拿什么': '用什么', '怎么才能': '如何才能',
    '怎么办': '怎么处理', '如何': '怎么', '怎样': '怎么', '什么地方': '哪里',
    '靠什么': '用什么', '什么时候': '何时', '从前': '以前', '如今': '现在',
    '爱吃': '喜欢吃', '归还': '还回去', '借阅': '借书', '处置': '处理',
    '影片': '电影', '相片': '照片', '物件': '东西', '面料': '布料', '记号': '标记',
    '留位子': '占座位', '留座位': '占座位', '充气': '打气', '车胎': '轮胎',
    '主食': '粮食', '蔬菜': '菜', '答谢': '表示感谢', '谢礼': '感谢的礼物',
    '购买': '买', '售卖': '卖', '使用': '用', '存放': '放', '寻找': '找',
    '维修': '修理', '修复': '修好', '到达': '到', '出发': '动身', '地点': '地方',
    '顾客': '客人', '儿童': '孩子', '父亲': '爸爸', '母亲': '妈妈',
}


def _replacements(words):
    pattern = re.compile('|'.join(sorted(words, key=len, reverse=True)))
    return lambda text: pattern.sub(lambda m: words[m[0]], text)


standardize = _replacements(SPOKEN)
paraphrase = _replacements(ALTERNATIVES)


def variants(query):
    if not 4 <= len(query) <= 64:
        return ()
    core = LEAD.sub('', query).rstrip('呀啊呢嘛')
    if len(core) < 4 or not QUESTION.search(core) or re.search(r'不是|并非|别找|不要|除了|而是', core):
        return ()
    standard = standardize(core)
    alternate = paraphrase(standard)
    alternate = re.sub(r'凭什么(?=换|领|取|买|办|进)', '拿什么', alternate)
    alternate = re.sub(r'移动(?=借书|图书|摊位|商店)', '流动', alternate)
    alternate = re.sub(r'(.+?)的(?:位置|地方)在?哪里$', r'\1在哪里', alternate)
    alternate = re.sub(r'^(.+?)是怎么(.+?)的$', r'\1怎么\2', alternate)
    alternate = re.sub(r'^(.+?)是由谁(.+?)的$', r'\1由谁\2', alternate)
    alternate = re.sub(r'^(.+?)用什么方法(.+)$', r'\1怎么\2', alternate)
    return tuple(dict.fromkeys(text for text in (standard, alternate) if text != query and len(text) >= 4))
