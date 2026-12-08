#!/usr/bin/env python3
"""Generate the complete public vocabulary from reviewed fields, TSL source files, and CMUdict.

Required source inputs under `.tmp/tsl-migration/input/`:
  TSL_12_stats.csv
  TSL_12_definitions.xlsx
  TSL_12_lemmatized_for_teaching.csv
  cmudict.dict

Reviewed public fields: sources/reviewed-vocabulary.json.
No legacy word-list data is read. The reviewed fields must contain exactly the
TSL headwords in official frequency order, with reviewed Chinese meanings and
original English examples. Source hashes and provenance are in
sources/manifest.json.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT / ".tmp" / "tsl-migration"
SOURCE_URL = "https://www.newgeneralservicelist.com/toeic-service-list"
TSL_FILES = {
    "TSL_12_stats.csv": "https://www.newgeneralservicelist.com/s/TSL_12_stats.csv",
    "TSL_12_definitions.xlsx": "https://www.newgeneralservicelist.com/s/TSL_12_definitions.xlsx",
    "TSL_12_lemmatized_for_teaching.csv": "https://www.newgeneralservicelist.com/s/TSL_12_lemmatized_for_teaching.csv",
}
CMU_URL = "https://raw.githubusercontent.com/cmusphinx/cmudict/master/cmudict.dict"
ECDICT_URL = "https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv"
WORDNET_URL = "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip"
CMU_MAP = {
    "AA": "ɑ", "AE": "æ", "AH": "ʌ", "AO": "ɔ", "AW": "aʊ", "AY": "aɪ",
    "EH": "ɛ", "ER": "ɝ", "EY": "eɪ", "IH": "ɪ", "IY": "i", "OW": "oʊ",
    "OY": "ɔɪ", "UH": "ʊ", "UW": "u", "B": "b", "CH": "tʃ", "D": "d",
    "DH": "ð", "F": "f", "G": "ɡ", "HH": "h", "JH": "dʒ", "K": "k",
    "L": "l", "M": "m", "N": "n", "NG": "ŋ", "P": "p", "R": "r",
    "S": "s", "SH": "ʃ", "T": "t", "TH": "θ", "V": "v", "W": "w",
    "Y": "j", "Z": "z", "ZH": "ʒ",
}
# These are reviewed sense-specific pronunciation choices, not mechanical
# vowel substitutions. The final example must express the same sense.
SENSE_PRONUNCIATIONS = {
    "refund": "R IY1 F AH2 N D",  # noun, returned payment
    "impact": "IH1 M P AE0 K T",  # noun, effect
    "upgrade": "AH1 P G R EY2 D",  # noun, improved seat/service
    "coordinate": "K OW0 AO1 R D AH0 N EY2 T",  # verb
    "buffet": "B AH0 F EY1",  # self-service meal
    "alternate": "AO1 L T ER0 N AH0 T",  # adjective/noun
    "duplicate": "D UW1 P L AH0 K EY2 T",  # verb
    "insert": "IH2 N S ER1 T",  # verb
    "escort": "EH0 S K AO1 R T",  # verb
    "approximate": "AH0 P R AA1 K S AH0 M AH0 T",  # adjective, estimated
    "downtown": "D AW2 N T AW1 N",  # adjective, city centre
    "coworker": "K OW1 W ER2 K ER0",
    "attendee": "AH0 T EH2 N D IY1",
    "overnight": "OW2 V ER0 N AY1 T",  # adverb
    "trainee": "T R EY2 N IY1",
    "baseball": "B EY1 S B AO2 L",
    "duration": "D UH0 R EY1 SH AH0 N",
    "sightsee": "S AY1 T S IY2",
    "overdue": "OW2 V ER0 D UW1",
    "businessperson": "B IH1 Z N AH0 S // P ER2 S AH0 N",
    "overhead": "OW1 V ER0 HH EH2 D",  # noun, operating costs
    "nominate": "N AA1 M AH0 N EY2 T",  # verb, not adjective
    "overlook": "OW2 V ER0 L UH1 K",  # verb
    "accent": "AE1 K S EH2 N T",  # noun, way of speaking
    "nationwide": "N EY2 SH AH0 N W AY1 D",
    "overcharge": "OW2 V ER0 CH AA1 R JH",  # verb
    "oversee": "OW2 V ER0 S IY1",  # verb
    "lightweight": "L AY1 T // W EY2 T",  # adjective
    "overpay": "OW2 V ER0 P EY1",  # verb
    "relocation": "R IY2 L OW2 K EY1 SH AH0 N",
    "ice cream": "AY1 S | K R IY2 M",
    "by-law": "B AY1 L AO2",
    # Default chosen sense for the reviewed entry; words whose final draft uses
    # another sense must be changed here rather than silently mispronounced.
    "address": "AH0 D R EH1 S",
    "conduct": "K AA1 N D AH0 K T",
    "permit": "P ER1 M IH2 T",
    "present": "P R EH1 Z AH0 N T",
    "project": "P R AA1 JH EH0 K T",
    "record": "R EH1 K ER0 D",
    "subject": "S AH1 B JH IH0 K T",
    # CMUdict omissions: explicit American pronunciation, no generated vowels.
    "résumé": "R EH1 Z AH0 M EY2",
    "distractor": "D IH0 S T R AE1 K T ER0",
    "vend": "V EH1 N D",
    "fundraise": "F AH1 N D R EY2 Z",
    "repairperson": "R IH0 P EH1 R P ER2 S AH0 N",
    "housekeep": "HH AW1 S K IY2 P",
    "e-book": "IY1 B UH2 K",
}
VARIANTS = {
    "café": "cafe", "résumé": "resume", "entrée": "entree",
    "e-book": "ebook", "passerby": "passerby", "passers-by": "passerby",
    "cooperate": "cooperate", "co-operation": "cooperation",
    "merchandise": "merchandise", "renovation": "renovation",
}


def parse_cmu(text: str) -> dict[str, list[list[str]]]:
    result: dict[str, list[list[str]]] = {}
    for line in text.splitlines():
        if line.startswith(";;;") or not line.strip():
            continue
        fields = line.split()
        key = fields[0].lower()
        if re.search(r"\(\d+\)$", key):
            key = re.sub(r"\(\d+\)$", "", key)
        result.setdefault(key, []).append(fields[1:])
    return result


# Legal English syllable onsets used to place stress before the syllable.
# Algorithm independently implemented from standard CMU stress conventions;
# see sources/NOTICE.md for the reference implementation and its MIT license.
ONSETS = {tuple(o.split()) for o in """
P R|P L|B R|B L|T R|D R|K R|K L|G R|G L|F R|F L|TH R|SH R|S P|S T|S K|S M|S N|S L|S W|S F|S K R|S K W
T W|D W|K W|G W|TH W|P Y|B Y|F Y|M Y|K Y|V Y|HH Y|N Y|L Y|S P R|S P L|S T R|S K R|S K W|S K Y|S P Y
""".replace("\n", "|").split("|") if o.strip()}


def phones_to_ipa(phones: list[str]) -> str:
    """CMU ARPABET to General American IPA, stress before syllable onset.

    A pipe marks a reviewed multiword or compound-syllable boundary and is not
    an English phoneme. It prevents an onset spanning a morpheme boundary.
    """
    output = []
    for phone in phones:
        if phone in {"|", "//"}:
            output.append({"ipa": " " if phone == "|" else "", "vowel": False, "stress": None, "arpabet": phone})
            continue
        match = re.fullmatch(r"([A-Z]+)([012])?", phone)
        if not match:
            raise ValueError(f"Unknown CMU phone: {phone}")
        symbol, stress = match.groups()
        if symbol not in CMU_MAP:
            raise ValueError(f"Unmapped CMU phone: {phone}")
        vowel = symbol in {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY", "OW", "OY", "UH", "UW"}
        ipa = CMU_MAP[symbol]
        if stress == "0" and symbol in {"AH", "ER"}:
            ipa = {"AH": "ə", "ER": "ɚ"}[symbol]
        output.append({"ipa": ipa, "vowel": vowel, "stress": stress, "arpabet": symbol})
    marks = {}
    previous_vowel = -1
    for i, phone in enumerate(output):
        if not phone["vowel"]:
            continue
        if phone["stress"] in {"1", "2"}:
            consonants = []
            for p in reversed(output[previous_vowel + 1:i]):
                if p["arpabet"] in {"|", "//"}:
                    break
                consonants.insert(0, p["arpabet"])
            start = i
            for n in range(len(consonants), 0, -1):
                tail = tuple(consonants[-n:])
                if tail in ONSETS or (n == 1 and tail[0] != "NG"):
                    start = i - n
                    break
            if previous_vowel == -1:
                start = 0
            marks[start] = "ˈ" if phone["stress"] == "1" else "ˌ"
        previous_vowel = i
    # Keep primary stress on monosyllabic words for learners.
    rendered = "".join(marks.get(i, "") + p["ipa"] for i, p in enumerate(output))
    return "/" + rendered + "/"


def pronunciation(word: str, cmu: dict[str, list[list[str]]]) -> tuple[str, str]:
    lookup = word.lower()
    choices = [lookup]
    if lookup in VARIANTS:
        choices.append(VARIANTS[lookup])
    if "-" in lookup:
        choices.append(lookup.replace("-", " "))
    if lookup in SENSE_PRONUNCIATIONS:
        return phones_to_ipa(SENSE_PRONUNCIATIONS[lookup].split()), "cmu-sense-override"
    for key in choices:
        if key in cmu:
            phones = cmu[key][0]
            # Multiword entries are emitted per token, with spaces preserved.
            return phones_to_ipa(phones), f"cmu:{key}"
    # A hyphenated compound not in CMU is read as its component words, only if
    # every component is independently present. No vowel/stress is invented.
    parts = lookup.replace("-", " ").split()
    if len(parts) > 1 and all(p in cmu for p in parts):
        return " ".join(phones_to_ipa(cmu[p][0]) for p in parts), "cmu-components"
    raise ValueError(f"CMU pronunciation missing for {word}; manual review required")


# Reviewed entries are grouped into a small, stable set of learning topics.
# This mapping changes only the Chinese category label, never the TSL headword,
# the reviewed meaning, or the original example sentence.
TOPIC_RULES = [
    ("航空与公共交通", ["航空", "机场", "航班", "渡轮", "公共交通", "交通", "通勤", "出行", "铁路", "租车", "车辆", "汽车", "驾驶", "骑行", "停车", "道路", "城市设施", "接送"]),
    ("旅游与休闲", ["旅游", "旅行", "度假", "户外", "探险", "水上", "海滨", "休闲", "娱乐", "体育", "运动", "演出", "演艺", "电影", "音乐", "艺术", "文化", "摄影", "兴趣", "节庆", "庆典", "周年", "参观", "竞赛", "乡村"]),
    ("酒店与住宿", ["酒店", "住宿", "旅馆", "前台", "家具", "家居", "家庭", "家政", "室内", "装修", "物业", "住所", "房产", "房屋租赁"]),
    ("餐饮与食品", ["餐饮", "餐厅", "食物", "食品", "饮食", "烹饪", "烘焙", "厨房", "食用"]),
    ("商务沟通", ["商务", "会议", "演讲", "沟通", "文书", "电话", "语言", "表达", "官方公告", "阅读", "出版", "新闻", "媒体", "信件", "邮件配送"]),
    ("办公与行政", ["办公", "办公室", "行政", "文件", "资料", "印刷", "档案", "申请手续", "规章制度", "规则", "定制服务"]),
    ("企业与项目管理", ["企业", "公司", "项目", "工程", "建筑", "施工", "经营管理", "商业", "创业", "工作管理", "计划", "方案", "预算管理", "成本管理", "工时"]),
    ("人力资源与职场", ["职场", "人力", "员工", "求职", "招聘", "就业", "职业", "薪资", "薪酬", "绩效", "劳动", "工作", "人事", "职位"]),
    ("客户服务", ["客户", "服务", "售后", "接待", "投诉", "保险", "咨询"]),
    ("市场与销售", ["市场", "销售", "营销", "促销", "品牌", "采购", "供应", "连锁", "零售", "商业贸易", "国际贸易", "全球贸易", "贸易"]),
    ("购物与消费", ["购物", "消费", "商品", "商店", "超市", "珠宝", "服装", "服饰", "个人物品", "随身物品", "美容"]),
    ("财务与金融", ["财务", "金融", "银行", "货币", "税务", "投资理财", "理财", "费用", "账单", "票据", "价格", "会计", "薪酬税务"]),
    ("物流与仓储", ["物流", "仓储", "货运", "运输", "邮寄", "邮政", "快递", "货物", "物品包装", "度量"]),
    ("科技与网络", ["科技", "网络", "计算机", "电脑", "数码", "软件", "信息", "数据", "电子设备", "电子", "技术", "通信", "电力", "能源"]),
    ("生产与维修", ["生产", "制造", "工业", "维修", "设备", "设施", "材料", "纺织", "木工", "质量控制", "产品"]),
    ("健康与医疗", ["健康", "医疗", "医药", "身体", "健身", "营养", "卫生", "就诊", "个人护理"]),
    ("安全与法规", ["安全", "法律", "法规", "合同", "知识产权", "应急", "消防", "财产", "隐私", "权限"]),
    ("教育与培训", ["教育", "培训", "学习", "学校", "校园", "学术", "科学", "技能", "知识"]),
    ("社会与公益", ["公益", "慈善", "社会", "政府", "外交", "社区", "人际", "社交", "家庭职场", "外貌"]),
    ("环境与农业", ["环境", "环保", "天气", "自然", "农业", "灾害", "动物", "昆虫", "园艺", "清洁", "生态"]),
    ("日常生活", ["日常", "时间", "频率", "情绪", "生活服务", "失物", "军事"]),
]


def normalize_topic(topic: str) -> str:
    for category, keywords in TOPIC_RULES:
        if any(keyword in topic for keyword in keywords):
            return category
    return {
        "频率": "日常生活", "评价": "商务沟通", "事件": "日常生活",
        "问题分析": "办公与行政", "问题管理": "办公与行政", "分析研究": "办公与行政",
        "比较分析": "办公与行政", "个人目标": "人力资源与职场", "青少年": "日常生活",
        "昆虫": "环境与农业", "外貌": "社会与公益", "材料": "生产与维修",
        "度量": "物流与仓储", "军事": "安全与法规", "工作": "人力资源与职场",
        "商业": "企业与项目管理", "社会": "社会与公益", "全球贸易": "市场与销售",
        "阅读": "商务沟通", "报告": "办公与行政", "规则": "安全与法规",
        "医疗": "健康与医疗", "医疗援助": "健康与医疗", "保险": "客户服务",
        "学习": "教育与培训", "创作": "旅游与休闲", "经济": "财务与金融",
        "货币": "财务与金融", "教育": "教育与培训", "科学实验": "教育与培训",
    }.get(topic, "办公与行政")


def main() -> None:
    stats_path = WORK / "input" / "TSL_12_stats.csv"
    with stats_path.open(encoding="latin-1", newline="") as fh:
        official = list(csv.DictReader(fh))
    official_words = [row["Word"].strip() for row in official]
    if len(official_words) != 1250 or len(set(official_words)) != 1250:
        raise ValueError("TSL 1.2 must contain exactly 1250 unique headwords")

    cmu_text = (WORK / "input" / "cmudict.dict").read_text(encoding="utf-8")
    cmu = parse_cmu(cmu_text)
    drafts = json.loads((ROOT / "sources" / "reviewed-vocabulary.json").read_text(encoding="utf-8"))
    if len(drafts) != 1250:
        raise ValueError("reviewed-vocabulary.json must contain exactly 1250 rows")
    if [r.get("word") for r in drafts] != official_words:
        raise ValueError("Reviewed public fields do not exactly match the official TSL order")

    result = []
    for idx, row in enumerate(drafts, 1):
        word = row["word"]
        ipa, ipa_source = pronunciation(word, cmu)
        meaning = row["meaning"].strip()
        example = " ".join(row["example"].strip().split())
        topic = normalize_topic(row["topic"].strip())
        if not meaning or not example or not topic:
            raise ValueError(f"Empty reviewed field: {word}")
        if not example.endswith((".", "?", "!")):
            raise ValueError(f"Example lacks sentence-final punctuation: {word}")
        if " " not in word and "-" not in word:
            if not re.search(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])", example, re.I):
                raise ValueError(f"Example does not contain the headword: {word}")
        elif word.lower() not in example.lower():
            raise ValueError(f"Example does not contain the phrase: {word}")
        result.append({
            "id": idx,
            "topic": topic,
            "word": word,
            "phonetic": ipa,
            "meaning": meaning,
            "example": example,
            "source": "TSL 1.2 (headword and order); reviewed meaning; project-original example",
            "license": "CC BY-SA 4.0 (TSL-derived vocabulary); example: project original",
            "phonetic_source": ipa_source,
        })
    (ROOT / "words.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    manifest = {
        "name": "TOEIC Service List (TSL) 1.2 derived learning vocabulary",
        "version": 1,
        "count": len(result),
        "official_headwords_sha256": hashlib.sha256("\n".join(official_words).encode()).hexdigest(),
        "selection": "All 1250 official TSL 1.2 headwords, in official frequency order; no TFLAT data.",
        "tsl": {"url": SOURCE_URL, "files": TSL_FILES, "license": "CC BY-SA 4.0"},
        "references": {"ecdict": {"url": ECDICT_URL, "license": "MIT", "role": "Chinese meaning candidate only; meanings reviewed per entry"}, "wordnet": {"url": WORDNET_URL, "license": "Princeton WordNet license", "role": "Sense disambiguation reference only; no examples copied"}},
        "pronunciation": {"url": CMU_URL, "license": "BSD-2-Clause", "method": "CMU phones to IPA; AH/ER unstressed reduced; no global STRUT substitution", "sense_overrides": sorted(SENSE_PRONUNCIATIONS)},
        "examples": "Original sentences written for this project and reviewed during vocabulary migration; review notes and drafts are not part of the public repository. Not presented as ETS or corpus quotations.",
        "source_sha256": {name: hashlib.sha256((WORK / "input" / name).read_bytes()).hexdigest() for name in [*TSL_FILES, "cmudict.dict"]},
        "reviewed_public_fields_sha256": hashlib.sha256((ROOT / "sources" / "reviewed-vocabulary.json").read_bytes()).hexdigest(),
    }
    (ROOT / "sources" / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built {len(result)} reviewed TSL entries")


if __name__ == "__main__":
    main()
