"""Markdown front matter 선택/제외 규칙 단위 테스트."""
from __future__ import annotations

import asyncio
import textwrap
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from shipped_config import PREPROCESSOR_DIR, SITE_MONIMO, sibling_presets

from genon.preprocessor.processing.enrichment import custom_fields_enricher as cfe
from genon.preprocessor.processing.enrichment.custom_fields_enricher import (
    CustomFieldsEnricher,
)
from genon.preprocessor.processing.enrichment.markdown_front_matter import (
    MarkdownFrontMatterSpec,
    build_markdown_front_matter_specs,
)


def _spec(**front_matter) -> MarkdownFrontMatterSpec:
    return MarkdownFrontMatterSpec.from_config({
        "doc_type": "product_slf",
        "extractor": "llm",
        "markdown": {"front_matter": front_matter},
    })


@pytest.mark.unit
def test_extract_selected_metadata_and_exclude_all_text(tmp_path: Path):
    source = tmp_path / "sample.md"
    source.write_text(
        "\ufeff---\r\n"
        "title: 상품 설명서\r\n"
        "source_pages: 9\r\n"
        "created_at: 2026-01-12\r\n"
        "tags: [보험, 교통]\r\n"
        "---\r\n\r\n# 실제 제목\r\n\r\n본문입니다.\r\n",
        encoding="utf-8",
    )
    spec = _spec(
        metadata_fields={
            "source_pages": "source_pages",
            "created_at": "created_date",
            "tags": "tags",
        },
        exclude_text_fields=["*"],
    )

    result = spec.parse(source)

    assert result.found is True
    assert result.metadata == {
        "source_pages": 9,
        "created_date": "2026-01-12",
        "tags": "보험, 교통",
    }
    assert result.filtered_text.startswith("# 실제 제목")
    assert "source_pages" not in result.filtered_text
    assert "title:" not in result.filtered_text
    assert "source_pages: 9" in result.prompt_prefix


@pytest.mark.unit
def test_metadata_and_text_selection_are_independent(tmp_path: Path):
    source = tmp_path / "sample.md"
    source.write_text(
        "---\nkeep: 검색어\nsecret: 숨김\nmetadata_only: 값\n---\n# 제목\n본문\n",
        encoding="utf-8",
    )
    spec = _spec(
        metadata_fields=["metadata_only"],
        exclude_text_fields=["secret", "metadata_only"],
    )

    result = spec.parse(source)

    assert result.metadata == {"metadata_only": "값"}
    assert "keep: 검색어" in result.filtered_text
    assert "secret:" not in result.filtered_text
    assert "metadata_only:" not in result.filtered_text
    assert "secret: 숨김" in result.prompt_prefix
    assert "keep:" not in result.prompt_prefix


@pytest.mark.unit
def test_missing_front_matter_is_noop(tmp_path: Path):
    source = tmp_path / "plain.md"
    source.write_text("# 제목\n본문\n", encoding="utf-8")
    result = _spec(metadata_fields=["source_file"], exclude_text_fields=["*"]).parse(source)
    assert result.found is False
    assert result.metadata == {}
    assert result.filtered_text is None


@pytest.mark.unit
def test_missing_and_invalid_policies_default_to_ignore(tmp_path: Path):
    spec = _spec(metadata_fields=["source_file"], exclude_text_fields=["*"])
    assert spec.on_missing == "ignore"
    assert spec.on_invalid == "ignore"

    malformed = tmp_path / "malformed.md"
    malformed.write_text("---\nsource_file: [broken\n---\n# 제목\n", encoding="utf-8")
    result = spec.parse(malformed)
    assert result.found is False
    assert result.metadata == {}
    assert result.filtered_text is None


@pytest.mark.unit
def test_invalid_duplicate_key_and_reserved_target_fail(tmp_path: Path):
    source = tmp_path / "duplicate.md"
    source.write_text("---\na: 1\na: 2\n---\n본문\n", encoding="utf-8")
    with pytest.raises(ValueError, match="중복 키"):
        _spec(
            metadata_fields=["a"], exclude_text_fields=["*"], on_invalid="error"
        ).parse(source)

    with pytest.raises(ValueError, match="예약 필드"):
        _spec(metadata_fields={"source": "file_path"})


@pytest.mark.unit
def test_builder_routes_by_document_extractor_only():
    configs = [{
        "doc_type": "product_slf",
        "extractor": "llm",
        "markdown": {"front_matter": {
            "metadata_fields": ["source_file"],
            "exclude_text_fields": ["*"],
        }},
    }]
    specs = build_markdown_front_matter_specs(configs)
    assert len(specs) == 1
    assert specs[0].matches(" PRODUCT_SLF ")
    assert not specs[0].matches("product_ssf")

    configs[0]["extractor"] = "json_mapping"
    with pytest.raises(ValueError, match="문서 단위 extractor"):
        build_markdown_front_matter_specs(configs)


