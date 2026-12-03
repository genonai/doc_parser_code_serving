"""markdown.sections — 헤딩 기준 청크 본문 섹션 선택 단위 테스트(#526)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from genon.preprocessor.processing.common.reason_codes import CodedValueError
from genon.preprocessor.processing.converters.md_heading_metadata import HeadingMetadataSpec
from genon.preprocessor.processing.converters.md_sections import MarkdownSectionsSpec

PRODUCT_CFG = {
    "after_heading": "## 원문 전사",
    "exclude": ["## 문서 개요", "## 핵심 키워드", "## 내용 색인", "## 원문*쪽-목차"],
}

# 캡처한 실물 구조 — 안내 섹션 → 빈 `## 원문 전사` → 목차 페이지 → 원문 페이지.
CAPTURE = """# 無비추미암보험

## 문서 개요
- 생성 개요

## 핵심 키워드
- 생성 키워드

## 내용 색인
- 1쪽: 목 차

## 원문 전사

<!-- source_page: 1 -->
## 원문 1쪽 - 목 차

```text
목차 본문
```

<!-- source_page: 2 -->
## 원문 2쪽 - 상품요약서

```text
## 펜스 안 줄
원문 본문
```
"""


# 상품생명 캡쳐 복원본(LP0609005 상품요약서 186~240행)에서 발췌한 원천(#830). heading 마다 context_path
# 블록이 붙고, `#### 주계약` 처럼 블록만 있고 내용이 빈 섹션이 남는다. 표는 첫 행만 남겼다.
_ROOT = "삼성S간편종합보장보험(2403)(갱신형,무배당)"
LP_EXCERPT = f"""# {_ROOT}
삼성 S간편 종합보장 보험 2403 갱신형 무배당

<!-- source_page: 4 -->

## 보험금 지급사유 및 지급제한사항

~~~yaml
context_path: ["{_ROOT}", "보험금 지급사유 및 지급제한사항"]
~~~

### 상품의 구성

~~~yaml
context_path: ["{_ROOT}", "보험금 지급사유 및 지급제한사항", "상품의 구성"]
~~~

<table>
<tbody>
<tr>
<td>주계약</td>
<td>삼성 S간편종합보장보험(2403)(갱신형,무배당)</td>
</tr>
</tbody>
</table>

<!-- source_page: 5 -->

### 보험금 지급사유

~~~yaml
context_path: ["{_ROOT}", "보험금 지급사유 및 지급제한사항", "보험금 지급사유"]
~~~

※ 각 특약에서 보장하는 "암"의 정의가 다르므로 "암"보장에 관한 세부내용은 해당 약관을 반드시 확인하시기 바랍니다.

#### 주계약

~~~yaml
context_path: ["{_ROOT}", "보험금 지급사유 및 지급제한사항", "보험금 지급사유", "주계약"]
~~~

#### [1종,2종]

~~~yaml
context_path: ["{_ROOT}", "보험금 지급사유 및 지급제한사항", "보험금 지급사유", "[1종,2종]"]
~~~

