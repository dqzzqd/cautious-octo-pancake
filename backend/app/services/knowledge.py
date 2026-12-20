from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
KNOWLEDGE_PATH = DATA_DIR / "knowledge.json"

# 中文关键词 → 内部症状标签，用于把口语查询映射到知识条目的 tags
TAG_KEYWORDS = {
    "hot_flash": ["潮热", "发热", "燥热", "一阵阵热", "轰热"],
    "night_sweats": ["盗汗", "出汗", "热醒", "湿透"],
    "insomnia": ["失眠", "睡不着", "入睡困难", "睡不好", "没睡好", "睡不踏实"],
    "night_awakenings": ["夜醒", "醒来", "醒了", "起夜"],
    "fatigue": ["累", "疲劳", "乏力", "没力气", "疲惫"],
    "mood": ["烦躁", "焦虑", "心情", "难过", "情绪", "烦", "想哭"],
    "anxiety": ["焦虑", "心慌", "紧张"],
    "bone": ["骨", "钙", "维生素D", "维生素 D"],
    "exercise": ["运动", "锻炼", "走路", "散步"],
    "sleep": ["睡眠", "睡觉", "入睡"],
    "mht": ["激素", "激素治疗", "MHT", "HRT"],
    "red_flag": ["出血", "胸痛", "呼吸困难", "晕厥"],
    "communication": ["沟通", "家人", "伴侣", "老公", "丈夫", "子女"],
    "record": ["记录", "记下", "打卡"],
    "lifestyle": ["饮食", "咖啡", "酒精", "辛辣", "体重"],
    "doctor": ["医生", "就医", "看病", "门诊"],
    "palpitations": ["心慌", "心悸", "心跳快", "心跳"],
    "joint_pain": ["关节", "肌肉痛", "身上疼", "腰酸背痛"],
    "memory": ["记性", "忘事", "记忆力", "注意力"],
    "dryness": ["干涩", "泌尿", "尿频", "尿痛"],
    "weight": ["体重", "胖", "减肥", "发福", "变重"],
    "skin_hair": ["皮肤", "头发", "脱发", "掉发"],
    "pelvic": ["漏尿", "尿失禁", "盆底"],
    "sex": ["性生活", "性欲", "性交", "同房", "亲密"],
    "cardio": ["血压", "血脂", "血糖", "心血管", "心脏", "代谢"],
}


@dataclass(frozen=True)
class KnowledgeEntry:
    id: str
    title: str
    source: str
    publisher: str
    published_at: str
    scope: str
    content: str
    url: str
    version: str
    tags: tuple[str, ...]
    review_status: str

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "source": self.source,
            "publisher": self.publisher,
            "published_at": self.published_at,
            "scope": self.scope,
            "content": self.content,
            "url": self.url,
            "version": self.version,
            "tags": list(self.tags),
            "review_status": self.review_status,
        }


@lru_cache
def load_entries() -> tuple[KnowledgeEntry, ...]:
    raw = json.loads(KNOWLEDGE_PATH.read_text(encoding="utf-8"))
    entries = []
    for item in raw.get("entries", []):
        entries.append(
            KnowledgeEntry(
                id=item["id"],
                title=item["title"],
                source=item.get("source", ""),
                publisher=item.get("publisher", ""),
                published_at=item.get("published_at", ""),
                scope=item.get("scope", ""),
                content=item["content"],
                url=item.get("url", ""),
                version=item.get("version", ""),
                tags=tuple(item.get("tags", [])),
                review_status=item.get("review_status", "待专业人员复核"),
            )
        )
    return tuple(entries)


def get(entry_id: str) -> KnowledgeEntry | None:
    for entry in load_entries():
        if entry.id == entry_id:
            return entry
    return None


def tags_from_text(text: str) -> set[str]:
    found: set[str] = set()
    if not text:
        return found
    for tag, words in TAG_KEYWORDS.items():
        if tag in text or any(word in text for word in words):
            found.add(tag)
    return found


def _bigrams(text: str) -> set[str]:
    text = "".join(ch for ch in text if not ch.isspace())
    if len(text) < 2:
        return {text} if text else set()
    return {text[i : i + 2] for i in range(len(text) - 1)}


def retrieve(query: str = "", tags: list[str] | set[str] | None = None, k: int = 3) -> list[KnowledgeEntry]:
    """轻量检索：标签命中 + 字符二元组重叠，完全确定性，不依赖向量库。"""
    query_tags = set(tags or []) | tags_from_text(query)
    query_bi = _bigrams(query or "")
    scored: list[tuple[float, KnowledgeEntry]] = []

    for entry in load_entries():
        entry_tags = set(entry.tags)
        tag_hits = len(query_tags & entry_tags)
        text_bi = _bigrams(entry.title + entry.content)
        overlap = len(query_bi & text_bi)
        score = tag_hits * 3 + min(overlap, 8) * 0.5
        if score > 0:
            scored.append((score, entry))

    scored.sort(key=lambda item: (-item[0], item[1].id))
    return [entry for _, entry in scored[:k]]
