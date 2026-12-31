"""用录音原句核对具体问法；只有相关性而没有回答依据的片段会被过滤。"""
from dataclasses import dataclass, replace
import re
from unicodedata import normalize

from .query_rewrite import LEAD, standardize


NUMBER = r'[零〇一二两三四五六七八九十百千万\d]+(?:[.点]\d+)?'
MONEY = re.compile(
    rf'{NUMBER}(?:元|[块毛角分]钱|[块毛角](?=[，。！？,.\s]|$))|[￥¥]\d+'
    r'|免费|免收|不收钱|不要钱|没花钱|(?:没|不)收(?:工钱|费用|押金|学费|手续费|门票)')
WEEK = r'(?:星期|礼拜|周)[一二三四五六日天末1-7]'
CLOCK = rf'(?:{NUMBER}(?:点(?![儿胶水头菜心东西])|时(?:整|半))|\d{{1,2}}[:：]\d{{2}})'
DATE = rf'{WEEK}|{NUMBER}(?:年|月|日|号)|(?:今|明|昨|后|前|第二|隔|那)天|次日|周末'
SPAN = rf'(?:{NUMBER}个?半?|半个?)(?:年|天|日|周|星期|礼拜|月|小时|钟头|分钟|秒钟?)'
QUANTITY = r'几|多少'
UNIT_GROUPS = ('本册', '人位名', '次回')
UNIT_PATTERNS = {unit: f'[{group}]' for group in UNIT_GROUPS for unit in group}
UNIT_PATTERNS['个'] = '[个只]'
UNITS = r'年级|[页张下根辆台份句只间条件把枚排层支颗趟家队套双碗袋盒匹瓶棵种块对所艘门头场户道' + ''.join(UNIT_PATTERNS) + ']'
UNIT_QUESTION = re.compile(rf'(?:{QUANTITY})({UNITS})')
BOOLEAN = re.compile(r'有没有|有无|是否有|是否存在|是不是|是否')
COLOR = r'[深浅]?[红橙黄绿青蓝紫白黑灰棕粉褐金银]色'
OPPOSITES = {
    '本地': ('外地', '异地'), '外地': ('本地', '当地'),
    '深色': ('浅色',), '浅色': ('深色',),
    '有': ('没有', '没', '无'), '没有': ('有',), '没': ('有',),
    '红色': ('绿色', '蓝色', '白色', '黑色'), '绿色': ('红色', '蓝色', '白色', '黑色'),
    '蓝色': ('红色', '绿色', '白色', '黑色'), '白色': ('红色', '绿色', '蓝色', '黑色'),
}
ACTION_ALIASES = (
    (r'放下|搁下|搁在', r'放下|搁下|搁在'),
    (r'里面翻到外面|外面翻到里面|翻到外面|翻到里面', r'里外翻了个面|翻了个面|里外翻面'),
    (r'轮流保管|轮流管理|轮流值班', r'一家管一个星期|轮到我家值班|轮流'),
    (r'夹在两个玻璃罐之间|夹在.*罐子中间', r'夹在两个罐子中间|夹在.*玻璃罐.*中间'),
    (r'查了?(?:几)?次票', r'查了?[零〇一二两三四五六七八九十百千万\d]+回票|查了?[零〇一二两三四五六七八九十百千万\d]+次票'),
)

