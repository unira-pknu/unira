"""Identify faculty questions and select complete entries from faculty rosters."""

from __future__ import annotations

import re
from typing import Iterable
from urllib.parse import parse_qsl, urlsplit

from .course_identity import instructor_names
from .excerpts import _score, _search_terms

ROSTER = re.compile(r"교수\s*(?:진|소개|명단|목록|님들|이름|성함)")
PERSON_REFERENCE = re.compile(r"(?<![가-힣])(?:그\s*분|(?:그|해당)\s*교수(?:님)?)(?=\s|[의은는이가을를께]|$)")
PROFILE_FIELDS = re.compile(r"프로필|학력|학위|박사|석사|경력|이력|논문|저서|특허|연구실|실험실|호실|학회|홈페이지\s*주소|출신\s*대학|(?:방문|선임)\s*연구원|(?<![가-힣])랩(?=의|이|은|을|\s|$)")
_RESEARCH_QUESTION = re.compile(r"연구\s*(?:분야|주제)|(?:어떤|무슨)\s*(?:분야|주제).{0,10}연구|주로.{0,28}연구")
PERSON_FIELDS = re.compile(r"이메일|메일\s*(?:주소|보내)|전화\s*번호|연락처|사무실|직함|보직|" + _RESEARCH_QUESTION.pattern)
FACULTY_ROLE = r"(?:(?:(?:전임|명예|퇴임|겸임|초빙|객원|석좌|부|조)\s*)?교수|학과장|전공\s*주임|강사)"
_BODY = re.compile(r"(?m)^본문:[ \t]*")
_RESEARCH_FIELD = re.compile(r"연구\s*분야\s*[:：][ \t]*([^\n]*?)(?=\s*(?:이메일|전화번호|홈페이지|상세보기)\s*[:：]?|\n|$)")
_PROFILE_SOURCE_LIMIT = 8
_PROFILE_CHUNK_LIMIT = 40
_HOMEPAGE = re.compile(r"홈페이지\s*[:：]\s*(https?://[A-Za-z0-9./_-]+)(?=\s|$|[),;])")
_INCOMPLETE_RESEARCH = "(이 발췌에서는 해당 교수의 연구분야가 포함된 완전한 항목을 확인할 수 없습니다.)"


def _official_link(url: str):
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (parsed.scheme in {"http", "https"} and re.fullmatch(r"(?:[a-z0-9-]+\.)*pknu\.ac\.kr", host)
                and not parsed.username and not parsed.password and parsed.port is None):
            return parsed
    except ValueError:
        pass
    return None


def profile_homepage(row: dict, question: str, shown_content: str) -> str | None:
    """Promote a literal, labelled university URL from one named faculty profile."""
    names = instructor_names(question)
    if len(names) != 1 or not re.search(r"홈페이지|웹\s*사이트", question):
        return None
    metadata = row.get("metadata") or {}
    title = str(metadata.get("doc_title") or row.get("title") or "")
    name = re.escape(next(iter(names)))
    if not re.match(rf"^{name}\s+{FACULTY_ROLE}(?=\s|[/（(]|$)", title):
        return None
    if metadata.get("category") != "교수진" or not _official_link(str(row.get("url") or row.get("uri") or "")):
        return None
    urls = {value.rstrip(".,") for value in _HOMEPAGE.findall(shown_content) if _official_link(value)}
    return next(iter(urls)) if len(urls) == 1 else None


def is_roster_source(metadata: dict) -> bool:
    return any(ROSTER.search(value) or value == "교수" for key in ("category", "subcategory", "doc_title", "title")
               if (value := str(metadata.get(key) or "")))


def roster_research_question(question: str) -> bool:
    return bool(_RESEARCH_QUESTION.search(question)
                and not re.search(r"상세\s*(?:프로필|페이지)|주연구\s*분야", question))


def faculty_card(question: str, metadata: dict, parts: Iterable[str], *, max_chars: int) -> str | None:
    if not is_roster_source(metadata):
        return None
    names = instructor_names(question)
    if len(names) != 1:
        return None
    name = re.escape(next(iter(names)))
    start = re.compile(rf"(?<![가-힣]){name}\s*{FACULTY_ROLE}[^:\n]{{0,40}}?(?:이메일|전화번호|연구\s*분야)\s*:")
    needs_research_field = bool(_RESEARCH_QUESTION.search(question))
    incomplete = False
    segments: list[str] = []
    for part in parts:
        marker = _BODY.search(part)
        body = (part[marker.end():] if marker else part).strip()
        if not body:
            continue
        if segments:
            previous = segments[-1]
            overlap = next((n for n in range(min(256, len(previous), len(body)), 23, -1)
                            if previous[-n:] == body[:n]), 0)
            if overlap:
                segments[-1] = previous + body[overlap:]
                continue
        segments.append(body)
    for segment in segments:
        # The final, unterminated fragment might be a cut-off address or field.
        for entry in segment.split("상세보기")[:-1]:
            match = start.search(entry)
            if not match:
                continue
            card = entry[match.start():].strip()
            # Some indexed chunks repeat their overlap. A truncated copy of
            # the card can then end at the preceding person's detail link.
            if needs_research_field:
                field = _RESEARCH_FIELD.search(card)
                value = field[1].strip(" .-–—_/") if field else ""
                if not value or re.search(r"등록된\s*(?:내용|정보)이?\s*없|기재\s*없|^없음$", value):
                    incomplete = True
                    continue
            if len(card) <= max_chars:
                return card
    if incomplete:
        return _INCOMPLETE_RESEARCH
    return None


