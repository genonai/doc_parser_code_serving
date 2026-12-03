"""heading 별 HEADER 경로를 parse 결과 문서에 싣고 청커가 읽는다(`markdown.heading_metadata`).

parse 는 원천 heading 순서대로 받은 (레벨, 제목, 경로) 를 docling heading 항목과 연결해
`{self_ref: [경로 원소...]}` 를 문서 내부 제어 값(`_section_header_paths`)으로 저장한다. 문서
KeyValueItem 에 실리므로 parse 와 chunk 가 다른 API 여도 docling JSON 을 따라 넘어간다.
`extract_metadata_from_document` 는 이 키를 기본으로 빼므로 vector 필드·metadata 로 나가지 않는다.

연결은 순번 하나로 맞추지 않는다. heading 개수·레벨·정규화 제목을 전부 대조하고 하나라도
다르면 parse 를 중단한다(Setext heading, text_fence·marker_headings 가 만든 heading 이 섞인 경우).

docling 타입은 import 하지 않는다(label·level·text·self_ref 속성만 읽는다).
"""
from __future__ import annotations

import re
from typing import Any, Callable, Iterable

from genon.preprocessor.processing.common.reason_codes import CodedValueError
from genon.preprocessor.processing.enrichment.field_transforms import (
    SECTION_HEADER_PATHS_KEY as KEY,
    extract_metadata_from_document,
    store_metadata_in_document,
)

_TITLE_NOISE_RE = re.compile(r"[\s*_`]+")

# docling html_backend `HTMLDocumentBackend._clean_unicode` 의 치환표 사본이다. 원천 md 에 HTML 블록이
# 있으면 md 백엔드가 문서 전체를 HTML 백엔드로 다시 변환하므로 docling heading 제목에만 이 치환이 적용된다.
# 공용 모듈은 docling 을 import 하지 않으므로 표를 옮겨 두었다. docling 쪽 표가 바뀌면 함께 고친다.
_DOCLING_UNICODE_TABLE = str.maketrans({
    "\u00a0": " ", "\u200b": "", "\u200c": "", "\u200d": "",
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2015": "-",
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2026": "...",
    "\u00ad": "", "\ufeff": "", "\u202f": " ", "\u2060": "",
})


def _title_key(text: Any) -> str:
    # 원천 제목과 docling 제목은 강조 표기(`**`, `_`, 백틱)를 벗기는 정도와 따옴표·대시 표기가 다를 수 있다
    return _TITLE_NOISE_RE.sub("", str(text or "").translate(_DOCLING_UNICODE_TABLE)).casefold()


def _docling_headings(document: Any) -> list[tuple[Any, int]]:
    """docling heading 항목과 원천 `#` 레벨. markdown 백엔드는 H1 을 title, Hn 을 level n-1 로 만든다."""
    out = []
    for item, _ in document.iterate_items():
        label = getattr(item, "label", None)
        label = str(getattr(label, "value", label) or "")
        if label == "title":
            out.append((item, 1))
        elif label == "section_header":
            out.append((item, int(getattr(item, "level", 1) or 1) + 1))
    return out


def link(document: Any, headings: Iterable[Any], name: str) -> dict[str, list[str]]:
    """원천 heading 기록(level·title·path)을 docling heading 과 대조해 `{self_ref: 경로}` 를 만든다."""
    records = list(headings)
    items = _docling_headings(document)
    if len(items) != len(records):
        raise CodedValueError(
            f"파싱 중단: {name} 의 heading 수가 docling 결과와 다름 (원천 {len(records)}개, docling {len(items)}개)\n"
            f"heading_metadata 는 # 표기 heading 만 지원함, 밑줄형 heading 이나 text_fence·marker_headings 로 생긴 heading 확인 필요",
            "PARSE_P006",
        )
    mapping: dict[str, list[str]] = {}
    for pos, ((item, level), record) in enumerate(zip(items, records), start=1):
        if level != record.level or _title_key(getattr(item, "text", "")) != _title_key(record.title):
            raise CodedValueError(
                f"파싱 중단: {name} 의 {pos}번째 heading 이 docling 결과와 다름 "
                f"(원천 {'#' * record.level} {record.title}, docling {'#' * level} {getattr(item, 'text', '')})\n"
                f"heading_metadata 는 # 표기 heading 만 지원함, 원천 heading 표기 확인 필요",
                "PARSE_P006",
            )
        if record.path is not None:
            mapping[item.self_ref] = list(record.path)
    return mapping


def store(document: Any, mapping: dict[str, list[str]]) -> None:
    if mapping:
        store_metadata_in_document(document, {KEY: mapping}, typed_keys={KEY})


def read(document: Any) -> dict[str, list[str]]:
    value = extract_metadata_from_document(document, include_internal=True).get(KEY)
    return value if isinstance(value, dict) else {}


def apply(items: list, short_infos: list[dict], mapping: dict[str, list[str]],
          is_header: Callable[[Any], bool]) -> list[dict]:
    """아이템별 HEADER 경로 정보를 경로 값으로 바꾼다.

    heading 을 만나면 그 heading 의 경로(없으면 None)로 바꾸고, 뒤따르는 내용 아이템에 싣는다.
    경로가 없는 heading 뒤의 아이템은 원문 heading 경로를 그대로 쓴다(부모 경로를 물려받지 않는다).
    heading 아이템 자신은 경로를 싣지 않는다 — 제목만 있는 원문 조상이 내용 아이템의 경로 옆에
    원문 경로를 따로 덧붙이지 않게 한다.
    """
    current = None
    out = []
    for item, info in zip(items, short_infos):
        if is_header(item):
            current = mapping.get(getattr(item, "self_ref", None))
            out.append({})
            continue
        out.append(dict(enumerate(current)) if current is not None else info)
    return out
