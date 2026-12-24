"""Smart Chinese word & phrase auto-classifier (POS, particles, classifiers, noun/verb phrases)."""

from __future__ import annotations

import re
from typing import Any

POS_CATEGORIES = [
    "danh từ",
    "động từ",
    "động-tân",
    "tính từ",
    "đại từ",
    "phó từ",
    "trợ từ",
    "trợ đt",
    "lượng từ",
    "giới từ",
    "liên từ",
    "số từ",
    "phương vị",
    "thán từ",
    "hậu tố",
    "tên riêng",
    "cụm danh từ",
    "cụm động từ",
    "cụm tính từ",
    "cụm từ",
]

PHRASE_CATEGORIES = {"cụm danh từ", "cụm động từ", "cụm tính từ", "cụm từ"}

PARTICLES = {"的", "地", "得", "了", "着", "过", "吗", "呢", "吧", "啊", "呀", "嘛", "啦", "哇", "咯", "呗", "哪", "罢了"}
CLASSIFIERS = {
    "个", "只", "口", "位", "本", "件", "条", "杯", "碗", "张", "台", "辆", "次", "遍", "岁", "块", "元", "角", "毛",
    "分", "分钟", "刻", "点", "斤", "公斤", "米", "厘米", "公里", "种", "些", "双", "对", "套", "瓶", "盘", "盒",
    "包", "袋", "间", "座", "栋", "家", "把", "支", "枝", "棵", "朵", "封", "篇", "首", "部", "门", "层", "排",
    "群", "批", "组", "句", "段", "页", "课", "节", "场", "趟", "回", "顿", "名", "匹", "头", "架", "艘", "顶",
}
PRONOUNS = {
    "我", "你", "您", "他", "她", "它", "我们", "你们", "他们", "她们", "它们", "咱们", "大家", "自己", "别人",
    "这", "那", "这个", "那个", "这些", "那些", "这里", "那里", "这儿", "那儿", "这边", "那边", "谁", "什么",
    "哪", "哪个", "哪儿", "哪里", "多少", "几", "怎么", "怎么样", "为什么", "有的", "每", "各",
}
ADVERBS = {
    "不", "没", "没有", "很", "太", "真", "非常", "特别", "挺", "最", "更", "比较", "有点", "有点儿", "也", "都",
    "还", "再", "又", "就", "才", "已经", "正在", "在", "刚", "刚刚", "马上", "立刻", "常", "常常", "经常",
    "总是", "一直", "从来", "一定", "可能", "大概", "也许", "只", "一共", "一起", "互相", "其实", "本来", "先",
    "然后", "当然", "差不多", "几乎", "终于", "千万", "别", "不要", "不用",
}
PREPOSITIONS = {"在", "从", "到", "给", "跟", "和", "对", "向", "往", "离", "把", "被", "比", "为", "为了", "关于", "除了", "按照", "通过", "根据", "朝"}
CONJUNCTIONS = {"和", "跟", "或者", "还是", "但是", "可是", "不过", "因为", "所以", "虽然", "如果", "只要", "只有", "不但", "而且", "然后", "因此", "一边"}
NUMERALS = {"零", "〇", "一", "二", "两", "三", "四", "五", "六", "七", "八", "九", "十", "百", "千", "万", "亿", "半", "第一", "第二"}
LOCALIZERS = {"上", "下", "前", "后", "左", "右", "里", "外", "中", "内", "东", "南", "西", "北", "上面", "下面", "前面", "后面", "里面", "外面", "旁边", "对面", "中间", "附近", "之间"}
MODAL_VERBS = {"会", "能", "能够", "可以", "想", "要", "想要", "应该", "必须", "得", "愿意", "敢", "肯", "需要", "打算", "准备"}
INTERJECTIONS = {"喂", "哎", "哎呀", "哇", "嗯", "哦", "啊", "哈哈", "嘿", "哟"}
SUFFIXES = {"们", "子", "儿", "头", "化", "性", "者", "员", "家", "师"}
VERB_OBJECT_SET = {
    "做饭", "吃饭", "喝茶", "喝水", "上班", "下班", "上课", "下课", "看书", "看电影", "看电视", "睡觉", "起床",
    "开会", "见面", "回家", "买东西", "聊天", "散步", "跑步", "游泳", "唱歌", "跳舞", "画画", "拍照", "洗澡",
    "刷牙", "洗衣服", "做作业", "考试", "毕业", "结婚", "生病", "请假", "加班", "旅游", "出差", "开车", "骑车",
    "打车", "打电话", "发短信", "上网", "玩游戏", "吃辣", "问问题", "帮帮忙", "干活", "工作",
}
COMMON_VERBS = {
    "是", "有", "去", "来", "回", "走", "跑", "坐", "站", "吃", "喝", "买", "卖", "看", "听", "说", "读", "写",
    "学", "学习", "教", "问", "回答", "叫", "做", "干", "玩", "开", "关", "拿", "带", "放", "找", "等", "给",
    "送", "借", "还", "换", "穿", "戴", "洗", "睡", "醒", "哭", "笑", "爱", "喜欢", "怕", "懂", "知道", "认识",
    "觉得", "认为", "希望", "忘记", "记得", "告诉", "帮助", "开始", "结束", "完成", "住", "工作", "休息", "迟到",
    "到达", "离开", "进入", "出来", "进来", "下去", "上去", "看见", "听见", "遇到", "准备", "打算", "练习",
}
COMMON_ADJS = {
    "好", "坏", "大", "小", "多", "少", "长", "短", "高", "矮", "胖", "瘦", "快", "慢", "早", "晚", "新", "旧",
    "冷", "热", "凉", "暖", "贵", "便宜", "难", "容易", "远", "近", "忙", "累", "饿", "渴", "饱", "痛", "疼",
    "开心", "高兴", "难过", "伤心", "生气", "害怕", "紧张", "舒服", "漂亮", "好看", "好吃", "好喝", "好玩", "好听",
    "可爱", "聪明", "努力", "认真", "重要", "有名", "一样", "不同", "干净", "脏", "安静", "吵", "甜", "辣", "酸",
    "咸", "苦", "香", "臭", "黑", "白", "红", "蓝", "绿", "黄", "灰", "错", "对", "真", "假", "客气",
}
NOUN_SUFFIXES = (
    "老师", "学生", "医生", "病人", "朋友", "司机", "警察", "职员", "经理", "店", "馆", "院", "校", "局", "场",
    "厅", "站", "车", "机", "船", "书", "报", "茶", "饭", "菜", "面", "肉", "果", "水", "酒", "奶", "糖", "包",
    "子", "语", "文", "国", "人", "日", "天", "月", "年", "号", "午", "上", "下", "间", "房", "室", "脑", "话",
    "影", "歌", "花", "狗", "猫", "鸟", "鱼", "色", "鞋", "衣", "服", "裤", "裙", "帽",
)

