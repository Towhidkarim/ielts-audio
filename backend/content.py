"""Question bank access and test assembly."""
from __future__ import annotations

import json
import random
from datetime import datetime
from functools import lru_cache

from .config import QUESTIONS_FILE
from .schemas import BankQuestion, CueCard, Test, TestItem


@lru_cache(maxsize=1)
def bank() -> dict:
    return json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))


def _card_item(card: dict, index: int, pre: list[str], prep_s: int, max_s: int) -> TestItem:
    c = card["cue_card"]
    return TestItem(index=index, question_id=card["id"], part=2, topic=card["topic"], text=c["prompt"],
                    kind="cue_card", cue_card=CueCard(**c), pre=pre, prep_s=prep_s, max_s=max_s)


def list_questions() -> list[BankQuestion]:
    b = bank()
    out = []
    for group in ("part1_opening_topics", "part1_topics"):
        for t in b[group]:
            out += [BankQuestion(id=q["id"], part=1, topic=t["topic"], text=q["text"]) for q in t["questions"]]
    for card in b["part2_cards"]:
        out.append(BankQuestion(id=card["id"], part=2, topic=card["topic"], text=card["cue_card"]["prompt"]))
        out += [BankQuestion(id=q["id"], part=3, topic=card["topic"], text=q["text"]) for q in card["part3"]]
    return out


def new_test_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{random.randint(0, 0xFFF):03x}"


def assemble_full(rng: random.Random | None = None) -> Test:
    """Part 1 (opening topic + 2 topics) -> Part 2 cue card + rounding-off -> Part 3, following test_template."""
    rng = rng or random.Random()
    b = bank()
    tpl = b["test_template"]
    p1, p2, p3 = tpl["part1"], tpl["part2"], tpl["part3"]
    items: list[TestItem] = []

    topics = [rng.choice(b["part1_opening_topics"])] + rng.sample(b["part1_topics"], p1["other_topics"])
    for ti, (topic, n) in enumerate(zip(topics, p1["questions_per_topic"])):
        for qi, q in enumerate(topic["questions"][:n]):
            pre = []
            if ti == 0 and qi == 0:
                pre = ["ex_intro", "ex_part1_intro"]
            elif qi == 0:
                pre = ["ex_part1_next_topic"]
            items.append(TestItem(index=len(items), question_id=q["id"], part=1, topic=topic["topic"],
                                  text=q["text"], pre=pre, max_s=p1["answer_cap_s"]))

    card = rng.choice(b["part2_cards"])
    items.append(_card_item(card, len(items), ["ex_part2_intro"], p2["prep_s"], p2["max_speak_s"]))
    ro = card["rounding_off"]
    items.append(TestItem(index=len(items), question_id=ro["id"], part=2, topic=card["topic"], text=ro["text"],
                          pre=["ex_part2_stop"], max_s=20))

    for qi, q in enumerate(card["part3"][: p3["questions"]]):
        items.append(TestItem(index=len(items), question_id=q["id"], part=3, topic=card["topic"], text=q["text"],
                              pre=["ex_part3_intro"] if qi == 0 else [], max_s=p3["answer_cap_s"]))

    return Test(id=new_test_id(), mode="full", created=datetime.now().isoformat(timespec="seconds"),
                items=items, outro=["ex_end"])


def assemble_single(question_id: str) -> Test:
    b = bank()
    tpl = b["test_template"]
    item: TestItem | None = None
    for group in ("part1_opening_topics", "part1_topics"):
        for t in b[group]:
            for q in t["questions"]:
                if q["id"] == question_id:
                    item = TestItem(index=0, question_id=q["id"], part=1, topic=t["topic"], text=q["text"],
                                    max_s=tpl["part1"]["answer_cap_s"])
    for card in b["part2_cards"]:
        if card["id"] == question_id:
            item = _card_item(card, 0, [], tpl["part2"]["prep_s"], tpl["part2"]["max_speak_s"])
        for q in card["part3"]:
            if q["id"] == question_id:
                item = TestItem(index=0, question_id=q["id"], part=3, topic=card["topic"], text=q["text"],
                                max_s=tpl["part3"]["answer_cap_s"])
    if item is None:
        raise KeyError(question_id)
    return Test(id=new_test_id(), mode="single", created=datetime.now().isoformat(timespec="seconds"), items=[item])