@pytest.mark.unit
def test_builder_loads_child_markdown_config_and_applies_inline_override(tmp_path: Path):
    child = tmp_path / "product.yaml"
    child.write_text(
        "schema: v2\n"
        "source:\n"
        "  kind: document\n"
        "  pre:\n"
        "    markdown:\n"
        "      front_matter:\n"
        "        metadata_fields:\n"
        "          source_file: source_file\n"
        "          created_at: created_date\n"
        "        exclude_text_fields: ['*']\n",
        encoding="utf-8",
    )
    config = {
        "doc_type": "product_slf",
        "extractor": "llm",
        "config_file": child.name,
        "resource_path": str(tmp_path),
    }

    specs = build_markdown_front_matter_specs([config])
    assert len(specs) == 1
    # 내부 표현은 `alias` 와 같은 방향이다 — `{목표: [원천키…]}`, 먼저 찾은 것을 쓴다.
    # 옛 표기 `metadata_fields`(`{원천키: 목표}`)는 여기서 뒤집혀 흡수된다.
    assert specs[0].field_aliases == {
        "source_file": ["source_file"],
        "created_date": ["created_at"],
    }
    assert specs[0].exclude_text_fields == ("*",)

    config["markdown"] = {"front_matter": {"exclude_text_fields": ["conversion_note"]}}
    overridden = build_markdown_front_matter_specs([config])
    assert overridden[0].field_aliases == specs[0].field_aliases
    assert overridden[0].exclude_text_fields == ("conversion_note",)


@pytest.mark.unit
def test_inline_markdown_false_disables_child_config(tmp_path: Path):
    child = tmp_path / "product.yaml"
    child.write_text(
        "schema: v2\n"
        "source:\n"
        "  kind: document\n"
        "  pre:\n"
        "    markdown:\n"
        "      front_matter:\n"
        "        metadata_fields: [source_file]\n",
        encoding="utf-8",
    )
    config = {
        "doc_type": "product_slf",
        "extractor": "llm",
        "config_file": child.name,
        "resource_path": str(tmp_path),
        "markdown": False,
    }

    assert build_markdown_front_matter_specs([config]) == []

    config["markdown"] = {"front_matter": False}
    assert build_markdown_front_matter_specs([config]) == []


@pytest.mark.unit
def test_front_matter_and_constants_survive_without_llm(monkeypatch):
    stored = []
    monkeypatch.setattr(
        cfe,
        "store_metadata_in_document",
        lambda document, metadata, **kwargs: stored.append(metadata),
    )
    enricher = CustomFieldsEnricher(
        doc_type="product_slf",
        output_fields=["PRODUCT_C", "PRODUCT_NM"],
        constants={"GROUP_C": "SLF"},
    )
    document = AsyncMock()
    enricher._extract_raw_text = lambda _document: "본문"
    context = {}

    asyncio.run(enricher.enrich(
        document,
        doc_type="product_slf",
        _enrichment_context=context,
        _markdown_front_matter={
            "metadata": {"source_pages": 9, "PRODUCT_NM": "구조화 상품명"},
            "prompt_prefix": "[Markdown front matter]\nsource_pages: 9",
        },
    ))

    assert stored == [{
        "PRODUCT_C": None,
        "PRODUCT_NM": "구조화 상품명",
        "source_pages": 9,
        "GROUP_C": "SLF",
    }]
    assert context["metadata"] == stored[0]


@pytest.mark.unit
def test_no_llm_and_no_structured_source_stores_nothing(monkeypatch):
    """LLM 도 없고 front matter/constants 도 없으면 예전처럼 아무것도 저장하지 않는다.

    이 가드가 없으면 url 이 빈 설정에서 output_fields 가 전부 null 로 저장돼 모든 청크에
    빈 property 가 생긴다.
    """
    stored = []
    monkeypatch.setattr(
        cfe,
        "store_metadata_in_document",
        lambda document, metadata, **kwargs: stored.append(metadata),
    )
    enricher = CustomFieldsEnricher(
        doc_type="product_slf",
        output_fields=["PRODUCT_C", "PRODUCT_NM"],
    )
    enricher._extract_raw_text = lambda _document: "본문"
    context = {}

    asyncio.run(enricher.enrich(
        AsyncMock(), doc_type="product_slf", _enrichment_context=context
    ))

    assert stored == []
    assert context == {}


@pytest.mark.unit
def test_config_decided_values_keep_their_type_across_the_document(tmp_path):
    """front matter 와 설정(const/default/transform/compute)이 정한 값은 타입이 보존된다(#360, #388).

    설정이 정한 값까지 문자열로 저장하면 front matter 에 기간이 없는 문서만
    `VALID_FROM: "0"` 이 되어, 같은 필드가 문서마다 int/str 로 갈린다.
    LLM 이 뽑는 필드는 기존 컬렉션 property 타입을 지키려고 종전대로 문자열이다.
    """
    from docling_core.types.doc.document import DoclingDocument

    from genon.preprocessor.processing.enrichment.field_transforms import (
        extract_metadata_from_document,
    )

    (tmp_path / "custom_field_doc.yaml").write_text(textwrap.dedent("""
        schema: v2
        source: {kind: document}
        fields:
          VALID_FROM: {alias: [sales_period], transform: [date_int_flex]}
          SEQ_NO: {default: 7}
          FIXED_NO: {const: 20260101}
          SEQ_HALF: {compute: "SEQ_NO / 2"}
    """), encoding="utf-8")
    enricher = CustomFieldsEnricher(
        config_file="custom_field_doc.yaml", resource_path=str(tmp_path),
        output_fields=["AMOUNT"],
    )
    enricher._extract_raw_text = lambda _document: "본문"
    document = DoclingDocument(name="t")

    asyncio.run(enricher.enrich(
        document,
        doc_type="product_slf",
        _markdown_front_matter={"metadata": {"source_pages": 9}, "prompt_prefix": ""},
    ))
    # LLM 필드가 문자열로 남는 경로는 store_metadata_in_document 단위 테스트가 고정한다.
    stored = extract_metadata_from_document(document)

    assert {k: stored[k] for k in ("source_pages", "VALID_FROM", "SEQ_NO", "FIXED_NO", "SEQ_HALF")} == {
        "source_pages": 9, "VALID_FROM": 0, "SEQ_NO": 7, "FIXED_NO": 20260101, "SEQ_HALF": 3.5,
    }