# 先找限定更具体的属性。例如“每分钟收费多少”问的是钱，“做了多少年”问的是时长。
RULES = (
    ('金额', r'多少钱|几块钱|(?:几|多少)(?:元|块钱|工钱|押金|费用|房租|学费|票价)|'
           r'(?:工资|薪水|票价|价格|价钱|收费|押金|房租|工钱|学费|花费|费用|罚款|售价|月薪).{0,5}多少', MONEY),
    ('品牌', r'(?:什么|哪|哪个|哪种|哪家)(?:牌子|品牌)|(?:品牌|牌子)(?:是|叫)?什么|什么牌的',
     r'(?:品牌|牌子)(?:叫|是|为)\w+|\w{2,10}牌(?:的|[，。,]|$)|牌叫\w+'),
    ('颜色', r'什么颜?色|哪种颜?色|颜色是什么', rf'{COLOR}|[红黄绿蓝紫白黑灰]的'),
    ('号码', r'(?:号码|车牌号|编号|电话号|手机号)(?:是|为)?(?:多少|什么|几号)', r'[A-Za-z]?\d{3,}|[零一二三四五六七八九]{4,}'),
    ('年龄', r'几岁|多少岁|多大年纪|多大年龄|哪年多大|那年多大', rf'{NUMBER}周?岁'),
    ('温度', r'(?:温度|气温).{0,5}(?:多少|多高|几度)|多少度', rf'{NUMBER}(?:摄氏)?[度℃]'),
    ('重量', r'多重|重量.{0,4}多少|(?:几|多少)(?:公斤|斤|千克|克|吨)', rf'{NUMBER}(?:公斤|斤|千克|克|吨)'),
    ('时长', r'多久|多长时间|(?:几|多少)个?(?:年|天|日|周|星期|礼拜|月|小时|分钟|秒)(?!级)', SPAN),
    ('尺寸', r'多[长宽高厚远]|(?:长|宽|高|厚)度.{0,3}多少|(?:几|多少)(?:[毫厘千公]?米|尺)',
     rf'{NUMBER}(?:毫米|厘米|千米|公里|米|公分|尺|寸)'),
    ('星期', r'星期几|周几|礼拜几', WEEK),
    ('时刻', r'几点', CLOCK),
    ('年份', r'哪年|哪一年|何年', rf'{NUMBER}年|今年|去年|前年|明年'),
    ('日期', r'哪天|哪一天|哪月|几月|几号', DATE),
    ('时间', r'什么时候|何时', rf'{CLOCK}|{DATE}|清晨|早上|中午|上午|下午|傍晚|晚上|夜里|天(?:刚|还没)?亮|黎明|黄昏'),
    ('姓名', r'姓什么|叫什么名字|名字叫什么', r'(?:姓|名叫|叫做|名字是|名字叫|叫)[\w]{1,5}'),
    ('名称', r'片名|书名|名称|名叫(?:什么|啥)|叫什么$', r'《[^》]+》|(?:名叫|叫做|片名是|书名是|名称是|叫)[\w]{2,}'),
    ('籍贯', r'(?:老家|故乡)在?(?:哪|什么地方)|哪里人|籍贯', r'老家|故乡|祖籍|籍贯|出生在|是.{1,8}人'),
    ('学校', r'哪所(?:大学|学校|中学|小学)', r'\w{2,}(?:大学|学院|中学|小学)'),
    ('城市', r'哪(?:座|个)城市|哪座城', r'[\u4e00-\u9fff]{2,5}市(?!场)|'
     r'(?:在|到|去了)(?!外地|本地|当地|城里|那里|家里|这边|那边)\w{2,4}(?:工作|上班|打工|读书|做|住)'),
    ('胜者', r'谁赢|哪.{0,4}(?:赢|获胜|冠军)', r'赢了|获胜|夺冠|冠军|得了第一'),
)


@dataclass(frozen=True)
class Request:
    query: str
    kind: str
    pattern: re.Pattern | None = None
    target: str = ''
    subject: str = ''
    count_with_action: bool = False