(기준 : 가입금액 1,000만원)
"""
_PAY = f'["{_ROOT}", "보험금 지급사유 및 지급제한사항", "보험금 지급사유"]'


def _without_blocks(text: str) -> str:
    """context_path 블록을 모두 지운 변형(블록 없는 원천)."""
    return re.sub(r"\n~~~yaml\ncontext_path: .*\n~~~\n", "", text)


@pytest.mark.unit
@pytest.mark.parametrize("cfg, text, kept, dropped", [
    # 표식이 있으면 앞을 지우고 상품명 H1 만 남긴다. 표식 줄과 목차 페이지도 빠지고,
    # 펜스 안의 '#' 줄은 헤딩이 아니므로 남는다.
    (PRODUCT_CFG, CAPTURE,
     ["# 無비추미암보험", "## 원문 2쪽 - 상품요약서", "## 펜스 안 줄", "원문 본문", "source_page: 2"],
     ["생성 개요", "생성 키워드", "1쪽: 목 차", "원문 전사", "목차 본문"]),
    # 표식이 없어도 exclude 는 적용된다(정책 A).
    (PRODUCT_CFG, "# 상품\n\n## 핵심 키워드\n키\n\n## 문서 개요\n개요\n\n## 원문 1쪽 - 상품요약서\n본문\n",
     ["# 상품", "## 원문 1쪽 - 상품요약서", "본문"], ["키", "개요"]),
    # exclude 는 다음 헤딩 직전까지만 지운다 — 안내 아래 하위 레벨로 붙은 원문은 남는다.
    (PRODUCT_CFG, "# 상품\n\n## 내용 색인\n- 1쪽\n\n### 원문 1쪽\n원문 본문\n",
     ["### 원문 1쪽", "원문 본문"], ["- 1쪽"]),
    # 레벨을 지정한 패턴은 다른 레벨의 같은 이름을 건드리지 않는다.
    (PRODUCT_CFG, "# 상품\n\n## 원문 1쪽\n\n### 핵심 키워드\n원문 속 같은 이름\n",
     ["### 핵심 키워드", "원문 속 같은 이름"], []),
    # 공백·대소문자·제목 전체 강조를 무시하고, 레벨 없는 패턴은 모든 레벨에 일치한다.
    ({"exclude": ["목차"]}, "# 상품\n\n### **목 차**\n목차 본문\n\n## 원문\n본문\n",
     ["## 원문", "본문"], ["목차 본문"]),
    # 여러 줄 HTML 주석 안의 '#' 줄은 시작점이 되지 않는다.
    ({"after_heading": "## 원문 전사"}, "# 상품\n\n<!--\n## 원문 전사\n-->\n\n## 원문 1쪽\n본문\n",
     ["<!--", "-->", "## 원문 1쪽"], []),
    # 일부 키만 본문에서 뺀 front matter 는 시작점 앞에 있어도 보존한다.
    ({"after_heading": "## 원문 전사"}, "---\nimportant: 남길 값\n---\n# 상품\n\n## 개요\n안내\n\n## 원문 전사\n본문\n",
     ["important: 남길 값", "# 상품", "본문"], ["안내", "원문 전사"]),
    # 블록이 없으면 본문 없는 heading 을 아래에서 위로 지운다. 하위가 남은 부모·H1·주석 줄은 남는다.
    ({}, _without_blocks(LP_EXCERPT),
     [f"# {_ROOT}", "## 보험금 지급사유 및 지급제한사항", "#### [1종,2종]", "source_page: 4", "source_page: 5"],
     ["#### 주계약"]),
    # 여러 줄 HTML 주석의 여는·닫는 줄에 주석 밖 글자가 있으면 본문이라 heading 을 남긴다.
    ({}, "# 제목\n## 보존 A\n진짜 본문 <!--\n주석\n-->\n## 보존 B\n<!-- 주석\n--> 진짜 본문\n",
     ["## 보존 A", "## 보존 B"], []),
])
def test_section_selection(cfg, text, kept, dropped):
    out, _ = MarkdownSectionsSpec.from_config(cfg).apply(text)

    assert all(k in out for k in kept), out
    assert not any(d in out for d in dropped), out


@pytest.mark.unit
def test_unmatched_document_is_returned_as_is():
    text = "# 곰두리보장보험\n\n<!-- source_page: 1 -->\n## 원문 1쪽\n\n본문"

    assert MarkdownSectionsSpec.from_config(PRODUCT_CFG).apply(text) == (text, 0)


@pytest.mark.unit
@pytest.mark.parametrize("spec, cfg", [
    (MarkdownSectionsSpec, "## 원문 전사"),
    (MarkdownSectionsSpec, {"after_headng": "## 원문 전사"}),
    (MarkdownSectionsSpec, {"after_heading": ""}),
    (MarkdownSectionsSpec, {"after_heading": "##원문 전사"}),
    (MarkdownSectionsSpec, {"exclude": "## 문서 개요"}),
    (MarkdownSectionsSpec, {"exclude": ["*"]}),
    (MarkdownSectionsSpec, {"exclude": [42]}),
    (HeadingMetadataSpec, "context_path"),
    (HeadingMetadataSpec, {"header_form": "context_path"}),
    (HeadingMetadataSpec, {"header_from": ["context_path"]}),
    (HeadingMetadataSpec, {"exclude_text_fields": "*"}),
    (HeadingMetadataSpec, {}),
])
def test_invalid_config_fails_at_startup(spec, cfg):
    with pytest.raises(ValueError):
        spec.from_config(cfg)


@pytest.mark.unit
@pytest.mark.parametrize("rest", ["<!--\n주석\n-->\n", "```text\n```\n"])
def test_only_markup_left_counts_as_no_body(rest):
    """여러 줄 주석이나 빈 펜스만 남아도 본문이 없는 것으로 본다."""
    with pytest.raises(ValueError, match="남은 본문 없음"):
        MarkdownSectionsSpec.from_config(PRODUCT_CFG).apply(f"# 상품\n\n## 원문 전사\n\n{rest}")


@pytest.mark.unit
def test_nothing_left_stops_parsing_with_service_error(tmp_path: Path):
    """지운 뒤 본문이 비면 원문으로 되돌리지 않고 파싱 오류로 멈춘다."""
    from genon.preprocessor.processing.core.errors import GenosServiceException
    from genon.preprocessor.processing.core.parser import ParserCore

    src = tmp_path / "doc.md"
    src.write_text("# 상품\n\n## 문서 개요\n개요\n", encoding="utf-8")
    sections = MarkdownSectionsSpec.from_config(PRODUCT_CFG)

    # ParserCore._prepare_markdown 은 사설 정적 메소드지만, 공개 경로는 facade 기동뿐이다.
    with pytest.raises(GenosServiceException, match="남은 본문 없음"):
        ParserCore._prepare_markdown(str(src), str(tmp_path), None, None, sections_spec=sections)


_PATHS = {   # 원천 블록의 경로(heading 제목 → 경로)
    "보험금 지급사유 및 지급제한사항": (_ROOT, "보험금 지급사유 및 지급제한사항"),
    "상품의 구성": (_ROOT, "보험금 지급사유 및 지급제한사항", "상품의 구성"),
    "보험금 지급사유": (_ROOT, "보험금 지급사유 및 지급제한사항", "보험금 지급사유"),
    "주계약": (_ROOT, "보험금 지급사유 및 지급제한사항", "보험금 지급사유", "주계약"),
    "[1종,2종]": (_ROOT, "보험금 지급사유 및 지급제한사항", "보험금 지급사유", "[1종,2종]"),
}
_ALL = [_ROOT, *_PATHS]
_NO_EMPTY = [t for t in _ALL if t != "주계약"]


@pytest.mark.unit
@pytest.mark.parametrize("cfg, sections, text, in_text, paths", [
    # 경로로 쓰고 블록 전체를 뺀다. 블록만 있던 `#### 주계약` 은 빈 섹션으로 지워지고 경로도 버린다.
    # 블록 없는 H1 은 경로가 없다(원문 경로 fallback).
    ({"header_from": "context_path", "exclude_text_fields": ["*"]}, {}, LP_EXCERPT,
     {"context_path": False, "#### 주계약": False}, {t: _PATHS.get(t) for t in _NO_EMPTY}),
    # sections 가 없으면 빈 섹션을 지우지 않는다(heading_metadata 는 sections 와 독립)
    ({"header_from": "context_path", "exclude_text_fields": ["*"]}, None, LP_EXCERPT,
     {"context_path": False, "#### 주계약": True}, {t: _PATHS.get(t) for t in _ALL}),
    # 경로만 쓰고 블록은 본문에 남긴다 — 남긴 블록은 본문이라 주계약도 남는다
    ({"header_from": "context_path"}, {}, LP_EXCERPT,
     {"context_path": True, "#### 주계약": True}, {t: _PATHS.get(t) for t in _ALL}),
    # 빼기만 하면 경로가 없다
    ({"exclude_text_fields": ["context_path"]}, {}, LP_EXCERPT,
     {"context_path": False, "#### 주계약": False}, {}),
    # 값 정규화(감싼 강조·앞뒤·연속 공백)
    ({"header_from": "context_path", "exclude_text_fields": ["*"]}, {},
     LP_EXCERPT.replace(f'["{_ROOT}", "보험금 지급사유 및 지급제한사항"]', '[" **상품  분류** ", "지급  사유"]'),
     {}, {**{t: _PATHS.get(t) for t in _NO_EMPTY}, "보험금 지급사유 및 지급제한사항": ("상품 분류", "지급 사유")}),
])
def test_heading_metadata(cfg, sections, text, in_text, paths):
    spec = HeadingMetadataSpec.from_config(cfg)
    result = spec.apply(text, "LP0609005.md",
                        None if sections is None else MarkdownSectionsSpec.from_config(sections))

    assert {k: k in result.text for k in in_text} == in_text
    assert {h.title: h.path for h in result.headings} == paths
    # 원문 heading 은 제목·레벨 그대로 남는다
    assert "### 상품의 구성" in result.text


@pytest.mark.unit
@pytest.mark.parametrize("value", [
    "[]", '[["보험금 지급사유"]]', '["보험금 > 지급사유"]', '["  "]',
    '["보험금 지급사유"',                                   # 닫는 괄호 누락(YAML 문법 오류)
    '["보험금 지급사유"]\ncontext_path: ["보험금"]',        # 같은 키 두 번
])
def test_heading_metadata_rejects_broken_block(value):
    """대상 블록이 깨졌거나 경로 값이 틀리면 지우거나 fallback 하지 않고 문서 오류로 멈춘다."""
    spec = HeadingMetadataSpec.from_config({"header_from": "context_path", "exclude_text_fields": ["*"]})

    with pytest.raises(CodedValueError, match="LP0609005.md 의 heading \'보험금 지급사유\'") as exc:
        spec.apply(LP_EXCERPT.replace(f"context_path: {_PAY}", f"context_path: {value}"), "LP0609005.md")
    assert exc.value.reason_code == "PARSE_D016"


@pytest.mark.unit
@pytest.mark.parametrize("text, warned", [
    (LP_EXCERPT.replace("context_path:", "breadcrumb:"), True),        # 키 이름이 바뀐 원천
    (re.sub(r"\n~~~yaml\n.*?\n~~~\n", "\n", LP_EXCERPT, flags=re.S), False),  # 블록이 없는 옛 형식
])
def test_heading_metadata_warns_only_when_blocks_lack_key(caplog, text, warned):
    """heading 뒤 yaml 블록이 있는데 header_from 키가 없을 때만 경고한다(블록 없는 옛 형식 원천은 경고 없음)."""
    spec = HeadingMetadataSpec.from_config({"header_from": "context_path"})
    with caplog.at_level("WARNING"):
        spec.apply(text, "LP0609005.md")
    assert any("context_path 키 없음" in r.getMessage() for r in caplog.records) is warned


@pytest.mark.unit
def test_heading_paths_become_chunk_header(tmp_path: Path):
    """parse 가 연결·저장한 경로가 docling JSON 을 거쳐 청커의 HEADER 가 되고 metadata 로는 나가지 않는다.

    원문과 다른 경로(부모·형제), 블록 없는 자식(원문 경로 fallback), 제목만 있는 부모가 함께 있는
    변형이다. 연결은 순번·레벨·제목을 모두 대조하므로 제목 하나가 달라도 멈춘다.
    """
    pytest.importorskip("docling.document_converter", exc_type=ImportError)
    from docling.document_converter import DocumentConverter
    from docling_core.types import DoclingDocument

    from genon.preprocessor.processing.chunking.header_path import build_header_line
    from genon.preprocessor.processing.chunking.smart_chunker import SmartChunkerBase
    from genon.preprocessor.processing.common import section_header_paths as shp
    from genon.preprocessor.processing.enrichment.field_transforms import extract_metadata_from_document

    variant = (LP_EXCERPT
               .replace(f'["{_ROOT}", "보험금 지급사유 및 지급제한사항"]', '["상품 분류", "지급"]')
               .replace(f'["{_ROOT}", "보험금 지급사유 및 지급제한사항", "상품의 구성"]', '["상품 분류", "구성"]')
               .replace(f"\n~~~yaml\ncontext_path: {_PAY}\n~~~\n", "")
               .replace(f'["{_ROOT}", "보험금 지급사유 및 지급제한사항", "보험금 지급사유", "[1종,2종]"]',
                        '["보장 표", "1종·2종"]'))
    spec = HeadingMetadataSpec.from_config({"header_from": "context_path", "exclude_text_fields": ["*"]})
    result = spec.apply(variant, "LP0609005.md", MarkdownSectionsSpec.from_config({}))
    src = tmp_path / "LP0609005.md"
    src.write_text(result.text, encoding="utf-8")
    doc = DocumentConverter().convert(src).document

    renamed = [h if h.title != "상품의 구성" else type(h)(h.level, "상품 구성", h.path) for h in result.headings]
    with pytest.raises(CodedValueError, match="3번째 heading") as exc:
        shp.link(doc, renamed, "LP0609005.md")
    assert exc.value.reason_code == "PARSE_P006"

    shp.store(doc, shp.link(doc, result.headings, "LP0609005.md"))
    doc = DoclingDocument.model_validate(doc.model_dump(mode="json"))
    chunker = SmartChunkerBase(max_tokens=1500, tokenizer_type="char", chunk_mode="section", short_chunk_size=200)
    headers = [build_header_line(c.meta.headings, True, " > ", " | ", 5).strip()
               for c in chunker.chunk(doc, table_format="markdown")]

    # 제목만 있는 부모(경로 `상품 분류 > 지급`)는 HEADER 에 따로 붙지 않는다. 블록 없는 `보험금 지급사유`
    # 는 부모 경로가 아니라 원문 경로를 쓰고, 그 접두인 H1 본문 경로는 접혀 사라진다.
    assert headers == [
        f"HEADER: 상품 분류 > 구성 | {_ROOT} > 보험금 지급사유 및 지급제한사항 > 보험금 지급사유 | 보장 표 > 1종·2종",
    ]
    assert "_section_header_paths" not in extract_metadata_from_document(doc)


# 상품화재 ZPB257140 현장 원천 2346~2363줄 발췌(오류 캡쳐 02_상품화재_오류_원천). 표는 캡쳐 2363줄 뒤를 닫아 보충했다.
_SSF_ROOT = "무배당 삼성화재 상해보험 행복한 안심파트너(2601.13)"
_SSF_FORMULA = "산출식 : “영업보험료 ÷ (참조순보험료 + 상품군별 평균사업비) × 100”"
SSF_FORMULA_EXCERPT = f"""## 보험가격지수