@pytest.mark.unit
def test_compute_only_document_config_is_stored(tmp_path):
    """LLM·front matter·const·default 없이 compute 만 있는 문서형 설정도 결과를 저장한다(#827).

    실물 설정에는 이런 조합이 없어 계산 재료가 없는 숫자식으로 재현한다.
    """
    from docling_core.types.doc.document import DoclingDocument

    from genon.preprocessor.processing.enrichment.field_transforms import (
        extract_metadata_from_document,
    )

    (tmp_path / "custom_field_doc.yaml").write_text(textwrap.dedent("""
        schema: v2
        source: {kind: document}
        fields:
          TOTAL: {compute: "1 + 2"}
    """), encoding="utf-8")
    enricher = CustomFieldsEnricher(config_file="custom_field_doc.yaml", resource_path=str(tmp_path))
    enricher._extract_raw_text = lambda _document: "본문"
    document = DoclingDocument(name="t")

    asyncio.run(enricher.enrich(document, doc_type="product_slf"))

    assert extract_metadata_from_document(document).get("TOTAL") == 3


@pytest.mark.unit
def test_front_matter_wins_over_llm_and_is_added_to_prompt(monkeypatch):
    stored = []
    monkeypatch.setattr(
        cfe,
        "store_metadata_in_document",
        lambda document, metadata, **kwargs: stored.append(metadata),
    )
    enricher = CustomFieldsEnricher(
        doc_type="product_slf",
        url="http://example",
        model="model",
        output_fields=["PRODUCT_NM"],
        user_prompt="{{raw_text}}",
    )
    enricher._extract_raw_text = lambda _document: "본문"
    enricher._call_llm = AsyncMock(return_value='{"PRODUCT_NM":"LLM 상품명"}')

    asyncio.run(enricher.enrich(
        object(),
        doc_type="product_slf",
        _markdown_front_matter={
            "metadata": {"PRODUCT_NM": "구조화 상품명"},
            "prompt_prefix": "[Markdown front matter]\nfile: 구조화 상품명",
        },
    ))

    assert stored[0]["PRODUCT_NM"] == "구조화 상품명"
    raw_text_arg = enricher._call_llm.await_args.args[0]
    assert raw_text_arg.startswith("[Markdown front matter]")
    assert raw_text_arg.endswith("본문")


def _product_slf_round_trip() -> list[dict]:
    """출고 설정/샘플로 product_slf 파서→청커 왕복을 실제로 돌린다."""
    from fastapi import Request

    from genon.preprocessor.facade.chunking_processor import (
        DocumentProcessor as ChunkProcessor,
    )
    from genon.preprocessor.facade.parser_processor import (
        DocumentProcessor as ParserProcessor,
    )

    async def _run():
        request = Request(scope={"type": "http"})
        parser = ParserProcessor(str(PREPROCESSOR_DIR / SITE_MONIMO / "config.yaml"))  # 모니모 문서유형은 모니모 사이트 설정에 있다
        parser._output_format = "docling"

        source = (
            Path(__file__).resolve().parents[2]
            / "sample_files" / "monimo" / "monimo_product_slf_sample.md"
        )
        # 표 설명은 끈다 — 모니모 preset 주소가 자리표시값(<…>)이라 호출이 실패하고, 모니모 설정
        # validation.checks.llm_call_failure: fail 이 그 실패로 parse 를 중단한다.
        payload = await parser(request, str(source), doc_type="product_slf", log_level=3,
                               table_text_desc=0)
        vectors = await ChunkProcessor()(
            request,
            str(source),
            document=payload,
            chunk_size=10000,
            chunk_mode="section",
            include_chunk_header=0,
        )
        return [vector.model_dump() for vector in vectors]

    return asyncio.run(_run())


@pytest.mark.unit
def test_product_markdown_parser_to_chunk_round_trip():
    """출고 설정/샘플로 front matter 제거와 Docling JSON metadata 왕복을 검증."""
    rows = _product_slf_round_trip()
    forbidden = ("source_file:", "source_pages:", "created_at:", "conversion_note:")
    # 사이트 설정의 markdown.sections 가 안내 섹션 3개(핵심 키워드·문서 개요·내용 색인)를
    # 지워 원문 4쪽만 남는다(#526). 원문 쪽은 모두 짧아 body.merge_short 로 합쳐지므로 청크 수가
    # 아니라 안내 섹션이 본문에 없는지로 본다.
    assert rows
    assert not any(m in row["text"] for row in rows for m in ("핵심 키워드", "문서 개요", "내용 색인"))
    assert all(not any(token in row["text"] for token in forbidden) for row in rows)
    # front matter 값 중 metadata 로 broadcast 되는 것은 설정이 `fields.<목표>.alias` 로
    # 선언한 것뿐이다. 사이트 운영 설정(커밋 263f53ea)은 created_at → created_date 와
    # product_code → PRODUCT_C 만 남기고 source_file / source_pages / author 선언을
    # 걷어냈다. 그래서 여기서는 남아 있는 선언만 단정한다 — 위 `forbidden` 검사가
    # "걷어낸 값이 본문으로 새지도 않는다" 를 함께 지킨다.
    assert all(row["created_date"] == 20260112 for row in rows)
    assert all(row["GROUP_C"] == "SLF" for row in rows)
    assert all(row["doc_type"] == "product_slf" for row in rows)
    # 사이트 설정은 LLM 추출을 쓰지 않는다. PRODUCT_NM 은 front matter `title` 에서
    # "상품요약서" 를 지운 값이고, 샘플에 상품코드가 없으므로 PRODUCT_C 는 `default: null` 이다.
    assert all(row["PRODUCT_NM"] == "삼성 s교통상해보험(2501)(무배당)" for row in rows)
    assert all(row["PRODUCT_C"] is None for row in rows)