POS_ALIAS_MAP = {
    "danh từ": "danh từ", "dt": "danh từ", "n": "danh từ", "n.": "danh từ", "noun": "danh từ",
    "động từ": "động từ", "đt": "động từ", "v": "động từ", "v.": "động từ", "verb": "động từ",
    "dt / đt": "động từ", "đt / dt": "động từ", "n/v": "động từ", "v/n": "động từ",
    "động-tân": "động-tân", "đt-tân": "động-tân", "động tân": "động-tân", "ly hợp": "động-tân", "vo": "động-tân",
    "tính từ": "tính từ", "tt": "tính từ", "adj": "tính từ", "adj.": "tính từ", "adjective": "tính từ",
    "đại từ": "đại từ", "đtừ": "đại từ", "pron": "đại từ", "pron.": "đại từ", "pronoun": "đại từ",
    "phó từ": "phó từ", "adv": "phó từ", "adv.": "phó từ", "adverb": "phó từ",
    "trợ từ": "trợ từ", "part": "trợ từ", "part.": "trợ từ", "particle": "trợ từ",
    "trợ đt": "trợ đt", "trợ động từ": "trợ đt", "động từ năng nguyện": "trợ đt", "modal": "trợ đt", "aux": "trợ đt",
    "lượng từ": "lượng từ", "lt": "lượng từ", "mw": "lượng từ", "clf": "lượng từ", "classifier": "lượng từ",
    "giới từ": "giới từ", "giới/đt": "giới từ", "prep": "giới từ", "prep.": "giới từ",
    "liên từ": "liên từ", "conj": "liên từ", "conj.": "liên từ",
    "số từ": "số từ", "num": "số từ", "num.": "số từ",
    "phương vị": "phương vị", "phương vị từ": "phương vị", "loc": "phương vị",
    "thán từ": "thán từ", "int": "thán từ", "interj": "thán từ",
    "hậu tố": "hậu tố", "tiền tố": "hậu tố", "suffix": "hậu tố",
    "tên riêng": "tên riêng", "pn": "tên riêng", "proper": "tên riêng",
    "cụm danh từ": "cụm danh từ", "np": "cụm danh từ",
    "cụm động từ": "cụm động từ", "vp": "cụm động từ",
    "cụm tính từ": "cụm tính từ", "ap": "cụm tính từ",
    "cụm từ": "cụm từ", "phrase": "cụm từ",
}