~~~yaml
context_path: ["{_SSF_ROOT}", "보험가격지수"]
~~~

### {_SSF_FORMULA}

~~~yaml
context_path: ["{_SSF_ROOT}", "보험가격지수", "{_SSF_FORMULA}"]
~~~

<table>
<tbody>
<tr>
<td>보험가격지수란?</td>
<td></td>
</tr>
</tbody>
</table>
"""


@pytest.mark.unit
def test_heading_link_matches_docling_unicode_cleanup(tmp_path: Path):
    """원천에 HTML 표가 있으면 docling 이 heading 의 곡선 따옴표를 `"` 로 바꿔도 연결이 멈추지 않는다."""
    pytest.importorskip("docling.document_converter", exc_type=ImportError)
    from docling.document_converter import DocumentConverter

    from genon.preprocessor.processing.common import section_header_paths as shp

    spec = HeadingMetadataSpec.from_config({"header_from": "context_path", "exclude_text_fields": ["*"]})
    result = spec.apply(SSF_FORMULA_EXCERPT, "ZPB257140.md", MarkdownSectionsSpec.from_config({}))
    src = tmp_path / "ZPB257140.md"
    src.write_text(result.text, encoding="utf-8")
    doc = DocumentConverter().convert(src).document

    assert sorted(shp.link(doc, result.headings, "ZPB257140.md").values()) == [
        [_SSF_ROOT, "보험가격지수"], [_SSF_ROOT, "보험가격지수", _SSF_FORMULA],
    ]