@pytest.mark.unit
def test_one_front_matter_key_can_feed_several_targets():
    """`created_at` 하나가 날짜 벡터 필드와 사람이 읽는 표기 양쪽에 필요할 때가 있다.

    front matter 에는 그 키가 하나뿐이라 목표를 하나로 제한하면 둘 중 하나를 포기해야 했다.
    """
    spec = build_markdown_front_matter_specs([{
        "doc_type": "p", "extractor": "llm",
        "markdown": {"front_matter": {
            "metadata_fields": {"created_at": ["created_date", "PRODUCT_ATTRS"]},
        }},
    }])[0]
    # 목표를 키로 뒤집어도 관계는 그대로다 — 목표 둘이 같은 원천키를 가리킨다.
    assert spec.field_aliases == {
        "created_date": ["created_at"],
        "PRODUCT_ATTRS": ["created_at"],
    }


@pytest.mark.unit
def test_fields_alias_declares_the_front_matter_source(tmp_path: Path):
    """`fields.<목표>.alias` 가 front matter 키를 고르는 새 단일 선언 자리다.

    예전에는 같은 개념이 `front_matter.metadata_fields` 와 `fields` 두 자리로 흩어져
    한 필드의 규칙을 두 곳에서 봐야 했다.
    """
    child = tmp_path / "product.yaml"
    child.write_text(
        "schema: v2\n"
        "source:\n"
        "  kind: document\n"
        "  pre:\n"
        "    markdown:\n"
        "      front_matter:\n"
        "        exclude_text_fields: ['*']\n"
        "fields:\n"
        "  AUTHOR: {alias: [author, writer]}\n"
        "  created_date: {alias: [created_at]}\n",
        encoding="utf-8",
    )
    spec = build_markdown_front_matter_specs([{
        "doc_type": "p", "extractor": "llm",
        "config_file": child.name, "resource_path": str(tmp_path),
    }])[0]

    assert spec.field_aliases == {"AUTHOR": ["author", "writer"], "created_date": ["created_at"]}


@pytest.mark.unit
def test_fields_alias_uses_the_first_source_present(tmp_path: Path):
    """여러 원천키를 적으면 **먼저 찾은 것**을 쓴다(다른 kind 의 alias 와 같은 규칙)."""
    source = tmp_path / "sample.md"
    source.write_text("---\nwriter: 김도연\n---\n\n본문.\n", encoding="utf-8")
    spec = MarkdownFrontMatterSpec.from_config({
        "doc_type": "p", "extractor": "llm",
        "markdown": {"front_matter": {"exclude_text_fields": ["*"]}},
        "front_matter_map": {"AUTHOR": ["author", "writer"]},
    })

    assert spec.parse(source).metadata == {"AUTHOR": "김도연"}


@pytest.mark.unit
def test_fields_alias_wins_over_legacy_metadata_fields(tmp_path: Path):
    """같은 목표를 두 자리에 적었으면 새 표기가 이긴다 — 조용히 합치지 않는다."""
    source = tmp_path / "sample.md"
    source.write_text("---\nauthor: 옛값\nwriter: 새값\n---\n\n본문.\n", encoding="utf-8")
    spec = MarkdownFrontMatterSpec.from_config({
        "doc_type": "p", "extractor": "llm",
        "markdown": {"front_matter": {
            "metadata_fields": {"author": "AUTHOR"},
            "exclude_text_fields": ["*"],
        }},
        "front_matter_map": {"AUTHOR": ["writer"]},
    })

    assert spec.parse(source).metadata == {"AUTHOR": "새값"}


@pytest.mark.unit
def test_duplicate_targets_are_still_rejected():
    """목표가 겹치면 어느 원천이 이겼는지 알 수 없어진다 — 종전대로 막는다."""
    with pytest.raises(ValueError, match="중복"):
        build_markdown_front_matter_specs([{
            "doc_type": "p", "extractor": "llm",
            "markdown": {"front_matter": {
                "metadata_fields": {"created_at": "X", "author": ["X"]},
            }},
        }])


# 상품생명·상품화재 캡쳐 형식(#830)을 줄인 원천 — H1, 검색용 제목 줄, `~~~yaml` 메타 블록, 섹션.
FENCED_SOURCE = """# 개인용애니카자동차보험
개인용애니카자동차보험

~~~yaml
product_code: "20051"
sales_status: "판매중"
hierarchy_outline: |
  # 개인용애니카자동차보험
  ## [ 상품 요약서 ]
~~~

## [ 상품 요약서 ]

~~~yaml
context_path: ["개인용애니카자동차보험", "[ 상품 요약서 ]"]
~~~

본문
"""