GREETING_PHRASES = {"你好", "您好", "大家好", "你们好", "早上好", "晚上好", "下午好", "不客气", "不用谢", "对不起", "没关系", "再见", "明天见", "谢谢"}


def normalize_pos(raw_pos: str) -> str:
    p = re.sub(r"\s+", " ", (raw_pos or "").strip().lower())
    if not p:
        return ""
    if p in POS_ALIAS_MAP:
        return POS_ALIAS_MAP[p]
    # Keep canonical labels if already exact
    if p in POS_CATEGORIES:
        return p
    return ""


def _classify_phrase(hz: str, meaning_l: str) -> str:
    if hz in GREETING_PHRASES:
        return "cụm từ"
    # Adjective phrase: 很/太/真/非常 + ...
    if hz.startswith(("很", "太", "真", "非常", "挺", "有点", "特别")) and len(hz) <= 5:
        if any(adj in hz[1:] for adj in ("好", "忙", "大", "小", "多", "少", "高", "矮", "冷", "热", "贵", "漂亮", "开心", "高兴", "好吃", "好看")):
            return "cụm tính từ"
    # Noun phrase: num/quant + classifier + noun, or adj + 的 + noun, or ends with noun/localizer
    if re.match(r"^(?:[零一二两三四五六七八九十百千万几多少这那]|很多|一些|许多)[个只口位本件条杯碗张台辆次遍岁块元种双对套瓶间家]", hz):
        return "cụm danh từ"
    if "的" in hz and not hz.endswith("的") and len(hz) >= 3:
        return "cụm danh từ"
    if hz.endswith(("上", "下", "前", "后", "里", "外", "旁边", "对面")) and not hz.startswith(("在", "去", "来")):
        return "cụm danh từ"
    # Verb phrase: starts with action/modal/polite verb or 在+place+V
    if hz.startswith(("请", "去", "来", "想", "要", "会", "能", "坐", "打", "做", "吃", "喝", "买", "卖", "看", "听", "说", "读", "写", "学", "问", "帮", "给", "带", "找", "穿", "洗", "玩", "开", "关", "上", "下")):
        return "cụm động từ"
    if any(meaning_l.startswith(vp) for vp in ("đi ", "ăn ", "uống ", "mua ", "bán ", "xem ", "nghe ", "nói ", "đọc ", "viết ", "học ", "làm ", "nấu ", "mời ", "hỏi ", "chơi ", "ngủ ", "mặc ", "rửa ", "gặp ")):
        return "cụm động từ"
    if any(np_hint in meaning_l for np_hint in ("của ", "một ít", "rất nhiều", "cái ", "con ", "người ", "trên ", "dưới ", "trước ", "sau ")):
        return "cụm danh từ"
    # Default multi-word fallback
    return "cụm từ"