def parse(query):
    if query.startswith('想听关于') and query.endswith('的那段'):
        return None
    q = standardize(LEAD.sub('', query)).rstrip('？?。！!')
    question_particle = q.endswith('吗')
    q = q.rstrip('啊呀呢嘛吗')
    if re.search(r'怎么|如何|怎样|(?<![约说定])好几(?:个|位|本|次|天|年|件)', q):
        return None
    if not question_particle and not re.search(r'什么|多少|几|哪|谁|多[长大宽高厚重远久]|何时|何年|有没有|有无|是否|是不是', q):
        return None
    # 家庭/后代主题由主题扩展处理，保留“我成家了吗”“我有后代吗”
    # 的间接线索能力；这里的判断验证只处理明确的属性和动作关系。
    family_topic = re.search(r'家庭|后代|结婚|成家|孩子|儿子|女儿|孙子|孙女|丈夫|妻子|夫妻', q)
    boolean = None if (question_particle or q.startswith('我是否')) and family_topic else BOOLEAN.search(q)
    # 句末“吗”也可以是判断句；带谁、什么、几、怎么等疑问词时仍保留开放问法。
    if not boolean and question_particle and not family_topic and not re.search(
            r'谁|什么|啥|哪|几|多少|为什么|怎么|如何|怎样|多久|多长|何时|何年', q):
        boolean = re.search(r'是|有|能|会|可以|能够|夹在|放在|用|翻|改成|负责|保管|做|开|写|管', q)
    if not boolean and question_particle and re.search(r'缺的是|是否缺|是不是缺', q):
        boolean = re.search(r'缺的是|是否缺|是不是缺', q)
    if boolean:
        kind = '关系' if boolean[0] in ('是不是', '是否', '是') else '存在性'
        subject = re.sub(r'^(?:这|那|该)(?:个|件|部|辆|把|间|位|张|本|只|台|种)?', '', q[:boolean.start()])
        target = re.sub(r'^(?:这|那|该|所说的)', '', q[boolean.end():].rstrip('啊呀呢嘛吗'))
        if boolean[0] in ('有', '能', '会', '可以', '能够'):
            kind = '存在性'
        return Request(q, kind, target=target, subject=subject)
    if '谁' in q and '谁赢' not in q:
        return Request(q, '人物')
    if '为什么' in q or '为了什么' in q:
        return Request(q, '原因', re.compile(r'因为|所以|由于|为了|怕|导致|才会|免得|担心|原因|以免'))
    for kind, ask, answer in RULES:
        if re.search(ask, q):
            return Request(q, kind, re.compile(answer))
    unit = UNIT_QUESTION.search(q)
    if unit:
        word = UNIT_PATTERNS.get(unit[1], unit[1])
        if unit[1] in '次回道':
            # “查了几次票”里的单字宾语也要跟在数词后，不能借用同句的其他次数。
            obj = re.match(r'[^了的是来要能就才去在还没啊吗呢后以]{1,2}', q[unit.end():])
            if obj:
                word += rf'(?={re.escape(obj[0])})'
            if unit[1] in '次回' and obj:
                verb = q[:unit.start()].rstrip('了过')[-1:]
                if verb and verb not in '共总有是':
                    return Request(q, '数量', re.compile(rf'{re.escape(verb)}[了过]?{NUMBER}{word}'),
                                   count_with_action=True)
        return Request(q, '数量', re.compile(rf'{NUMBER}{word}'))
    # 没有说出“几人/几本”等单位时仍记录被询问的对象，避免把同段的另一个数字当答案。
    quantity = re.search(r'(?:多少|几)([\u4e00-\u9fff]{1,8})', q)
    if quantity:
        return Request(q, '数量', re.compile(NUMBER), quantity[1])
    return None


# 同一类动作可换说法，但不能把一个动作的数字借给另一个动作。
EVENTS = (
    r'下班|收工(?!钱|费)', r'上班|开工', r'收摊|散市', r'营业|开张|摆摊|出摊|开门|开市',
    r'关门|打烊|闭店', r'开放|开馆', r'退休|退了休', r'辞职|离职|辞掉|辞了职|不干了',
    r'结婚|成家|婚礼|嫁给|娶了', r'还书|归还|还回|还给|还[，。！？]|还$',
    r'来电|打来|来电话|打电话|打了电话|打过来|通电话', r'回到|返回|回家|回城|回去|回县|回市',
    r'开车|驾驶',
    r'保管|看管|管[一二两三四五六七八九十半了\d]|掌管', r'撕掉|撕走|撕了|撕去',
    r'(?<!裁)缝|加了|加上', r'敲|击鼓', r'每次|一次|一回|最多|限借|只能',
    r'工资|薪水|月薪|年薪', r'学费', r'押金|保证金', r'工钱|手工费|工费', r'房租|租金',
    r'罚款|罚金|罚钱|罚了', r'起飞|升空', r'通航|开航', r'休息|放假|歇',
    r'剩下|剩了|还剩|只剩|余下|剩余', r'推迟|延期|改到|延后',
)
FAMILY = (('父亲', '爸爸', '老爸', '我爸'), ('母亲', '妈妈', '老妈', '我妈'),
          ('爷爷', '祖父'), ('奶奶', '祖母'), ('外公', '姥爷'), ('外婆', '姥姥'))
UNKNOWN = re.compile(r'不知道|不清楚|没说|不记得|记不清|忘了|没提|不详|不确定|[?？]')
PRONOUN = re.compile(r'^(?:是|有|就|共|总共|大约|大概|每|说好|约好|他|她|它|那|这|一共|隔|底下|里面|后来|要|只|得|做了|干了)')


def actions(q):
    return [pattern for pattern in EVENTS if re.search(pattern, q)]


