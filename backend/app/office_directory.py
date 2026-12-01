"""Answer narrowly scoped office location and contact requests from cited facts."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re


_PHONE = re.compile(r"전화(?:번호)?|연락처|연락(?:할)?번호|어떻게연락|문의처|어디에문의|(?:사무실|행정실)번호|대표(?:번호|내선)|내선(?:번호)?|몇번으로|tel")
_LOCATION = re.compile(r"위치|(?:어느|무슨|어떤)(?:캠퍼스|건물)|캠퍼스|건물|호실|호수|몇(?:층|호)|어디|방문|주소|찾아(?:오|가|갈)|오시는길|가는길")
_ROOM_DETAIL = re.compile(r"호실|호수|몇(?:층|호(?!관))")
_OFFICE_LOCATION = re.compile(r"사무실|행정실|안내데스크")
_OFFICE_PHONE = re.compile(r"(?:사무실|행정실|안내데스크)(?:의)?(?:대표)?(?:전화(?:번호)?|연락처|내선(?:번호)?|번호|문의처)")
_BUILDING_AND_OFFICE = re.compile(
    r"건물(?:위치)?(?:과|와|랑|및|하고)(?:학과|학부|전공)?사무실|"
    r"사무실(?:의)?(?:위치|호수|호실)(?:과|와|랑|및|하고)(?:학과|학부|전공)?건물"
)
_REQUEST_WORDS = re.compile(
    r"(?:국립부경대학교|국립부경대|부경대학교|부경대|공식안내를근거로|공식안내기준|공식안내|학교홈페이지기준|학교홈페이지|"
    r"방문하려면|직접방문하려면|방문하는경우|어느곳으로|어디로가야하나요|어디로가야돼요|어디로가야돼|어디에있나요|어디에있어|"
    r"찾아가려면|가려면|찾아가는길|찾아오시는길|찾아갈때|방문할때|위치하고있나요|연락하려면|어디로전화하면돼|전화어디로해야돼|"
    r"어떻게연락해|어떻게전화해|어떻게되나요|어떻게돼요|무엇인지|무엇이고|무엇인가요|뭔가요|뭐예요|몇번인가요|몇번이야|몇번이에요|몇번으로|뭐고|"
    r"방문장소|학과사무실|학부사무실|전공사무실|사무실|행정실|안내데스크|"
    r"대표전화번호|대표연락처|대표전화|대표내선|대표번호|전화번호|연락할번호|연락처|내선번호|내선|연락할|전화|번호|tel|"
    r"어디에문의하면돼|문의처|접수처|주소|캠퍼스|학과건물|학부건물|전공건물|건물번호|건물|문에적힌|호실|호수|위치|어디인지|어디인가요|어디예요|어디야|어디고|어디로|어디에|어디|몇층|몇호관|몇호|"
    r"찾아오시는|오시는길|가는길|찾아갈|방문|각각|정확히|간단히|같이|함께|알려주세요|알려주실래요|알려줄래|알려줘요|알려줘|알려주면|"
    r"알려주겠어|안내해주세요|안내해줘|궁금합니다|궁금해요|궁금해|있나요|있어요|있어|가나요|가야하나요|가야해|"
    r"무엇|공식|직접|어느|어떤|무슨|현재|지금|그리고|이랑|하고|이나|또는|및|까지|에있는|에서|으로|으로는|"
    r"으?로|부터|은|는|의|에|이|가|와|과|를|을|도|나|뭐|야|요|좀|만|한|다|랑|인지|고|해|함께|각|직원과통화)"
)
_ALNUM = re.compile(r"[^0-9a-z가-힣]")


def _compact(text: str) -> str:
    return _ALNUM.sub("", text.casefold())


@lru_cache(maxsize=1)
def _directory() -> tuple[dict[str, dict], re.Pattern[str]]:
    records = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    names = {_compact(name): record for record in records for name in [record["name"], *record.get("aliases", ())]}
    pattern = re.compile("|".join(re.escape(name) for name in sorted(names, key=len, reverse=True)))
    return names, pattern


@lru_cache(maxsize=1)
def _academic_buildings() -> dict[str, list[dict]]:
    data = Path(__file__).with_name("academic_buildings.json")
    return json.loads(data.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class OfficeAnswer:
    answer: str
    rows: list[dict]


def lookup(question: str) -> OfficeAnswer | None:
    """Keep compound topics and unverified entities on the regular search path."""
    text = _compact(question).replace("방번호", "호실")
    names, pattern = _directory()
    mentions = list(pattern.finditer(text))
    if not 1 <= len(mentions) <= 2:
        return None
    first, last = mentions[0], mentions[-1]
    record = names[last[0]]
    if first is not last and (
        text[first.end():last.start()] not in {"", "의"}
        or record["name"] not in names[first[0]].get("branches", ())
    ):
        return None
    remaining = text[:first.start()] + text[last.end():]
    if _REQUEST_WORDS.sub("", remaining):
        return None
    wants_phone = bool(_PHONE.search(remaining))
    # In “어디로 전화해?” the destination is a telephone number.
    physical = re.sub(r"어디(?:로)?전화|어디에문의", "연락", remaining)
    if office_phone := _OFFICE_PHONE.search(physical):
        # In “학과 위치와 사무실 전화번호”, the office qualifier belongs to the phone request.
        if _LOCATION.search(physical[:office_phone.start()]) or re.search(r"(?:학과|학부|전공)건물", physical):
            physical = _OFFICE_PHONE.sub("", physical)
    explicit_office = bool(_OFFICE_LOCATION.search(physical) or _ROOM_DETAIL.search(physical))
    wants_location = bool(_LOCATION.search(physical)) or (explicit_office and not wants_phone)
    if not (wants_location or wants_phone):
        return None
    name = record["name"]
    buildings = _academic_buildings().get(name)
    wants_building = wants_location and buildings is not None and (
        not explicit_office or bool(_BUILDING_AND_OFFICE.search(remaining))
    )
    wants_office = wants_location and (not wants_building or explicit_office)
    offices = [names[_compact(name)] for name in record["branches"]] if "branches" in record else [record]
    location_label = "사무실 위치" if buildings is not None else "위치"
    fields = [(key, label) for key, label, asked in (("location", location_label, wants_office), ("phone", "연락처", wants_phone)) if asked]
    rows = []
    answers = []

    def cite(name: str, fact: dict, sentence: str) -> str:
        index = len(rows) + 1
        rows.append({
            "id": f"office:{name}:{index}",
            "title": f"{name} {fact['title']}",
            "url": fact["url"],
            "content": sentence if name in sentence else f"{name} {sentence}",
            "metadata": {"rpc_name": "office_directory", "reviewed_campus_source": True},
        })
        return f"{sentence} [{index}]"

    if wants_building:
        if len(buildings) == 1:
            fact = buildings[0]
            answers.append(cite(name, fact, f"{name}에서 사용하는 건물은 **{fact['building']}**입니다."))
        elif buildings:
            building_lines = [f"- {cite(name, fact, fact['building'])}" for fact in buildings]
            answers.append(f"{name}에서 사용하는 건물이 여러 곳이에요.\n\n" + "\n".join(building_lines))
        else:
            answers.append(f"공식 안내에서 {name}의 사용 건물을 확인하기 어려워요.")

    if fields and len(offices) > 1:
        topics = "와 ".join(label for _, label in fields)
        answers.append(f"{name}의 {topics}를 전공별로 확인할 수 있어요.")

    for office in offices if fields else ():
        name = office["name"]
        facts = office.get("facts", ())
        lines = []
        if status := office.get("status"):
            lines.append(cite(name, status, f"{name}의 경우 {status['text']}"))
        for key, label in fields:
            selected = [fact for fact in facts if fact.get(key)]
            if not selected:
                lines.append(f"{name}의 {label}는 확인된 공식 안내에서 찾을 수 없습니다.")
                continue
            for fact in selected:
                qualifier = fact.get("label")
                if (key == "location" and office.get("check_location")) or fact["title"].startswith("2027학년도"):
                    qualifier = " / ".join(filter(None, (qualifier, fact["title"])))
                value = fact[key]
                if qualifier:
                    sentence = f"{qualifier} 기준으로 {name}의 {label}는 **{value}**입니다."
                elif key == "location" and label == "사무실 위치":
                    sentence = f"{name} 사무실은 **{value}**에 있어요."
                elif key == "phone" and lines:
                    sentence = f"문의 전화는 **{value}**입니다."
                else:
                    sentence = f"{name}의 {label}는 **{value}**입니다."
                lines.append(cite(name, fact, sentence))
        if wants_office and office.get("check_location"):
            lines.append("위치는 출처별 안내를 확인해 주세요.")
        answers.append("\n\n".join(lines))
    return OfficeAnswer("\n\n".join(answers), rows) if rows else None