def classify_entry(hanzi: str, meaning: str = "", pos: str = "", pinyin: str = "") -> str:
    """Return canonical Vietnamese grammatical category for a Chinese word or phrase."""
    raw_hz = (hanzi or "").strip()
    primary_hz = re.sub(r"\s*[（(][^）)]*[）)]", "", raw_hz).split("/")[0].strip()
    meaning_l = (meaning or "").strip().lower()
    pinyin_s = (pinyin or "").strip()

    # 1. Respect explicit valid POS (ignore blank or generic "mở rộng" / "từ vựng")
    norm = normalize_pos(pos)
    if norm and norm not in ("mở rộng", "từ vựng"):
        # Upgrade generic "cụm từ" into more specific cụm danh từ / cụm động từ / cụm tính từ when clear
        if norm == "cụm từ" and primary_hz not in GREETING_PHRASES:
            return _classify_phrase(primary_hz, meaning_l)
        return norm

    # 2. Proper nouns: capitalized pinyin
    if pinyin_s and re.match(r"^[A-ZÀ-Ỹ]", pinyin_s) and not primary_hz.startswith(("我", "你", "他", "她", "它", "这", "那")):
        if len(primary_hz) <= 4 and not any(v in meaning_l for v in ("thầy ", "cô ", "anh ", "chị ")):
            return "tên riêng"

    # 3. Exact single/common word lookups
    if primary_hz in GREETING_PHRASES:
        return "cụm từ"
    if primary_hz in PRONOUNS:
        return "đại từ"
    if primary_hz in PARTICLES:
        return "trợ từ"
    if primary_hz in MODAL_VERBS:
        return "trợ đt"
    if primary_hz in CLASSIFIERS:
        return "lượng từ"
    if primary_hz in ADVERBS:
        return "phó từ"
    if primary_hz in CONJUNCTIONS:
        return "liên từ"
    if primary_hz in PREPOSITIONS:
        return "giới từ"
    if primary_hz in NUMERALS:
        return "số từ"
    if primary_hz in LOCALIZERS:
        return "phương vị"
    if primary_hz in INTERJECTIONS:
        return "thán từ"
    if primary_hz in SUFFIXES:
        return "hậu tố"
    if primary_hz in VERB_OBJECT_SET:
        return "động-tân"
    if primary_hz in COMMON_ADJS:
        return "tính từ"
    if primary_hz in COMMON_VERBS:
        return "động từ"

    # 4. Meaning-based exact clues
    if "lượng từ" in meaning_l:
        return "lượng từ"
    if "trợ từ" in meaning_l:
        return "trợ từ"
    if "hậu tố" in meaning_l:
        return "hậu tố"
    if "phó từ" in meaning_l:
        return "phó từ"
    if "kính ngữ" in meaning_l:
        return "đại từ"

    # 5. Multi-character phrases (containing spaces, num+clf+N, adj+的+N, or >= 4 CJK chars)
    cjk_only = re.sub(r"[^\u4e00-\u9fff]", "", primary_hz)
    if re.match(r"^(?:[零一二两三四五六七八九十百千万几多少这那]|很多|一些|许多)[个只口位本件条杯碗张台辆次遍岁块元种双对套瓶间家]", cjk_only) and len(cjk_only) >= 3:
        return "cụm danh từ"
    if "的" in cjk_only and not cjk_only.endswith("的") and len(cjk_only) >= 3:
        return "cụm danh từ"
    if " " in primary_hz or len(cjk_only) >= 4:
        return _classify_phrase(primary_hz, meaning_l)
    if len(cjk_only) == 3:
        if any(cjk_only.endswith(sf) for sf in NOUN_SUFFIXES):
            return "danh từ"
        return _classify_phrase(primary_hz, meaning_l)

    # 6. 1-2 character heuristics
    if any(cjk_only.endswith(sf) for sf in NOUN_SUFFIXES):
        return "danh từ"
    if any(meaning_l.startswith(p) for p in ("rất ", "khá ", "quá ", "hơi ", "màu ", "đẹp", "ngon", "xinh", "nhỏ", "lớn", "to,", "cao", "thấp")):
        return "tính từ"
    if any(meaning_l.startswith(v) for v in ("ăn", "uống", "đi", "đến", "về", "mua", "bán", "xem", "nhìn", "nghe", "nói", "đọc", "viết", "học", "dạy", "làm", "nấu", "ngủ", "mời", "hỏi", "trả lời", "cảm ơn", "xin lỗi", "tạm biệt", "gặp", "chơi", "nghỉ", "mặc", "vẽ", "nhớ", "thích", "yêu", "biết", "muốn", "có thể")):
        return "động từ"
    if "năm " in meaning_l or "tháng" in meaning_l or "tuần" in meaning_l or "thứ " in meaning_l or "buổi " in meaning_l or "giờ" in meaning_l or "phút" in meaning_l:
        return "danh từ"

    return "danh từ"


def is_phrase_pos(pos: str) -> bool:
    return (pos or "").strip().lower() in PHRASE_CATEGORIES


def phrase_category_for(pos: str) -> str:
    p = (pos or "").strip().lower()
    mapping = {
        "cụm danh từ": "Cụm danh từ",
        "cụm động từ": "Cụm động từ",
        "cụm tính từ": "Cụm tính từ",
        "cụm từ": "Cụm từ giao tiếp",
    }
    return mapping.get(p, "Cụm từ bổ sung")


def enrich_words(words: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Auto-classify every word/phrase and return (enriched_words, pos_counts)."""
    counts: dict[str, int] = {}
    out: list[dict[str, Any]] = []
    for w in words:
        item = dict(w)
        detected = classify_entry(
            hanzi=str(item.get("hanzi", "")),
            meaning=str(item.get("meaning", "")),
            pos=str(item.get("pos", "")),
            pinyin=str(item.get("pinyin", "")),
        )
        item["pos"] = detected
        counts[detected] = counts.get(detected, 0) + 1
        out.append(item)
    return out, counts