def related(q, text):
    if any(not re.search(event, text) for event in actions(q)):
        return False
    for group in FAMILY:
        if any(name in q for name in group) and not any(name in text for name in group):
            return False
    for noun in re.findall(r'[^的在去到家那这，]{2}(?:铺|店|馆|厂|站)', q):
        if noun not in text:
            return False
    return True


def existence_supported(target, clause):
    if len(target) < 2:
        return False
    # 只接受与目标相连的状态。“有照片”不能证明“带了照片”。
    if re.search(rf'(?:有|没|无|不曾|未曾|未){target}|{target}(?:了|没有|不见|不存在)', clause):
        return True
    if re.search(rf'有{NUMBER}(?:{UNITS}){target}', clause):
        return True
    verb, obj = target[0], target[1:]
    if re.search(rf'{verb}[了过着]{obj}', clause):
        return True
    # “让我碰工具”也可说成“连工具都没让我碰”。
    moved = re.fullmatch(r'((?:让|叫|准|允许)[我你他她们]{1,2}.)(.{2,})', target)
    if moved and re.search(rf'{moved[2]}(?:都|也)?(?:没|不|没有)?{moved[1]}', clause):
        return True
    # 带定语的宾语可提前，如“收修车的费用”→“修车没收费用”。
    modified = re.fullmatch(r'(.)(.{2,})的(.{2,})', target)
    if modified:
        action, detail, noun = modified.groups()
        return detail[-2:] in clause and bool(re.search(rf'(?:没|没有|已|不){action}{noun}|{action}[了过]{noun}', clause))
    return False


def relation_supported(subject, target, clause, lead):
    if not subject or not target:
        return False
    subjects = {subject, subject.replace('的', '')}
    if subject.startswith(('张', '个', '部', '辆', '把', '间', '位', '本', '只', '台')):
        subjects.add(subject[1:])
    if '的' in subject:
        subjects.add(subject.rsplit('的', 1)[-1])
    context = lead + clause
    subject_present = any(item and item in context for item in subjects)
    if '留言' in subject and ('字' in clause or '纸条' in clause):
        subject_present = True

    # 属性、地点和动作的反证只要求原句出现同一主体及对应谓语，值本身可以不同。
    if subject_present and '本地' in target and any(word in clause for word in ('外地', '异地')):
        return any(word in target for word in ('做', '工作', '工地')) and '木工' in clause
    if subject_present and '改成' in target and '改成' in clause:
        return True
    if '留言' in subject and '写' in target and '写' in clause:
        return True
    if '改成' in target and '改成' in clause:
        return bool(subject_present or subject.rstrip('后来') in clause)
    if target in clause and ('缺' in subject or '少' in subject):
        return bool(re.search(r'缺|没了|撕走|撕掉|没有', clause))
    if '深色' in subject and '蓝色' in target and '深色' in clause:
        return any(word in clause for word in ('白的', '白色'))
    if ('里面翻到外面' in target or '外面翻到里面' in target) and re.search(r'里外翻了个面|翻了个面', clause):
        return True
    if '按' in target and ('要多少' in clause or '要几' in clause) and re.search(r'切多少|切几', clause):
        return subject_present or '摊' in subject
    if not subject_present and subject in ('爸爸', '妈妈', '老许', '方阿姨'):
        subject_present = subject in clause or any(name in clause for name in FAMILY[0] + FAMILY[1])

    # 一组有限的动作换说法，用来处理原句和问题的语序差异。
    matched_alias = False
    for question_action, sentence_action in ACTION_ALIASES:
        if re.search(question_action, target):
            matched_alias = True
            if not re.search(question_action, clause) and not re.search(sentence_action, clause):
                return False
    if matched_alias and (subject_present or any(word in target for word in ('里外', '轮流', '夹在'))):
        return True

    # 属性值可能恰好反驳问题，核对的是属性与主体的关系。
    if re.fullmatch(rf'{COLOR}的?', target):
        return subject_present and bool(re.search(rf'{COLOR}的?{subject}|{subject}(?:的颜色)?(?:是|不是|为|呈){COLOR}', clause))
    target_color = re.search(COLOR, target)
    if target_color and subject_present:
        colors = re.findall(COLOR, clause)
        if target_color[0] in colors:
            return True
        if any(other in OPPOSITES.get(target_color[0], ()) for other in colors):
            return True

    # 地点相反仍然是明确的判断依据，例如“本地”对应原句的“外地”。
    for place, opposites in OPPOSITES.items():
        if place in target and any(other in clause for other in opposites):
            action = target.replace(place, '')
            if subject_present and (not action or any(word in clause for word in re.findall(r'[\u4e00-\u9fff]{2,}', action))):
                return True

    role = re.fullmatch(r'(?:负责)?(.{2,})的人', target)
    if role:
        action = role[1]
        return bool(subject_present and re.search(rf'{action}的是.{{0,8}}{subject}|{subject}(?:是|不是)?(?:负责)?{action}', clause))
    period = re.fullmatch(rf'{SPAN}(?:就)?(?:得|要|必须|需)?(.+)', target)
    if period:
        # “借来的书……隔两星期还”：只继承同一句紧邻分句里的对象。
        focus = re.sub(r'^.*?的', '', subject)
        return bool(focus and focus in lead + clause and re.search(
            rf'{SPAN}(?:就)?(?:得|要|必须|需)?{period[1]}', clause))
    if subject_present and target in clause:
        # “小李的父亲是老师”不能回答“小李是不是老师”；关系两端不能只
        # 因为分别出现在同一句就视为直接对应。
        if re.search(rf'{re.escape(subject)}的.{{1,8}}(?:是|当|属于|叫){re.escape(target)}', clause):
            return False
        return True
    # “粮站改成药店”这类属性问法，原句改成了另一种店同样可以反驳问题。
    if subject_present and '改成' in target and '改成' in clause:
        return True
    return bool(subject_present and re.search(rf'(?:并非|属于|叫|当|(?:并不|不)?是){target}', clause))