@pytest.mark.unit
@pytest.mark.parametrize("fence", ["~~~", "```"])
@pytest.mark.parametrize("exclude", [["*"], ["hierarchy_outline"]])
def test_yaml_fence_before_first_subheading_is_front_matter(tmp_path: Path, fence, exclude):
    """1행이 `---` 가 아니면 첫 `##` 앞의 yaml 펜스를 front matter 로 읽고 그 펜스만 본문에서 뺀다.

    일부 키만 빼면 남은 키를 같은 자리에 같은 펜스 형식으로 다시 쓴다. 섹션 뒤 펜스는 대상이 아니다.
    """
    text = FENCED_SOURCE.replace("~~~", fence)
    source = tmp_path / "20051.md"
    source.write_text(text, encoding="utf-8")
    spec = MarkdownFrontMatterSpec.from_config({
        "doc_type": "product_ssf", "extractor": "llm",
        "markdown": {"front_matter": {"exclude_text_fields": exclude}},
        "front_matter_map": {"PRODUCT_C": ["product_code"], "SALE_STATUS": ["sales_status"]},
    })

    result = spec.parse(source)

    assert result.metadata == {"PRODUCT_C": "20051", "SALE_STATUS": "판매중"}
    head = "# 개인용애니카자동차보험\n개인용애니카자동차보험\n\n"
    if exclude == ["*"]:
        assert result.filtered_text == head + text[text.index("\n## "):]
    else:
        assert result.filtered_text.startswith(
            f"{head}{fence}yaml\nproduct_code: '20051'\nsales_status: 판매중\n{fence}\n\n## [ 상품 요약서 ]")
    assert "hierarchy_outline" not in result.filtered_text
    assert "context_path" in result.filtered_text


@pytest.mark.unit
def test_request_front_matter_overrides_source_values(tmp_path: Path):
    """요청 params 의 `front_matter` 를 원천 값 위에 키 단위로 덮는다(겹치면 요청 값 우선).

    원천에 front matter 가 없어도 요청 값만으로 metadata 를 만들고, 요청 값은 본문·프롬프트에 넣지
    않는다. object 가 아니면 요청 형식 오류로 멈춘다.
    """
    from genon.preprocessor.processing.core.errors import GenosServiceException
    from genon.preprocessor.processing.core.parser import ParserCore

    spec = MarkdownFrontMatterSpec.from_config({
        "doc_type": "product_ssf", "extractor": "llm",
        "markdown": {"front_matter": {"exclude_text_fields": ["*"]}},
        "front_matter_map": {"PRODUCT_C": ["product_code"], "SALE_STATUS": ["sales_status"]},
    })
    fenced = tmp_path / "fenced.md"
    fenced.write_text(FENCED_SOURCE, encoding="utf-8")
    plain = tmp_path / "plain.md"
    plain.write_text("# 제목\n본문\n", encoding="utf-8")
    (tmp_path / "out").mkdir()
    overrides = {"sales_status": "판매중지"}

    # ParserCore._prepare_markdown 은 사설 정적 메소드지만, 요청 params 가 front matter 에 닿는 자리다.
    path, ctx = ParserCore._prepare_markdown(
        str(fenced), str(tmp_path / "out"), spec, None, front_matter_overrides=overrides)
    assert ctx["metadata"] == {"PRODUCT_C": "20051", "SALE_STATUS": "판매중지"}
    assert "판매중지" not in ctx["prompt_prefix"] + Path(path).read_text(encoding="utf-8")

    path, ctx = ParserCore._prepare_markdown(
        str(plain), str(tmp_path), spec, None, front_matter_overrides=overrides)
    assert (path, ctx["metadata"]) == (str(plain), {"SALE_STATUS": "판매중지"})

    with pytest.raises(GenosServiceException, match="front_matter 값이 object 가 아님"):
        ParserCore._prepare_markdown(
            str(plain), str(tmp_path), spec, None, front_matter_overrides="판매중지")


# ── document 의 공통 필드 값 파이프라인(values / transform / template) ────────
#
# 실제 원천 파일로 검증한다 — front matter 값의 형태(코드값·비표준 날짜·브랜드 분리)를
# 흉내낸 sample_files/monimo/monimo_product_slf_fields_sample.md 를 쓴다. 생성 스크립트는
# tools/parse_chunk/make_product_slf_fields_sample.py 다.

FIELDS_SAMPLE_MD = (
    Path(__file__).resolve().parents[2]
    / "sample_files" / "monimo" / "monimo_product_slf_fields_sample.md"
)

PIPELINE_V2 = """
schema: v2
source:
  kind: document
  pre:
    markdown:
      front_matter:
        exclude_text_fields: ['*']
fields:
  BRAND_NM:    {alias: [brand]}
  PRODUCT_NM:  {alias: [product_name]}
  PRODUCT_C:   {alias: [product_code]}
  SALE_STATUS: {alias: [sale_state], values: {SALE: ["1"], STOP: ["0"]}}
  created_date: {alias: [created_at], transform: date_int_flex}
  DISPLAY_NM:  {template: "{{BRAND_NM}} {{PRODUCT_NM}}"}
  GROUP_C:     {const: SLF}
llm:
- out: [SUMMARY_TEXT]
  endpoint: {url: "http://example/v1/chat/completions", model: model}
  prompt: {user: "{{raw_text}}"}
"""


def _pipeline_enricher(tmp_path, config_text=PIPELINE_V2):
    """v2 설정 파일을 임시로 쓰고 enricher 와 front matter spec 을 함께 만든다."""
    path = tmp_path / "custom_field_doc.yaml"
    path.write_text(textwrap.dedent(config_text).lstrip(), encoding="utf-8")
    block = {
        "doc_type": "p", "extractor": "llm",
        "config_file": path.name, "resource_path": str(tmp_path),
    }
    enricher = CustomFieldsEnricher(config_file=path.name, resource_path=str(tmp_path))
    spec = build_markdown_front_matter_specs([block])[0]
    return enricher, spec


def _pipeline_fields(tmp_path, config_text=PIPELINE_V2, llm_result=None):
    enricher, spec = _pipeline_enricher(tmp_path, config_text)
    front_matter = spec.parse(FIELDS_SAMPLE_MD).metadata
    return enricher._normalize_output_fields(llm_result or {}, front_matter)


