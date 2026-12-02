"""heading 바로 뒤 yaml 블록을 heading 단위 메타로 읽는다(`source.pre.markdown.heading_metadata`).

## 왜 필요한가

상품생명·상품화재 원천은 heading 마다 그 섹션의 검색용 경로를 yaml 블록으로 붙인다.

    ### 상품의 갱신

    ~~~yaml
    context_path: ["삼성S간편종합보장보험(2403)", "상품의 특이사항", "상품의 갱신"]
    ~~~

경로는 원문 `#` 계층과 문구·깊이·부모가 다를 수 있다. 원문 heading 을 고쳐 쓰면 chunk 구조
경계까지 바뀌므로, 원문은 그대로 두고 heading 별 경로만 따로 넘겨 청커가 chunk `HEADER:` 에 쓴다.

```yaml
markdown:
  heading_metadata:
    header_from: context_path      # 이 키의 값(문자열 목록)을 그 heading 섹션의 HEADER 경로로 쓴다
    exclude_text_fields: ['*']     # 본문에서 뺄 키. '*' = 블록 전체
```

두 속성은 서로 독립이다. `header_from` 만 쓰면 블록은 본문에 남고, `exclude_text_fields` 만 쓰면
경로 없이 본문에서 빼기만 한다.

## 규칙

  - 대상은 ATX heading 바로 뒤(빈 줄 허용)의 닫힌 ```` ```yaml ```` / `~~~yaml` 블록이다. 그 사이에
    본문·주석이 있으면 대상이 아니다. 닫히지 않은 블록과 mapping 이 아닌 블록은 손대지 않는다.
  - 대상 블록의 YAML 이 깨졌거나 같은 키가 두 번 있으면 문서 오류다(지우지 않고 중단한다).
  - 경로는 완전한 절대 경로다. 원문 조상을 붙이거나 재배열하지 않는다. 원소마다 NFC, 연속 공백
    한 칸, 앞뒤 공백 제거, 전체를 감싼 `**`·`__`·백틱 제거만 한다. 빈 목록, 문자열이 아닌 원소,
    정리 후 빈 원소, ` > `(HEADER 구분자)를 담은 원소는 문서 오류다.
  - 블록이 없거나 `header_from` 키가 없는 heading 은 원문 `#` 경로를 그대로 쓴다(부모 경로를
    물려받지 않는다). 문서 전체에서 `header_from` 키가 한 번도 없으면 경고를 한 번 남긴다.
  - `sections` 가 함께 있으면 메타를 정리한 뒤 섹션을 고른다. 그래서 본문에서 뺀 메타는 빈 섹션
    판정에서 본문으로 세지 않고, 남긴 메타는 본문으로 센다. 지워진 heading 의 경로도 함께 버린다.

남은 heading 마다 (레벨, 제목, 경로) 를 순서대로 돌려준다. docling heading 항목과의 연결은
`processing/common/section_header_paths.py` 가 순번·레벨·제목을 모두 대조해 한다.
"""
from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass
from typing import Any

import yaml

from genon.preprocessor.processing.common.reason_codes import CodedValueError
from genon.preprocessor.processing.converters import md_sections as ms

_log = logging.getLogger(__name__)

_ALLOWED_KEYS = frozenset({"header_from", "exclude_text_fields"})
_BLOCK = "source.pre.markdown.heading_metadata"
# chunk HEADER 의 경로 구분자(header_path.render_header_paths 가 이 문자열로 경로를 다시 나눈다).
PATH_SEPARATOR = " > "


class _UniqueKeyLoader(yaml.SafeLoader):
    """중복 키를 거부하는 SafeLoader. 기본 동작은 뒤 값으로 덮어써 어느 경로가 쓰일지 알 수 없다."""

    def construct_mapping(self, node, deep=False):
        mapping = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in mapping:
                raise yaml.YAMLError(f"중복 키 {key}")
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


class _HeadingLine(str):
    """경로를 붙인 heading 줄. 섹션 선택이 줄 목록을 걸러도 같은 객체가 남아 경로가 따라간다."""

    path: tuple[str, ...]


@dataclass(frozen=True)
class HeadingRecord:
    level: int
    title: str
    path: tuple[str, ...] | None


@dataclass(frozen=True)
class HeadingMetadataResult:
    text: str
    changed: bool
    headings: tuple[HeadingRecord, ...]   # 남은 경로가 하나도 없으면 비어 있다