def roster_research_chunks(client, *, department: str, question: str, top_k: int) -> list[dict]:
    """Use active faculty directories within the named academic department."""
    sources = (client.table("rag_sources")
               .select("id,source_slug,source_type,title,url,parent_url,metadata")
               .eq("status", "active")
               .eq("category", "교수진")
               .contains("metadata", {"ingestion_dataset": department})
               .or_("title.ilike.*교수진*,title.ilike.*교수소개*,title.ilike.*교수목록*,title.ilike.*전임교수*,title.eq.교수")
               .order("processed_at", desc=True)
               .order("id")
               .limit(_PROFILE_SOURCE_LIMIT)
               .execute().data or [])
    matches = {}
    for source in sources:
        url = _official_link(source.get("url") or "")
        if not url or re.match(rf"^[가-힣]{{2,4}}\s+{FACULTY_ROLE}(?=\s|[/（(]|$)", str(source.get("title") or "")):
            continue
        rows = _profile_rows(client, source, question, None)
        metadata = {**(source.get("metadata") or {}), "category": "교수진", "doc_title": source["title"],
                    "rpc_name": "match_rag_documents"}
        card = faculty_card(question, metadata, (row["content"] for row in rows), max_chars=1600)
        if card and card != _INCOMPLETE_RESEARCH:
            supporting_row = next((row for row in rows if card in row["content"]), rows[0])
            matches.setdefault(source["url"], {**supporting_row, "content": card,
                                               "metadata": {**supporting_row["metadata"], **metadata},
                                               "_faculty_card": True})
            if len(matches) >= top_k:
                break
    return list(matches.values())


def profile_chunks(client, *, department: str, name: str, question: str, top_k: int) -> list[dict]:
    """Read an active faculty source by the exact name stored in its subcategory."""
    def lookup(subcategory: str):
        return (client.table("rag_sources")
               .select("id,source_slug,source_type,title,url,parent_url,metadata")
               .eq("status", "active")
               .eq("category", "교수진")
               .eq("subcategory", subcategory)
               .contains("metadata", {"ingestion_dataset": department})
               .order("processed_at", desc=True)
               .order("id")
               .limit(_PROFILE_SOURCE_LIMIT)
               .execute().data or [])

    sources = lookup(name)
    # Several professors share one CMS path, so preserve person-specific query parameters.
    if len(sources) >= _PROFILE_SOURCE_LIMIT:
        return []
    title = re.compile(rf"^{re.escape(name)}\s+{FACULTY_ROLE}(?=\s|[/（(]|$)")
    profiles = {}
    for source in sources:
        url = _official_link(source.get("url") or "")
        if url and title.match(str(source.get("title") or "")):
            identity = (url.hostname, url.path.rstrip("/"), tuple(sorted(parse_qsl(url.query, keep_blank_values=True))))
            profiles.setdefault(identity, source)
    if len(profiles) == 1:
        return [{**row, "_faculty_profile": True}
                for row in _profile_rows(client, next(iter(profiles.values())), question, top_k)]
    if not profiles:
        # Older department sites publish individually linked lab pages under
        # the same menu title. Verify the person in the page header itself.
        pages = [source for source in lookup("교수진 및 연구실 안내")
                 if _official_link(source.get("url") or "")]
        if len(pages) < _PROFILE_SOURCE_LIMIT:
            person = re.compile(rf"(?<![가-힣]){re.escape(name)}\s+{FACULTY_ROLE}(?=\s|$)")
            for source in pages:
                rows = _profile_rows(client, source, question, top_k)
                for row in rows:
                    body = _BODY.split(row["content"], maxsplit=1)[-1].strip()
                    if person.search(body[:200]) and re.search(r"연구실|실험실", body[:200]):
                        return [{**row, "_faculty_profile": True}]
    return []


def _profile_rows(client, source: dict, question: str, top_k: int | None) -> list[dict]:
    chunks = (client.table("rag_chunks")
              .select("id,source_id,chunk_id,chunk_index,content,metadata")
              .eq("source_id", source["id"])
              .order("chunk_index")
              .limit(_PROFILE_CHUNK_LIMIT)
              .execute().data or [])
    rows = [{**source, **chunk, "metadata": {
                **(source.get("metadata") or {}), **(chunk.get("metadata") or {}),
                "rpc_name": "match_rag_documents",
            }} for chunk in chunks if str(chunk.get("content") or "").strip()]
    if top_k is None:
        return rows
    terms = _search_terms(question)
    return sorted(rows, key=lambda row: -_score(row["content"], terms))[:min(top_k, 6)]