@pytest.mark.unit
def test_document_alias_reads_front_matter(tmp_path: Path):
    """`fields.<목표>.alias` 로 front matter 값을 가져온다."""
    fields = _pipeline_fields(tmp_path)

    assert fields["PRODUCT_C"] == "90001"
    assert fields["BRAND_NM"] == "삼성생명"


@pytest.mark.unit
def test_document_values_folds_a_code_value(tmp_path: Path):
    """`values` — front matter 의 코드값(`"1"`)이 적재 표준값으로 접힌다."""
    assert _pipeline_fields(tmp_path)["SALE_STATUS"] == "SALE"


@pytest.mark.unit
def test_document_transform_runs_on_a_front_matter_value(tmp_path: Path):
    """`transform` — 구분자가 다른 날짜 문자열(`2026.01.12`)이 YYYYMMDD 정수가 된다.

    보고된 요구("프론트메타에서 추출한 항목에 transform 이 필요")의 본체다.
    """
    assert _pipeline_fields(tmp_path)["created_date"] == 20260112


@pytest.mark.unit
def test_document_template_joins_other_fields(tmp_path: Path):
    """`template` — 브랜드와 상품명을 합쳐 표시용 이름을 만든다."""
    fields = _pipeline_fields(tmp_path)

    assert fields["DISPLAY_NM"] == "삼성생명 든든한 여행상해보험(2601)(무배당)"


@pytest.mark.unit
def test_document_pipeline_runs_after_the_merge_priority(tmp_path: Path):
    """적용 순서 `default < LLM < front matter < const` **뒤에** 파이프라인이 돈다.

    다른 kind 와 순서가 어긋나는 것이 이 기능에서 가장 나기 쉬운 결함이다.
    LLM 이 내놓은 값도, const 로 못 박은 값도 파이프라인을 지나야 한다.
    """
    config = """
schema: v2
source:
  kind: document
  pre:
    markdown:
      front_matter:
        exclude_text_fields: ['*']
fields:
  SALE_STATUS: {alias: [sale_state], values: {SALE: ["1"], STOP: ["0"]}}
  LLM_STATUS:  {values: {GOLD: ["1"], SILVER: ["2"]}}
  GROUP_C:     {const: "1", values: {SLF: ["1"]}}
  DISPLAY:     {template: "{{GROUP_C}}/{{SALE_STATUS}}"}
llm:
- out: [LLM_STATUS]
  endpoint: {url: "http://example/v1/chat/completions", model: model}
  prompt: {user: "{{raw_text}}"}
"""
    fields = _pipeline_fields(tmp_path, config, llm_result={"LLM_STATUS": "2"})

    assert fields["SALE_STATUS"] == "SALE"   # front matter 값이 values 를 지난다
    assert fields["LLM_STATUS"] == "SILVER"  # LLM 값도 values 를 지난다
    assert fields["GROUP_C"] == "SLF"        # const 가 덮은 값도 values 를 지난다
    assert fields["DISPLAY"] == "SLF/SALE"   # template 은 파이프라인 마지막이다


@pytest.mark.unit
def test_document_rejects_a_bad_transform_at_startup(tmp_path: Path):
    """잘못된 변환기 이름은 요청 때가 아니라 기동 시에 잡는다(다른 kind 와 동일)."""
    config = """
schema: v2
source:
  kind: document
fields:
  X: {const: "1", transform: no_such_transform}
llm:
- out: [Y]
  endpoint: {url: "http://example/v1/chat/completions", model: model}
  prompt: {user: "{{raw_text}}"}
"""
    with pytest.raises(ValueError, match="no_such_transform"):
        _pipeline_enricher(tmp_path, config)


@pytest.mark.unit
def test_document_without_front_matter_still_works(tmp_path: Path):
    """front matter 가 없는 순수 LLM 경로가 깨지지 않는다.

    `fields.<목표>.alias` 선언이 있어도 원천에 front matter 가 없으면 그 필드는 조용히
    빈 값으로 지나가야 한다 — cs_hpp/card 처럼 md 가 아닌 원천이 이 경로다.
    """
    enricher, _spec = _pipeline_enricher(tmp_path)
    fields = enricher._normalize_output_fields({"SUMMARY_TEXT": "요약"})

    assert fields["SUMMARY_TEXT"] == "요약"
    assert fields["GROUP_C"] == "SLF"
    assert fields.get("PRODUCT_C") is None


@pytest.mark.unit
@pytest.mark.parametrize("name", [
    "custom_field_product_slf.yaml", "custom_field_product_ssf.yaml",
])
def test_multiline_sales_period_is_parsed_without_backtracking(name):
    """판매기간 값에 긴 공백과 줄바꿈이 섞여도 시작·종료일을 바로 뽑는다(#485).

    줄바꿈이 남으면 VALID_FROM/VALID_TO 패턴이 매칭에 실패하면서 공백 분할을 모두 시도하고,
    실패한 값은 0 으로 남았다. 두 설정은 사이트 소유 파일이라 각자 고쳐지므로 둘 다 확인한다.
    """
    import time

    base = PREPROCESSOR_DIR / SITE_MONIMO
    enricher = CustomFieldsEnricher(config_file=name, resource_path=str(base),
                                    model_presets=sibling_presets(base / name))
    value = "2025-12-1 ~" + " " * 3000 + "2026-3-15\n비고"
    started = time.perf_counter()
    fields = enricher._normalize_output_fields({}, {"VALID_FROM": value, "VALID_TO": value})
    elapsed = time.perf_counter() - started
    assert (fields["VALID_FROM"], fields["VALID_TO"]) == (20251201, 20260315)
    assert elapsed < 0.5