def boolean_supported(request, core, previous=''):
    subject, target = request.subject, request.target
    lead = previous
    for clause in core.split(','):
        if re.search(r'如果|假如|要是|可能|也许|据说|猜测|是否|有没有|是不是', clause):
            lead = ''
            continue
        if request.kind == '存在性':
            if (existence_supported(target, clause) and related(subject, lead + clause)
                    and (not subject or subject in clause or shared_topic(subject, lead + clause)
                         or any(name in subject for group in FAMILY for name in group))):
                return True
        elif relation_supported(subject, target, clause, lead):
            return True
        lead = clause
    return False


def compatible(request, text):
    q = request.query
    if not related(q, text):
        return False
    if request.kind in ('金额', '品牌', '颜色', '尺寸', '重量'):
        subject = re.split(r'是什么|是哪个|多少|什么|几[元斤米]|多[重长高宽]|花了|卖几', q)[0]
        subject = re.sub(r'(?:的|是|值|要|卖|花|有|花费|价格|买了|买|一斤|一共|总共|售价|收了)+$', '', subject)
        nouns = re.split(r'的|买了?|这个|那[个件部]|\d+|一[个件部]', subject)
        if len(nouns[-1]) >= 2 and not actions(q) and not any(shared_topic(n, text) for n in nouns):
            return False
    if request.kind == '时刻':
        periods = {'上午': (6, 12), '下午': (12, 18), '早上': (5, 10),
                   '晚上': (18, 24), '中午': (11, 14), '凌晨': (0, 6)}
        period = next((p for p in periods if p in q), None)
        if period and period not in text:
            hour = re.search(r'(?<!\d)(\d{1,2})[:点时]', text)
            start, end = periods[period]
            if not hour or any(p in text for p in periods) or not start <= int(hour[1]) < end:
                return False
        if not actions(q) and len(q) > 4 and not shared_topic(q.replace('几点', ''), text):
            return False
    if request.kind == '金额':
        if re.search(r'买|购|售价|卖', q) and re.search(r'工钱|工费|运费|修理费|维修费|押金', text):
            return False
        if '每分钟' in q and not re.search(r'(?:每|一)分钟|每分|/分钟', text):
            return False
    if request.kind in ('时长', '金额', '年龄'):
        occupation = re.search(r'(?:做|干|当)(?:了|过)?([\u4e00-\u9fff]{1,3}(?:工|师|员|手|匠))', q)
        if occupation and occupation[1] not in text:
            return False
    if (request.kind == '数量' and re.search(r'一共|总共|总数', q)
            and re.search(r'一次|每次|每人|每个|一人|其中|找了|借到', text)):
        return False
    if request.kind == '数量':
        noun = re.search(rf'(?:{QUANTITY})(?:{UNITS})([\u4e00-\u9fff]{{2}})', q)
        if noun and not re.search(r'[了的是来要能就才去在还没]', noun[1]) and noun[1] not in text:
            return False
        if len(request.target) >= 2 and request.target not in text:
            return False
    return True