def _str_list(value: Any, name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ValueError(f"{_BLOCK}.{name} 는 문자열 목록 필요(예: ['*'] 또는 [context_path])")
    return tuple(v.strip() for v in value)


@dataclass(frozen=True)
class HeadingMetadataSpec:
    doc_types: tuple[str, ...] = ()
    header_from: str | None = None
    exclude_text_fields: tuple[str, ...] = ()

    @classmethod
    def from_config(cls, cfg: Any, doc_types: tuple[str, ...] = ()) -> HeadingMetadataSpec:
        if not isinstance(cfg, dict):
            raise ValueError(f"{_BLOCK} 는 object 또는 false 필요")
        unknown = sorted(str(k) for k in cfg if k not in _ALLOWED_KEYS)
        if unknown:
            raise ValueError(f"{_BLOCK} 미지원 키: {unknown} (쓸 수 있는 키: {sorted(_ALLOWED_KEYS)})")
        header_from = cfg.get("header_from")
        if header_from is not None and (not isinstance(header_from, str) or not header_from.strip()):
            raise ValueError(f"{_BLOCK}.header_from 는 yaml 키 이름 문자열 필요(예: context_path)")
        exclude = _str_list(cfg.get("exclude_text_fields"), "exclude_text_fields")
        if header_from is None and not exclude:
            raise ValueError(
                f"{_BLOCK} 에 header_from·exclude_text_fields 둘 다 없음: 하나 이상 지정 필요"
                f"(끄려면 heading_metadata: false)"
            )
        return cls(doc_types=doc_types,
                   header_from=header_from.strip() if header_from else None,
                   exclude_text_fields=exclude)

    def apply(self, text: str, name: str, sections: ms.MarkdownSectionsSpec | None = None
              ) -> HeadingMetadataResult:
        """메타 블록을 정리하고(``sections`` 가 있으면 섹션도 고르고) 남은 heading 의 경로를 돌려준다."""
        lines = text.splitlines(keepends=True)
        trailing_added = bool(lines) and not lines[-1].endswith(("\n", "\r"))
        if trailing_added:
            lines[-1] += "\n"
        lines, edited, found, seen = self._extract(lines, name)
        removed = 0
        if sections is not None:
            lines, removed = sections.select_lines(lines)
        # heading 뒤 yaml 블록이 있는데 키가 하나도 없으면 키 이름이 바뀐 것으로 본다.
        # 블록 자체가 없는 문서(옛 형식 원천)는 경고하지 않는다.
        if self.header_from and seen and not found:
            _log.warning(
                f"{name} heading 뒤 yaml 블록에 {self.header_from} 키 없음: chunk HEADER 는 원문 heading 경로 사용, "
                f"{_BLOCK}.header_from 의 키 이름 확인 필요"
            )
        headings = tuple(
            HeadingRecord(h.level, _raw_title(lines[h.index]), getattr(lines[h.index], "path", None))
            for h in ms._scan(lines)
        )
        if not any(r.path for r in headings):
            # 남은 경로가 없으면 docling heading 과 연결할 것도 없다(경로 블록 없는 옛 형식 원천)
            headings = ()
        if not (edited or removed):
            return HeadingMetadataResult(text, False, headings)
        out = "".join(lines)
        if trailing_added and out.endswith("\n"):
            out = out[:-1]
        return HeadingMetadataResult(out, True, headings)

    def _extract(self, lines: list[str], name: str) -> tuple[list[str], bool, int, int]:
        """(heading 줄에 경로를 붙이고 제외 키를 뺀 줄 목록, 본문 변경 여부, header_from 키를 찾은 블록 수,
        heading 뒤 yaml mapping 블록 수)."""
        replace: dict[int, tuple[int, list[str]]] = {}   # 지울 범위 시작 → (끝, 대신 넣을 줄)
        paths: dict[int, tuple[str, ...]] = {}
        found = 0
        seen = 0
        for h in ms._scan(lines):
            block = _block_after(lines, h.index)
            if block is None:
                continue
            start, end = block
            title = _raw_title(lines[h.index])
            data = _load(lines[start + 1:end], name, title)
            if not isinstance(data, dict):
                continue
            seen += 1
            if self.header_from and self.header_from in data:
                paths[h.index] = _normalize_path(data[self.header_from], name, title, self.header_from)
                found += 1
            excluded = set(data) if "*" in self.exclude_text_fields else set(data) & set(self.exclude_text_fields)
            if not excluded:
                continue
            remaining = {k: v for k, v in data.items() if k not in excluded}
            if remaining:
                kept = yaml.safe_dump(remaining, allow_unicode=True, sort_keys=False, default_flow_style=False)
                replace[start] = (end, [lines[start], kept, lines[end]])
            else:
                # heading 과 블록 사이 빈 줄까지 지운다
                replace[h.index + 1] = (end, [])
        out: list[str] = []
        i = 0
        while i < len(lines):
            if i in replace:
                end, new = replace[i]
                out.extend(new)
                i = end + 1
                continue
            line = lines[i]
            if i in paths:
                line = _HeadingLine(line)
                line.path = paths[i]
            out.append(line)
            i += 1
        return out, bool(replace), found, seen


def _raw_title(line: str) -> str:
    m = ms._ATX_RE.match(line.rstrip("\r\n"))
    return (m.group("title") or "").strip() if m else line.strip()


def _block_after(lines: list[str], index: int) -> tuple[int, int] | None:
    """heading 바로 뒤(빈 줄 허용) 닫힌 yaml 펜스의 (여는 줄, 닫는 줄). 없으면 None."""
    k = index + 1
    while k < len(lines) and not lines[k].strip():
        k += 1
    fence = ms._FENCE_RE.match(lines[k].rstrip("\r\n")) if k < len(lines) else None
    if not fence or fence.group("info").strip().casefold() != "yaml":
        return None
    ticks = fence.group("ticks")
    for j in range(k + 1, len(lines)):
        close = ms._FENCE_RE.match(lines[j].rstrip("\r\n"))
        if (close and close.group("ticks")[0] == ticks[0]
                and len(close.group("ticks")) >= len(ticks) and not close.group("info").strip()):
            return k, j
    return None


def _load(body: list[str], name: str, title: str) -> Any:
    try:
        return yaml.load("".join(body), Loader=_UniqueKeyLoader)
    except Exception as exc:
        # 날짜 생성 오류(`2026-99-99`)처럼 YAMLError 가 아닌 ValueError 도 깨진 블록이다
        reason = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
        raise CodedValueError(
            f"파싱 중단: {name} 의 heading '{title}' 뒤 yaml 블록 읽기 실패 ({reason})\n"
            f"원천 파일의 yaml 블록 수정 필요",
            "PARSE_D016",
        ) from exc


def _normalize_element(value: str) -> str:
    text = ms._WS_RE.sub(" ", unicodedata.normalize("NFC", value)).strip()
    return ms._strip_wrappers(text)


def _normalize_path(value: Any, name: str, title: str, key: str) -> tuple[str, ...]:
    def fail(reason: str) -> CodedValueError:
        return CodedValueError(
            f"파싱 중단: {name} 의 heading '{title}' 뒤 {key} 값 오류: {reason}\n"
            f"원천 파일의 {key} 를 비어 있지 않은 문자열 목록으로 수정 필요",
            "PARSE_D016",
        )

    if not isinstance(value, list) or not value:
        raise fail(f"비어 있지 않은 목록이 아님 (받은 값: {value!r})")
    path = []
    for element in value:
        if not isinstance(element, str):
            raise fail(f"문자열이 아닌 원소 {element!r}")
        text = _normalize_element(element)
        if not text:
            raise fail(f"빈 원소 (받은 값: {value!r})")
        if PATH_SEPARATOR in text:
            raise fail(f"원소에 HEADER 구분자 '{PATH_SEPARATOR.strip()}' 포함: {text!r}")
        path.append(text)
    return tuple(path)


def compile_heading_metadata(cfg: dict, *, label: str) -> HeadingMetadataSpec | None:
    """규칙 파일 하나(내부 형태)의 heading_metadata 블록을 기동과 같은 함수로 컴파일한다(설정 점검용)."""
    markdown = cfg.get("markdown") if isinstance(cfg, dict) else None
    if not isinstance(markdown, dict):
        return None
    block = markdown.get("heading_metadata")
    if block is None or block is False:
        return None
    try:
        return HeadingMetadataSpec.from_config(block)
    except ValueError as exc:
        raise ValueError(f"{label}: {exc}") from exc