@pytest.mark.unit
@pytest.mark.parametrize("line, expected", [
    ('product_code: ["90001"]', "90001"),
    ('product_code:\n  - "90001"', "90001"),
    ('product_code: ["90001", "90002"]', "90001, 90002"),
    ("product_code: []", None),
])
def test_front_matter_array_value_is_flattened(tmp_path: Path, line, expected):
    """front matter 의 스칼라 배열이 transform 없이 PRODUCT_C 에 평문으로 실린다.

    배열을 그대로 두면 출력이 `'["90001"]'` 이 되어 정확 일치 필터에 걸리지 않고, 빈 배열은
    `default: null` 대신 `'[]'` 로 실렸다. 실물 샘플의 상품코드 줄만 바꿔 사이트 설정으로 확인한다.
    """
    base = PREPROCESSOR_DIR / SITE_MONIMO
    name = "custom_field_product_slf.yaml"
    source = FIELDS_SAMPLE_MD.read_text(encoding="utf-8")
    assert 'product_code: "90001"' in source
    sample = tmp_path / FIELDS_SAMPLE_MD.name
    sample.write_text(source.replace('product_code: "90001"', line), encoding="utf-8")

    enricher = CustomFieldsEnricher(config_file=name, resource_path=str(base),
                                    model_presets=sibling_presets(base / name))
    spec = build_markdown_front_matter_specs([{
        "doc_type": "product_slf", "extractor": "llm",
        "config_file": name, "resource_path": str(base),
    }])[0]
    fields = enricher._normalize_output_fields({}, spec.parse(sample).metadata)

    assert fields["PRODUCT_C"] == expected


SALES_FENCED_SOURCE = """# 무배당 상해보험
무배당 상해보험

~~~yaml
product_code: "ZPB257140"
{lines}
~~~

## [ 상품 요약서 ]
본문
"""


@pytest.mark.unit
@pytest.mark.parametrize("lines, overrides, expected", [
    # 판매 중: 종료일이 비어 있으면 99991231
    ('sales_start_date: "20261111"\nsales_end_date: ""\nsales_period: "2026-11-11 ~ "', None,
     (20261111, 99991231)),
    # YYYYMMDD 종료일이 VALID_TO 변환 체인을 지난다
    ('sales_start_date: "20260101"\nsales_end_date: "20260305"\nsales_period: "2026-01-01 ~ 2026-03-05"',
     None, (20260101, 20260305)),
    # 요청 front_matter 의 판매기간이 원천 값보다 우선한다(새 키 우선도 이 행이 보인다)
    ('sales_start_date: "20260101"\nsales_end_date: "20260305"\nsales_period: "2026-01-01 ~ 2026-03-05"',
     {"sales_start_date": "20250101", "sales_end_date": ""}, (20250101, 99991231)),
    # 새 키가 없는 원천은 sales_period 를 쓴다. `~` 뒤가 비면 99991231
    ('sales_period: "2025-12-1 ~ "', None, (20251201, 99991231)),
    # 공백뿐인 종료일도 빈 값이고, 구분자 있는 날짜 표기도 종료일로 읽는다
    ('sales_start_date: "20260101"\nsales_end_date: " "', None, (20260101, 99991231)),
    ('sales_start_date: "20260101"\nsales_end_date: "26.03.05"', None, (20260101, 20260305)),
    # `~` 가 없는 sales_period 는 값 전체를 종료일로 읽는다
    ('sales_period: "2026-01-01"', None, (20260101, 20260101)),
])
def test_product_sales_dates_prefer_new_keys(tmp_path: Path, lines, overrides, expected):
    """VALID_FROM·VALID_TO 는 sales_start_date·sales_end_date 를 먼저 쓰고, 종료일이 비면 99991231 이다.

    VALID_TO 는 마지막 `~` 뒤(없으면 값 전체)를 읽고, 빈 값(공백뿐 포함)은 `date_int` 의
    `on_empty` 가 99991231 로 바꾼다. 사이트 설정으로 확인한다.
    """
    fields = _product_ssf_fields(tmp_path, lines, overrides)

    assert (fields["VALID_FROM"], fields["VALID_TO"]) == expected


def _product_ssf_fields(tmp_path: Path, lines: str, overrides) -> dict:
    """SALES_FENCED_SOURCE 에 lines 를 넣고 모니모 product_ssf 설정으로 필드를 만든다."""
    base = PREPROCESSOR_DIR / SITE_MONIMO
    name = "custom_field_product_ssf.yaml"
    sample = tmp_path / "ZPB257140.md"
    sample.write_text(SALES_FENCED_SOURCE.format(lines=lines), encoding="utf-8")

    enricher = CustomFieldsEnricher(config_file=name, resource_path=str(base),
                                    model_presets=sibling_presets(base / name))
    spec = build_markdown_front_matter_specs([{
        "doc_type": "product_ssf", "extractor": "llm",
        "config_file": name, "resource_path": str(base),
    }])[0]
    return enricher._normalize_output_fields({}, spec.parse(sample, overrides).metadata)