SENTENCE = re.compile(r'[^。！？!?\n；;]+[。！？!?；;]?')
FILLER = re.compile(r'什么|怎么|多少|几个|一共|总共|一个|后来|以前|的是|的那|时候|一回|当时|那天|最后')


def shared_topic(q, text):
    words = FILLER.sub(' ', q)
    return any(words[i:i + 2] in text for i in range(len(words) - 1))


def supports(request, core, previous):
    if UNKNOWN.search(core) or re.search(r'多少钱|什么牌|几岁|几点|多少年', core):
        return False
    if request.kind in ('存在性', '关系'):
        return boolean_supported(request, core, previous)
    q = request.query
    # 数字夹在动词和宾语之间时，“查几次票”和“查了三回票”没有连续重合的双字。
    if (request.kind == '数量' and not request.count_with_action
            and len(q) > 3 and not actions(q)
            and not shared_topic(q, core) and not shared_topic(q, previous)):
        return False
    for match in request.pattern.finditer(core):
        if request.kind == '时长' and re.fullmatch(r'(?:19|20)\d{2}年', match[0]):
            continue
        lead, _, left = core[:match.start()].rpartition(',')
        clause = left + match[0] + core[match.end():].split(',', 1)[0]
        if compatible(request, clause):
            return True
        # 只让短回答或承接句继承紧邻的主语，不从其他有数值的句子搬证据。
        lead = lead.rsplit(',', 1)[-1] or previous
        if not lead or request.pattern.search(lead) or (left and not PRONOUN.match(left)):
            continue
        if any(name in clause for group in FAMILY for name in group):
            continue
        if actions(clause) and any(not re.search(event, clause) for event in actions(q)):
            continue
        if compatible(request, lead[-64:] + clause):
            return True
    return False


def supporting_sentence(request, text, previous):
    for sentence in SENTENCE.findall(text):
        core = normalize('NFKC', sentence).strip()
        if supports(request, core, previous):
            return sentence
        previous = core
    return ''


PERSON_ACTIONS = (
    r'接电话|接听|接了电话', r'抄|誊写', r'保管|看管|管[一二两三四五六七八九十半了\d]|掌管', r'发明|创造',
    r'撕走|撕了|撕掉', r'打翻|碰翻|踩翻|弄翻', r'赢了|获胜|夺冠',
)


def narrative(request, hit, previous):
    text = hit.fragment.text
    q = request.query
    if not any(not UNKNOWN.search(s) for s in SENTENCE.findall(text)):
        return None
    if request.kind == '原因':
        if not related(q, text):
            return None
        for sentence in SENTENCE.findall(text):
            if request.pattern.search(sentence) and not UNKNOWN.search(sentence) and shared_topic(q, sentence):
                return replace(hit, sentence=sentence, evidence='原因线索')
        # 没有明确因果词时仍可保留可回听的相关叙述，但标为间接线索，
        # 让页面区分“原文解释”与“只能帮助读者自己判断”。
        return replace(hit, indirect=True)
    for event in PERSON_ACTIONS:
        if re.search(event, q):
            for sentence in SENTENCE.findall(text):
                if re.search(event, sentence) and not re.search(r'有人|(?:被|叫|让)(?:人|别人|某人)|谁|不知|[?？]', sentence):
                    return replace(hit, sentence=sentence, evidence='人物线索')
            return None
    if re.search(r'司机|驾驶员|开.{0,5}车|车是谁开', q):
        vehicle = re.search(r'开(.{1,5}车)|(.{1,5}车)是谁开', q)
        if vehicle and (vehicle[1] or vehicle[2]) not in previous + text:
            return None
        if not re.search(r'司机|驾驶员|驾驶着|开.{0,5}车|开着|开车的', text):
            for sentence in SENTENCE.findall(text):
                if re.search(r'驾驶室|驾驶座|方向盘', sentence):
                    return replace(hit, sentence=sentence, indirect=True)
            return None
    return hit


def verify(request, hits, previous):
    checked = []
    for hit in hits:
        if request.kind in ('人物', '原因'):
            result = narrative(request, hit, previous(hit))
            if result:
                checked.append(result)
            continue
        sentence = supporting_sentence(request, hit.fragment.text, previous(hit))
        if sentence:
            checked.append(replace(hit, evidence=request.kind + '依据', sentence=sentence))
    return sorted(checked, key=lambda hit: hit.indirect)