@pytest.mark.unit
@pytest.mark.parametrize("lines, overrides, expected", [
    ('sales_status: "판매중지"', None, "SUSP"),
    ('sales_status: ""', None, "SALE"),
    ("sales_status: null", None, "SALE"),
    # 요청의 빈 값도 원천 값을 덮은 뒤 default 로 채운다
    ('sales_status: "판매중지"', {"sales_status": None}, "SALE"),
    ('sales_status: "판매중지"', {"sales_status": ""}, "SALE"),
])
def test_product_empty_sales_status_uses_default(tmp_path: Path, lines, overrides, expected):
    """판매상태가 null·빈 문자열이면 키가 없을 때와 같이 default(SALE)다."""
    assert _product_ssf_fields(tmp_path, lines, overrides)["SALE_STATUS"] == expected


@pytest.mark.unit
@pytest.mark.parametrize("text, overrides, expected", [
    # 메타 블록에 title 이 없으면 첫 H1. 코드 펜스 안의 `# ` 줄은 H1 이 아니다
    ("```text\n# 펜스 안\n```\n# 개인용애니카자동차보험\n\n~~~yaml\nproduct_code: \"20051\"\n~~~\n", None,
     "개인용애니카자동차보험"),
    # title 이 있으면 title(앞에 적은 별칭 우선)
    ('---\ntitle: "원천 제목"\n---\n# H1 제목\n', None, "원천 제목"),
    # 메타 블록이 없거나 읽지 못해도 H1 은 읽는다(on_missing·on_invalid 기본 ignore)
    ("# 진짜 제목\n본문\n", None, "진짜 제목"),
    ("# 진짜 제목\n~~~yaml\ntitle: [\n~~~\n본문\n", None, "진짜 제목"),
])
def test_h1_alias_reads_first_h1_title(tmp_path: Path, text, overrides, expected):
    """예약 별칭 `$h1` 은 문서 첫 H1 의 텍스트이며, 다른 원천키와 섞어 순서대로 고른다."""
    source = tmp_path / "doc.md"
    source.write_text(text, encoding="utf-8")
    spec = MarkdownFrontMatterSpec.from_config({
        "doc_type": "product_ssf", "extractor": "llm",
        "markdown": {"front_matter": {"exclude_text_fields": ["*"]}},
        "front_matter_map": {"PRODUCT_NM": ["title", "$h1"]},
    })

    result = spec.parse(source, overrides)

    assert result.metadata == {"PRODUCT_NM": expected}
    assert "$h1" not in result.source_fields


@pytest.mark.unit
def test_missing_front_matter_with_request_values_logs_info(tmp_path: Path, caplog):
    """요청 front_matter 값이 있으면 메타 블록이 없어도 경고하지 않고 요청 값 사용 사실을 INFO 로 남긴다."""
    source = tmp_path / "plain.md"
    source.write_text("# 제목\n본문\n", encoding="utf-8")
    spec = MarkdownFrontMatterSpec.from_config({
        "doc_type": "product_ssf", "extractor": "llm",
        "markdown": {"front_matter": {"on_missing": "warn"}},
        "front_matter_map": {"SALE_STATUS": ["sales_status"]},
    })

    with caplog.at_level("INFO"):
        result = spec.parse(source, {"sales_status": "판매중"})

    assert result.metadata == {"SALE_STATUS": "판매중"}
    missing = [r for r in caplog.records if "front matter 없음" in r.getMessage()]
    assert [(r.levelname, r.getMessage()) for r in missing] == [
        ("INFO", "plain.md front matter 없음: 요청 front_matter 값 사용 (키=['sales_status'])")]


@pytest.mark.unit
def test_alias_missing_warning_skips_fields_with_default(tmp_path: Path, caplog):
    """default 를 지정한 목표필드는 원천키가 없어도 default 로 채워지므로 누락 경고에서 뺀다."""
    # 사이트 설정으로 기동 경로(build_markdown_front_matter_specs)를 지나야 자식 yaml 의 default 가 실린다
    base = PREPROCESSOR_DIR / SITE_MONIMO
    source = tmp_path / "old.md"
    source.write_text('---\ntitle: "상품"\n---\n# 제목\n본문\n', encoding="utf-8")
    spec = build_markdown_front_matter_specs([{
        "doc_type": "product_ssf", "extractor": "llm",
        "config_file": "custom_field_product_ssf.yaml", "resource_path": str(base),
    }])[0]

    with caplog.at_level("WARNING"):
        spec.parse(source)

    missing = [r.getMessage() for r in caplog.records if "별칭 원천 키 누락" in r.getMessage()]
    assert len(missing) == 1 and "SALE_STATUS" not in missing[0] and "VALID_FROM" in missing[0]


@pytest.mark.unit
@pytest.mark.parametrize("llm_result, warned", [({}, False), ({"SALE_STATUS": "SUSP"}, True)])
def test_front_matter_override_warning_compares_only_llm_values(
    tmp_path: Path, caplog, llm_result, warned,
):
    """front matter 값과 다르다는 경고는 LLM 이 실제로 낸 값과 비교할 때만 남긴다(default 로 채운 값 제외)."""
    config = """
schema: v2
source:
  kind: document
  pre:
    markdown:
      front_matter: {exclude_text_fields: ['*']}
fields:
  SALE_STATUS: {alias: [sales_status], default: SALE}
llm:
- out: [SALE_STATUS]
  endpoint: {url: "http://example/v1/chat/completions", model: model}
  prompt: {user: "{{raw_text}}"}
"""
    enricher, _spec = _pipeline_enricher(tmp_path, config)

    with caplog.at_level("WARNING"):
        fields = enricher._normalize_output_fields(llm_result, {"SALE_STATUS": "판매종료"})

    assert fields["SALE_STATUS"] == "판매종료"
    assert any("LLM 추출값이 달라" in r.getMessage() for r in caplog.records) is warned
