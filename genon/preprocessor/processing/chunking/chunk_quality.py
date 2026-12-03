"""이상 청크 판정(설정 파일 최상단 validation).

유효 내용이 없거나, 지나치게 짧거나, 반복·문자 손상이 심한 청크를 찾아 적재 대상에서
뺀다. 기준은 yaml 최상단 `validation` 블록이 정하고, 모든 판정은 사람이 읽을 수 있는
근거(측정값·임계값)를 남긴다. 기본값의 근거와 재측정 방법은 manual/chunking_processor.md
"판정 기준의 근거" 절에 있다.

검사(같은 처리끼리는 앞의 것이 대표 사유다)

  char_stutter    같은 글자 반복 덩어리가 연달아 붙음, 웃음 표기 제외(선택 검사, 제목 포함)
  blank           판정용 텍스트가 공백뿐
  no_content      내용 문자(str.isalnum) 0자
  broken_chars    손상 문자 개수와 점유율이 모두 기준 이상
  repetition      반복 지표 하나가 횟수 기준 이상이고 중복 점유율도 기준 이상
  min_chars       내용 문자 수가 유형별 하한 미만
  foreign_script  한국어·영어가 아닌 문자체계가 섞임, 한자가 길게 이어진 중국어 문장 포함(선택 검사, 제목 포함)

검사마다 처리(disabled·report·drop·fail)를 정하고(적지 않은 검사는 disabled), 한 청크가 여러
검사에 걸리면 판정한 검사들 중 가장 무거운 처리를 따른다(Config.mode, judge). 요청 doc_type 이
drop_whole_document 에 있으면 drop 판정은 chunk 제외 대신 문서 실패다(Session._stop_document).

설계 원칙은 "애매하면 통과" 다. 정상 청크를 빼면 그 내용이 검색에서 영구히 사라지지만,
놓친 불량 청크는 다음 조정에서 잡으면 된다. 아래 예외 규칙은 실제 청크 실측에서 오탐이 난 뒤
넣은 것이므로 근거 없이 빼지 않는다. 오탐 형태는 tests/fixtures/chunk_quality/cases.yaml 의
정상(N) 사례로 고정한다.

  - 반복 단위에 내용 문자가 없으면 반복으로 세지 않는다(구분선, 표 구분선)
  - 반복은 마크업을 걷어낸 판정용 텍스트에서 센다(HTML 표의 `</td><td>` 반복)
  - 반복은 표 밖 텍스트에서만 센다. 병합 셀(colspan) 값이 열마다 복사된 정상 표가
    `| (전년 대비) | (전년 대비) | …` 처럼 같은 문구 반복으로 걸렸다(실측 hwpx·md 통계표).
    표를 행 문장으로 풀어 쓴 `[표 행 요약]` 블록도 같은 복사본을 담으므로 함께 뺀다
  - 표가 든 청크는 길이 하한을 적용하지 않는다(limits.min_chars.table 로 켤 수 있다)
  - 코드·수식 청크는 길이 하한과 반복 판정을 적용하지 않는다
  - 반복·손상은 횟수와 점유율을 함께 넘어야 한다
  - 동일 문자 연속은 글자만 센다(금액·계좌 번호의 `0` 연속)
  - 걷어내는 마크업은 영문 태그 이름의 HTML 태그와 주석뿐이다(`0 < 금리 < 5%` 비교식)

검증 키는 요청 파라미터로 바꿀 수 없다. `config_parse.CONFIG_PATH_ALIASES` 에 넣으면 요청 한
줄로 검증을 우회할 수 있게 되므로 넣지 않는다. docling 타입은 import 하지 않는다.
"""
from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import lru_cache
from types import SimpleNamespace
from typing import Any, Optional

from genon.preprocessor.processing.chunking.table_splitter import ROW_LINES_LABEL
from genon.preprocessor.processing.core.errors import ChunkValidationError

_log = logging.getLogger(__name__)

ATTR = "_chunk_validation"
# 처리 방식. disabled=검사 안 함, report=기록만, drop=그 chunk 만 뺌(drop_whole_document 문서유형은
# 문서 실패), fail=문서 실패.
MODES = ("disabled", "report", "drop", "fail")
_WEIGHT = {"report": 0, "drop": 1, "fail": 2}
# 대표 사유를 고르는 순서(같은 처리끼리).
REASONS = ("char_stutter", "blank", "no_content", "broken_chars", "repetition", "min_chars",
           "foreign_script")
# 옛 action 이 한꺼번에 정하던 검사(이전 안내·측정 도구가 쓴다).
BASIC_REASONS = ("blank", "no_content", "broken_chars", "repetition", "min_chars")
OPTIONAL_REASONS = ("char_stutter", "foreign_script")
# max_chars 는 chunk 를 판정하지 않고 최종 출력 길이만 보고하므로 report 까지만 받는다.
CHECKS = REASONS + ("max_chars",)
_MAX_CHARS_MODES = ("disabled", "report")
# char_stutter: 같은 글자 반복 덩어리가 이만큼 이상 붙어 있으면 깨짐으로 본다(무무무무배배배배).
STUTTER_MIN_RUNS = 2

# 오류 메시지 앞머리. 호출자가 메시지로 원인을 구분한다.
CHUNK_ALL_REJECTED = "CHUNK_ALL_REJECTED"
CHUNK_REJECTED = "CHUNK_REJECTED"
CHUNK_VALIDATION_ERROR = "CHUNK_VALIDATION_ERROR"
_STAGE = "chunk_validation"

# 성공 응답의 chunk_validation 요약에 싣는 청크 수, 본문 미리보기·섹션 경로 길이, 섹션 경로 수.
SUMMARY_MAX_ITEMS = 20
PREVIEW_MAX_CHARS = 200
SECTION_MAX_PATHS = 5


@dataclass(frozen=True)
class Config:
    """검증 설정. 기준값 기본값은 실측(계획서 3.6)으로 정한 값이다.

    yaml 의 `limits.<검사>.<항목>` 은 아래 기준값 필드로 펼쳐 담는다(_LIMITS). checks 에
    적지 않은 검사는 disabled 다.
    """
    checks: dict = field(default_factory=dict, hash=False)  # 검사 → disabled | report | drop | fail
    min_chars: int = 4              # 문서·평문 청크 내용 문자 하한
    row_min_chars: int = 0          # 행 청크 하한(FAQ·메뉴 보호를 위해 기본 끔)
    table_min_chars: int = 0        # 표가 든 청크 하한(기본 끔)
    repeat_min_count: int = 10
    repeat_max_share: float = 0.5   # 반복 중복 점유율 하한(이름과 달리 이 값 이상이면 걸린다)
    broken_max_share: float = 0.3   # 깨진 문자 점유율 하한(위와 같다)
    broken_min_count: int = 3
    max_chars: int = 0              # 출력 청크 글자 수 상한(checks.max_chars: report 일 때만 0 초과). 보고만 한다(#528)
    stutter_min_run: int = 3        # char_stutter 의 글자당 반복 횟수
    foreign_min_count: int = 10     # foreign_script 의 외래 문자 수 하한
    foreign_han_run: int = 10       # foreign_script 에서 외래 문자로 세는 한자 연속 길이 하한
    # drop 판정을 chunk 제외 대신 문서 실패로 처리할 문서유형(정규화한 이름).
    drop_whole_document: frozenset = field(default_factory=frozenset, compare=False, hash=False)
    # 이 문서에 적용된 drop 범위. chunk | document(요청 doc_type 이 drop_whole_document 에 있음)
    drop_scope: str = "chunk"

    def mode(self, reason: str) -> str:
        """검사 하나의 처리. checks 에 적지 않았으면 disabled."""
        return self.checks.get(reason, "disabled")

    @property
    def rejects(self) -> bool:
        """chunk 를 빼거나 문서를 실패시키는 검사가 하나라도 있는지."""
        return any(self.mode(reason) in ("drop", "fail") for reason in REASONS)


# yaml limits.<검사>.<항목> → (Config 필드, 최솟값). 최솟값이 None 이면 0~1 비율이다.
_LIMITS = {
    "min_chars": {"text": ("min_chars", 0), "row": ("row_min_chars", 0), "table": ("table_min_chars", 0)},
    "repetition": {"count": ("repeat_min_count", 2), "share": ("repeat_max_share", None)},
    "broken_chars": {"count": ("broken_min_count", 0), "share": ("broken_max_share", None)},
    # 1 이면 모든 한글 두 글자가 걸린다.
    "char_stutter": {"run": ("stutter_min_run", 2)},
    # han_run 이 1 이면 한자 병기 한 글자까지 모두 외래 문자로 센다.
    "foreign_script": {"count": ("foreign_min_count", 1), "han_run": ("foreign_han_run", 2)},
    "max_chars": {"count": ("max_chars", 1)},
}
_WHERE = "validation"
_TOP_KEYS = ("checks", "drop_whole_document", "limits")
_BASIC_LIST = "·".join(BASIC_REASONS)
# 없앤 키 → 옮길 방법. 옛 설정을 조용히 무시하지 않고 기동 시 새 위치를 알린다. 이름만 바꾼 것이
# 아니라 뜻이 바뀐 키(enable·action·by_doc_type)는 옮기는 방법을 적는다.
_REMOVED = {
    "enable": "삭제 필요(checks 에 적은 검사만 동작, enable: false 였으면 validation 블록 삭제)",
    "action": f"validation.checks 에 기본 검사 5개({_BASIC_LIST})를 각각 그 값으로 지정 필요",
    "by_doc_type": "action: fail 이던 문서유형은 validation.drop_whole_document 목록에 추가 필요"
                   "(문서유형별 checks·limits 변경은 지원하지 않음)",
    "drop_scope": "문서 전체를 보류할 문서유형을 validation.drop_whole_document 목록에 지정 필요",
    "hold": "문서 전체를 보류할 문서유형을 validation.drop_whole_document 목록에 지정 필요",
    "max_chars": "validation.checks.max_chars: report 와 validation.limits.max_chars.count: <글자 수> 로 지정 필요",
    "fail_on_any": f"validation.checks 에 기본 검사 5개({_BASIC_LIST})를 각각 fail 로 지정 필요",
    "fail_reasons": "validation.checks.<검사>: fail 로 지정 필요",
    "report_reasons": "validation.checks.<검사>: report 로 지정 필요",
    "stutter_min_run": "validation.checks.char_stutter(켜기)·validation.limits.char_stutter.run(기준값)으로 지정 필요",
    "foreign_min_count": "validation.checks.foreign_script(켜기)·validation.limits.foreign_script.count(기준값)으로 지정 필요",
    "min_chars": "validation.limits.min_chars.text 로 지정 필요",
    "row_min_chars": "validation.limits.min_chars.row 로 지정 필요",
    "table_min_chars": "validation.limits.min_chars.table 로 지정 필요",
    "repeat_min_count": "validation.limits.repetition.count 로 지정 필요",
    "repeat_max_share": "validation.limits.repetition.share 로 지정 필요",
    "broken_min_count": "validation.limits.broken_chars.count 로 지정 필요",
    "broken_max_share": "validation.limits.broken_chars.share 로 지정 필요",
}


def _parse_number(value: Any, minimum: Optional[int], path: str) -> Any:
    if minimum is None:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError(f"{path}: 0~1 사이 비율 지정 필요 (받은 값={value!r})")
        return float(value)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{path}: {minimum} 이상의 정수 지정 필요 (받은 값={value!r})")
    return value


def _parse_checks(checks: Any) -> dict:
    where = f"{_WHERE}.checks"
    if not isinstance(checks, dict):
        raise ValueError(f"{where}: 검사별 object 지정 필요 (예: 다음 줄에 blank: drop)")
    for reason, mode in checks.items():
        if reason not in CHECKS:
            raise ValueError(f"{where}.{reason}: 지원하지 않는 검사임 (검사: {list(CHECKS)})")
        allowed = _MAX_CHARS_MODES if reason == "max_chars" else MODES
        if mode not in allowed or isinstance(mode, bool):
            # yaml 은 따옴표 없는 off·no 를 false 로 읽는다.
            raise ValueError(f"{where}.{reason}: {' | '.join(allowed)} 중 하나 지정 필요 "
                             f"(받은 값={mode!r})")
    return dict(checks)


def _parse_limits(limits: Any) -> dict:
    where = f"{_WHERE}.limits"
    if not isinstance(limits, dict):
        raise ValueError(f"{where}: 검사별 object 지정 필요 (예: 다음 줄에 min_chars: 아래 text: 4)")
    values: dict = {}
    for reason, items in limits.items():
        path = f"{where}.{reason}"
        if reason not in _LIMITS:
            raise ValueError(f"{path}: 지원하지 않는 검사임 (기준값이 있는 검사: {list(_LIMITS)})")
        if not isinstance(items, dict):
            raise ValueError(f"{path}: 항목별 object 지정 필요 (허용 항목: {list(_LIMITS[reason])})")
        for name, value in items.items():
            if name not in _LIMITS[reason]:
                raise ValueError(f"{path}.{name}: 지원하지 않는 항목임 (허용 항목: {list(_LIMITS[reason])})")
            key, minimum = _LIMITS[reason][name]
            values[key] = _parse_number(value, minimum, f"{path}.{name}")
    return values


def _parse_doc_types(raw: Any) -> frozenset:
    where = f"{_WHERE}.drop_whole_document"
    if not isinstance(raw, list) or not all(isinstance(v, str) and v.strip() for v in raw):
        raise ValueError(f"{where}: 문서유형 이름 목록 지정 필요 (예: [product_slf, news_ifp], "
                         f"받은 값={raw!r})")
    return frozenset(_normalize_doc_type(v) for v in raw)


def _normalize_doc_type(value: Any) -> str:
    return str(value or "").strip().lower()


def config_from_cfg(cfg: dict) -> Optional[Config]:
    """설정 파일 최상단 `validation` → Config. 블록이 없거나 동작하는 검사가 없으면 None.

    checks 에 disabled 가 아닌 값으로 적은 검사(max_chars: report 포함)가 하나도 없으면 검증을
    실행하지 않는다 — 메타 필드 대조(missing_fields) 보고도 하지 않는다. 오기입은 요청 때가
    아니라 **기동 시** 실패한다(ValueError). 검사가 모두 disabled 인 블록도 검사한다.
    """
    cfg = cfg or {}
    # 옛 위치·옛 키는 한 번에 모두 알린다 — 하나씩 알리면 옮길 때마다 기동을 다시 해야 한다.
    legacy = []
    chunking = cfg.get("chunking")
    if isinstance(chunking, dict) and "validation" in chunking:
        legacy.append("chunking.validation: 지원하지 않는 위치임, 최상단 validation 블록으로 이동 필요"
                      "(chunking 과 같은 들여쓰기)")
        old = chunking["validation"]
        if isinstance(old, dict):
            legacy.extend(f"chunking.validation.{key}: 지원하지 않는 키임, {_REMOVED[key]}"
                          for key in old if key in _REMOVED)
    raw = cfg.get(_WHERE)
    if isinstance(raw, dict):
        legacy.extend(f"{_WHERE}.{key}: 지원하지 않는 키임, {_REMOVED[key]}" for key in raw if key in _REMOVED)
    if legacy:
        raise ValueError("\n".join(legacy))
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f"{_WHERE}: object 지정 필요 (예: 다음 줄에 checks: 아래 blank: drop)")
    for key in raw:
        if key not in _TOP_KEYS:
            raise ValueError(f"{_WHERE}.{key}: 지원하지 않는 키임 (허용 키: {list(_TOP_KEYS)})")
    checks = _parse_checks(raw["checks"]) if "checks" in raw else {}
    values = _parse_limits(raw["limits"]) if "limits" in raw else {}
    doc_types = _parse_doc_types(raw["drop_whole_document"]) if "drop_whole_document" in raw else frozenset()
    if checks.get("max_chars") == "report":
        if "max_chars" not in values:
            raise ValueError(f"{_WHERE}.limits.max_chars.count: checks.max_chars 가 report 이면 "
                             f"1 이상의 정수 지정 필요")
    else:
        values.pop("max_chars", None)   # 기준값만 적으면 검사를 켜지 않는다
    if not any(mode != "disabled" for mode in checks.values()):
        return None
    return Config(checks=checks, drop_whole_document=doc_types, **values)


def config_for(owner, doc_type: Any = None) -> Optional[Config]:
    """processor 에 실린 설정에 요청 doc_type 의 drop 범위를 적용한다. 꺼져 있으면 None.

    요청 doc_type 이 drop_whole_document 에 있으면 drop_scope=document 인 설정을 돌려준다.
    `object.__new__` 로 __init__ 을 우회한 인스턴스에는 속성이 없으므로 꺼진 것으로 본다.
    """
    cfg = getattr(owner, ATTR, None)
    if cfg is None:
        return None
    if _normalize_doc_type(doc_type) in cfg.drop_whole_document:
        return replace(cfg, drop_scope="document")
    return cfg


# ---------------------------------------------------------------------------
# 판정
# ---------------------------------------------------------------------------

# 판정용으로 걷어내는 마크업. 태그 이름이 영문자로 시작하는 HTML 태그와 주석만 대상이다.
# `<[^>]+>` 처럼 넓게 잡으면 `0 < 금리 < 5%` 같은 비교식이나 `<가입대상>` 같은 본문 표기까지
# 지워져 정상 청크가 제외됐다.
_TAG_RE = re.compile(r"<!--.{0,200}?-->|</?[A-Za-z][A-Za-z0-9:-]*(?:[\s/][^<>\n]{0,200})?>", re.S)
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:\-|]+\|[\s:\-|]*$")
_TABLE_ROW_RE = re.compile(r"^\s*\|", re.M)
_HTML_TABLE_RE = re.compile(r"<table\b.*?</table\s*>", re.I | re.S)
_ROW_LINES_RE = re.compile(r"^" + re.escape(ROW_LINES_LABEL) + r"[ \t]*$", re.M)
_GLYPH_RE = re.compile(r"GLYPH<[^>]*>|GLYPH\w+")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# 잘못된 인코딩으로 바뀐 한글. U+FFFD 가 남지 않아 위 규칙으로는 세지 못한다.
#   占쏙옙   깨진 문자(U+FFFD)를 UTF-8 로 저장한 것을 CP949 로 다시 읽은 고정 패턴
#   ë³´í—˜  UTF-8 한글(3바이트, 첫 바이트 0xEA~0xED)을 Latin-1·cp1252 로 읽은 것. 첫 글자 ê~í 뒤에
#            0x80~0xBF 바이트가 바뀐 글자 두 개가 온다. 프랑스어 é(0xE9)·è 등은 첫 글자 범위 밖이다
_CP1252_CONT = "\u20ac\u201a\u0192\u201e\u2026\u2020\u2021\u02c6\u2030\u0160\u2039\u0152\u017d" \
               "\u2018\u2019\u201c\u201d\u2022\u2013\u2014\u02dc\u2122\u0161\u203a\u0153\u017e\u0178"
_MOJIBAKE_RE = re.compile("占쏙옙|[\u00ea-\u00ed][\u0080-\u00bf%s]{2}" % _CP1252_CONT)
_SPACES_RE = re.compile(r"[ \t]+")
_WS_RE = re.compile(r"\s+")
_CODE_LABELS = frozenset({"code", "formula"})


@lru_cache(maxsize=8)
def _phrase_re(min_count: int):
    # 길이 4~50자 문구(group 1)가 같은 구분 공백(group 2)을 사이에 두고 min_count 회 이상 연속.
    # 마지막 회차 뒤의 공백은 요구하지 않는다. 한 문단 안에 `문구 ` 를 이어 쓰면 판정 전 strip 이
    # 마지막 공백을 지워, 공백까지 단위로 보면 10회가 9회로 세졌다.
    return re.compile(r"(.{4,50}?)(\s*)(?:\1\2){%d,}\1" % (min_count - 2), re.S)


@dataclass
class Verdict:
    """판정 결과 1건. 여러 사유에 걸려도 청크 1건으로 센다."""
    reason: str
    extra: tuple
    measures: dict
    limits: dict
    action: str = "report"   # 걸린 검사들의 처리 중 가장 무거운 것(report < drop < fail)

    def describe(self) -> str:
        """고객에게 보여줄 근거 한 줄."""
        m, lim = self.measures, self.limits
        if self.reason == "blank":
            return "본문 없음"
        if self.reason == "no_content":
            return f"내용 문자 0자(공백 제외 {m['chars']}자)"
        if self.reason == "broken_chars":
            return f"깨진 문자 {m['broken']}자 / {m['raw_chars']}자({m['broken_share']:.0%})"
        if self.reason == "repetition":
            parts = []
            if m["run"]:
                parts.append(f"동일 문자 {m['run']}회 연속")
            if m["line"]:
                parts.append(f"동일 줄 {m['line']}회")
            if m["phrase"]:
                parts.append(f"동일 문구 {m['phrase']}회")
            return ", ".join(parts) + f", 중복 {m['dup_share']:.0%}"
        if self.reason == "char_stutter":
            return f"같은 글자 {lim['stutter_min_run']}회 이상 반복 {m['stutter']}구간 연속"
        if self.reason == "foreign_script":
            han = (f", {lim['foreign_han_run']}자 이상 이어진 한자 {m['han']}자 포함"
                   if m.get("han") else "")
            return (f"한글과 다른 문자체계가 섞인 낱말 {m['mixed']}개, "
                    f"다른 문자체계 {m['foreign']}자(하한 {lim['foreign_min_count']}자{han})")
        return f"내용 문자 {m['content']}자 < 하한 {lim['min_chars']}자"

    def message(self) -> str:
        """성공 응답 요약에 싣는 고객 문구. 로그 문구(describe)와 따로 둔다."""
        m, lim = self.measures, self.limits
        if self.reason == "blank":
            return "본문이 비어 있음"
        if self.reason == "no_content":
            return "글자·숫자 없이 기호나 태그만 있음"
        if self.reason == "broken_chars":
            # 공백으로 분류되는 제어 문자(\x0b 등)는 깨진 문자로 세지만 분모에서는 빠지므로,
            # 고객 문구에서는 분모가 분자보다 작아지지 않게 맞춘다. 판정 측정값은 바꾸지 않는다.
            total = max(m["raw_chars"], m["broken"])
            return (f"깨진 문자가 많음(깨진 문자 {m['broken']}자 / 전체 {total}자, "
                    f"{m['broken'] / total:.0%})")
        if self.reason == "repetition":
            # 중복 점유율은 로그(describe)에만 남기고 고객 문구에는 싣지 않는다.
            parts = []
            if m["run"]:
                parts.append(f"같은 문자 {m['run']}회 연속")
            if m["line"]:
                parts.append(f"같은 줄 {m['line']}회")
            if m["phrase"]:
                parts.append(f"같은 문구 {m['phrase']}회")
            return f"같은 내용이 반복됨({', '.join(parts)})"
        if self.reason == "foreign_script":
            han = (f", 그중 {lim['foreign_han_run']}자 이상 이어진 한자 {m['han']}자"
                   if m.get("han") else "")
            return (f"한국어·영어가 아닌 문자가 섞임(섞인 낱말 {m['mixed']}개, "
                    f"다른 문자 {m['foreign']}자{han})")
        if self.reason == "char_stutter":
            return f"같은 글자가 겹쳐 반복됨(같은 글자 {lim['stutter_min_run']}회 이상 반복 {m['stutter']}구간 연속)"
        return f"본문이 지나치게 짧음(글자·숫자 {m['content']}자, 최소 {lim['min_chars']}자)"


def _has_alnum(text: str) -> bool:
    return any(c.isalnum() for c in text)


def _judged_text(body: str) -> str:
    """판정용 사본: 표 구분선 줄을 빼고 태그와 표 칸 경계를 공백으로 바꾼다."""
    lines = [line for line in body.split("\n") if not _TABLE_SEP_RE.match(line)]
    return _SPACES_RE.sub(" ", _TAG_RE.sub(" ", "\n".join(lines)).replace("|", " "))


def _outside_tables(body: str) -> str:
    """표 부분을 뺀 텍스트. 반복 판정에만 쓴다.

    빼는 것은 HTML 표, 구분선(`| --- |`)이 있는 마크다운 표 블록, 표 뒤의 `[표 행 요약]`
    블록이다. 표가 없는 청크는 그대로 둔다 — `|` 로 시작하는 인용·로그나 본문 속 라벨 문자열을
    표로 오인하지 않기 위해서다.

    뺀 자리에는 서로 다른 표식을 남긴다. 그냥 지우면 표 사이에 있던 같은 낱말끼리 붙어 없던
    반복 줄이 생긴다. `[표 행 요약]` 은 행 문장이 여러 줄에 걸쳐 끝을 정할 수 없으므로 라벨
    줄부터 끝까지 뺀다(뒤 문단도 반복 판정에서 빠지므로 더 관대한 쪽이다).
    """
    if not has_table(body):
        return body
    marks = iter(range(1 << 30))
    match = _ROW_LINES_RE.search(body)
    if match:
        body = body[:match.start()]
    # HTML 표는 줄을 나누지 않고 그 자리에 표식만 둔다(태그를 공백으로 바꾸던 원래 줄 구조 유지).
    body = _HTML_TABLE_RE.sub(lambda _: f" ⟦{next(marks)}⟧ ", body)
    out: list = []
    block: list = []
    for line in body.split("\n") + [""]:
        if _TABLE_ROW_RE.match(line):
            block.append(line)
            continue
        if block:
            is_table = any(_TABLE_SEP_RE.match(row) for row in block)
            out.extend([f"⟦{next(marks)}⟧"] if is_table else block)
            block = []
        out.append(line)
    return "\n".join(out[:-1])


def has_table(text: str) -> bool:
    return "<table" in text.lower() or _TABLE_ROW_RE.search(text) is not None


def code_like(chunk) -> bool:
    """docling 청크의 doc_items 라벨에 코드·수식이 있는지. 행·평문 청크는 라벨이 없다."""
    items = getattr(getattr(getattr(chunk, "source", None), "meta", None), "doc_items", None)
    for item in items or ():
        label = getattr(item, "label", "")
        if str(getattr(label, "value", label)).lower() in _CODE_LABELS:
            return True
    return False


def _repetition(judged: str, min_count: int) -> tuple:
    """(최장 연속 문자, 최다 반복 줄, 최다 연속 문구, 중복 구간 문자 수).

    중복 구간은 원본 한 벌을 뺀 사본의 문자 위치를 모아 공백이 아닌 문자만 센다. 같은 줄이
    연속되면 줄 지표와 문구 지표가 같은 구간을 함께 가리키므로, 지표별 길이를 더하면 실제보다
    커져 정상 문단이 섞인 청크까지 제외됐다(정상 문단 2개 + `□ 해당 없음` 10줄이 실제 22% 인데
    56% 로 계산됐다).

    연속 문자는 문자(isalpha)만 센다. 숫자를 세면 `10000000000원` 같은 금액·계좌 번호가
    반복으로 걸린다. 숫자만 길게 이어진 손상은 문구 지표(`0000` 이 min_count 회 연속)가 잡는다.
    """
    dup: set = set()
    run, prev, best_run, run_end = 1, None, 0, 0
    for i, c in enumerate(judged):
        run = run + 1 if c == prev else 1
        prev = c
        if c.isalpha() and run >= min_count and run > best_run:
            best_run, run_end = run, i + 1
    if best_run:
        dup.update(range(run_end - best_run + 1, run_end))

    positions: dict = {}
    offset = 0
    for raw in judged.split("\n"):
        line = _WS_RE.sub(" ", raw).strip()
        if line:
            positions.setdefault(line, []).append((offset, offset + len(raw)))
        offset += len(raw) + 1
    best_line = 0
    for line, spans in positions.items():
        if len(spans) >= min_count and _has_alnum(line):
            best_line = max(best_line, len(spans))
            for start, end in spans[1:]:
                dup.update(range(start, end))

    best_phrase = 0
    for match in _phrase_re(min_count).finditer(judged):
        unit, sep = match.group(1), match.group(2)
        if _has_alnum(unit):
            step = len(unit) + len(sep)
            best_phrase = max(best_phrase, (len(match.group(0)) + len(sep)) // step)
            dup.update(range(match.start() + step, match.end()))
    return best_run, best_line, best_phrase, sum(1 for i in dup if not judged[i].isspace())


_STUTTER_CHAR_RE = re.compile("[\uac00-\ud7a3\u4e00-\u9fff]")
# 웃음 소리를 적는 음절. 이 음절의 덩어리만 이어진 구간(하하하호호호)은 정상 표기로 보고 세지 않는다.
_LAUGH_SYLLABLES = frozenset("하허호후흐히헤해크키킥큭캬깔껄낄")


def _stutter(text: str, min_run: int) -> int:
    """같은 글자가 min_run 회 이상 이어진 덩어리가 연달아 붙은 최대 개수.

    한글 음절과 CJK 한자만 센다. 덩어리는 같은 글자의 최대 연속이라 이웃 덩어리는 서로 다른
    글자다 — `一一一一一一` 은 덩어리 하나로 센다. 공백·태그·다른 문자가 끼면 이어지지 않는다.
    이어진 덩어리가 모두 웃음 음절(_LAUGH_SYLLABLES)이면 세지 않는다. 하나라도 다른 글자가 섞이면
    (하하하나나나) 모든 덩어리를 센다.
    """
    best = chain = i = 0
    laugh_only = True
    while i < len(text):
        j = i + 1
        while j < len(text) and text[j] == text[i]:
            j += 1
        if j - i >= min_run and _STUTTER_CHAR_RE.match(text[i]):
            chain += 1
            laugh_only = laugh_only and text[i] in _LAUGH_SYLLABLES
            if not laugh_only:
                best = max(best, chain)
        else:
            chain = 0
            laugh_only = True
        i = j
    return best


# foreign_script 에서 낱말은 글자·숫자가 이어진 덩어리다.
_WORD_RE = re.compile(r"[^\W_]+")


# 외래 문자로 세는 문자체계. 유니코드 글자 이름의 첫 낱말(HALFWIDTH·FULLWIDTH 다음 낱말)로 가린다.
# 한글·라틴·그리스와, 문자체계가 아닌 글자(수식 글자·단위 기호·수학 문자·반각 한글 자모·미할당
# 코드포인트)는 목록에 없으므로 세지 않는다. 한자는 KS X 1001 밖의 것만 센다(_is_foreign). 단
# 한글·공백 없이 han_run 자 이상 붙어 이어진 한자는 KS X 1001 안의 것이라도 중국어 문장으로 보고
# 센다(_foreign). 한국어 문서의 한자 병기는 保險·被保險者 처럼 몇 자씩 끊기고, 번체·한국 한자로 쓴
# 중국어 문장은 한자가 수십 자씩 이어진다.
_FOREIGN_SCRIPTS = frozenset((
    "HIRAGANA", "KATAKANA", "BOPOMOFO", "YI", "CYRILLIC", "ARMENIAN", "GEORGIAN", "HEBREW",
    "ARABIC", "SYRIAC", "THAANA", "ETHIOPIC", "THAI", "LAO", "KHMER", "MYANMAR", "TIBETAN",
    "MONGOLIAN", "DEVANAGARI", "BENGALI", "GURMUKHI", "GUJARATI", "ORIYA", "TAMIL", "TELUGU",
    "KANNADA", "MALAYALAM", "SINHALA",
))


@lru_cache(maxsize=4096)
def _is_foreign(c: str) -> bool:
    """한국어·영어가 아닌 문자체계의 글자인지.

    _FOREIGN_SCRIPTS 에 든 문자체계의 글자(범주 Lo·Ll·Lu)와 KS X 1001 에 없는 한자만 센다.
    보조 기호(범주 Lm: ʼ ˆ ー ｰ 々), 단위 기호(ℓ Ω Å), 수학 문자, 반각 한글 자모, 미할당
    코드포인트처럼 특정 언어를 가리키지 않는 글자는 세지 않는다.
    """
    if unicodedata.category(c) not in ("Lo", "Ll", "Lu"):
        return False
    words = unicodedata.name(c, "").split()
    if words and words[0] in ("HALFWIDTH", "FULLWIDTH"):
        words = words[1:]
    if not words:
        return False
    if words[0] == "CJK":
        try:
            c.encode("euc-kr")                          # KS X 1001 한자
            return False
        except UnicodeEncodeError:
            return True
    return words[0] in _FOREIGN_SCRIPTS


# 한자: CJK 통합 한자(확장 A·B 이후 포함)와 호환 한자.
_HAN_RE = re.compile("[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003134f]+")


def _foreign(text: str, han_run: int) -> tuple:
    """(한글과 외래 문자가 함께 든 낱말 수, 외래 문자 수, 그중 han_run 자 이상 이어진 한자 수).

    이어진 한자는 덩어리째 외래 문자로 센다. 섞인 낱말은 _is_foreign 글자만 본다 — 保險나이 처럼
    KS X 1001 한자를 한글에 붙여 쓴 것은 한자 병기와 구분할 수 없다.
    """
    han = 0

    def _cut(match):
        nonlocal han
        if len(match.group(0)) < han_run:
            return match.group(0)
        han += len(match.group(0))
        return ""

    rest = _HAN_RE.sub(_cut, text)
    foreign = han + sum(1 for c in rest if ord(c) >= 0x250 and _is_foreign(c))
    if not foreign:
        return 0, 0, 0
    mixed = sum(1 for m in _WORD_RE.finditer(text)
                if any(_is_foreign(c) for c in m.group(0))
                and any(0xAC00 <= ord(c) <= 0xD7A3 for c in m.group(0)))
    return mixed, foreign, han


def measure(text: Optional[str], *, prefix_len: int = 0, repeat_min_count: int = 10) -> dict:
    """판정에 쓰는 측정값. 실측 스크립트가 통과 청크의 분포를 잴 때도 쓴다.

    prefix_len 은 코어가 본문 앞에 붙인 접두(문서 접두·HEADER 경로) 길이다. 측정은 그 뒤
    본문으로 한다. 반복 지표(run/line/phrase)는 repeat_min_count 이상인 것만 센다.
    """
    body = (text or "")[prefix_len:]
    judged = _judged_text(body.strip())
    # 손상 판정은 정규화 전 본문으로 한다. 정규화가 손상 증거(GLYPH<…> 태그)를 지우지 않게.
    broken = (sum(len(m.group(0)) for m in _GLYPH_RE.finditer(body))
              + len(_CTRL_RE.findall(body)) + body.count("\ufffd")
              + sum(len(m.group(0)) for m in _MOJIBAKE_RE.finditer(body)))
    raw_chars = sum(1 for c in body if not c.isspace())
    chars = sum(1 for c in judged if not c.isspace())
    # 반복은 표 밖에서만 센다. 분모(chars)는 청크 전체라 표가 큰 청크일수록 관대하다.
    run, line, phrase, dup = _repetition(
        _judged_text(_outside_tables(body.strip())), repeat_min_count)
    return {
        "blank": not body.strip(),
        "content": sum(1 for c in judged if c.isalnum()),
        "chars": chars,
        "raw_chars": raw_chars,
        "broken": broken,
        "broken_share": broken / (raw_chars or 1),
        "run": run, "line": line, "phrase": phrase,
        "dup_share": dup / (chars or 1),
        "has_table": has_table(body),
    }


def judge(text: Optional[str], *, kind: str = "docling", code_like: bool = False,
          prefix_len: int = 0, cfg: Config, headings=(), text_only: bool = False) -> Optional[Verdict]:
    """청크 본문 1건을 판정한다. 통과면 None. 출력 본문은 바꾸지 않는다.

    disabled 가 아닌 검사를 모두 본 뒤, 걸린 검사들의 처리 중 가장 무거운 것(fail > drop >
    report)을 Verdict.action 으로 정한다. 대표 사유는 그 처리를 가진 사유 중 REASONS 순서의
    첫 번째다. 검사 하나가 먼저 걸렸다고 다른 검사를 건너뛰면, 더 무거운 처리를 가진 검사가
    묻힌다.

    char_stutter·foreign_script 는 접두(HEADER 줄)와 headings 까지 포함해 본다. 제목에만 깨짐이
    있는 청크나 본문이 빈 청크도 놓치지 않기 위해서다. 기본 검사끼리는 blank 면 나머지를,
    no_content 면 길이·반복·손상을 따로 세지 않는다(disabled 면 다음 검사로 넘어간다).

    text_only 면 char_stutter·foreign_script 만 본다. 음성 전사·시트 통째 적재처럼 다른 판정에서
    빠지는 chunk 에 쓴다.
    """
    def on(reason: str) -> bool:
        return cfg.mode(reason) != "disabled"

    hits: list = []
    measures: dict = {}
    limits: dict = {}
    if on("char_stutter") or on("foreign_script"):
        whole = "\n".join([*(headings or ()), text or ""])
        if on("char_stutter"):
            stutter = _stutter(whole, cfg.stutter_min_run)
            if stutter >= STUTTER_MIN_RUNS:
                hits.append("char_stutter")
                measures["stutter"] = stutter
                limits["stutter_min_run"] = cfg.stutter_min_run
        if on("foreign_script"):
            mixed, foreign, han = _foreign(whole, cfg.foreign_han_run)
            if mixed or foreign >= cfg.foreign_min_count:
                hits.append("foreign_script")
                measures.update(mixed=mixed, foreign=foreign, han=han)
                limits.update(foreign_min_count=cfg.foreign_min_count,
                              foreign_han_run=cfg.foreign_han_run)
    if not text_only:
        m = measure(text, prefix_len=prefix_len, repeat_min_count=cfg.repeat_min_count)
        if m["blank"] and on("blank"):
            hits.append("blank")
            measures.setdefault("chars", 0)
        elif m["content"] == 0 and on("no_content"):
            hits.append("no_content")
            measures.update(content=0, chars=m["chars"])
        else:
            if kind == "row":
                min_chars = cfg.row_min_chars
            elif code_like:
                min_chars = 0
            elif m["has_table"]:
                min_chars = cfg.table_min_chars
            else:
                min_chars = cfg.min_chars
            basic = [reason for reason, hit in (
                ("broken_chars", m["broken"] >= cfg.broken_min_count
                 and m["broken_share"] >= cfg.broken_max_share),
                ("repetition", not code_like and bool(m["run"] or m["line"] or m["phrase"])
                 and m["dup_share"] >= cfg.repeat_max_share),
                ("min_chars", m["content"] < min_chars),
            ) if hit and on(reason)]
            if basic:
                hits += basic
                measures.update((k, round(v, 3) if isinstance(v, float) else v)
                                for k, v in m.items() if k not in ("blank", "has_table"))
                limits.update(
                    min_chars=min_chars, repeat_min_count=cfg.repeat_min_count,
                    repeat_max_share=cfg.repeat_max_share, broken_min_count=cfg.broken_min_count,
                    broken_max_share=cfg.broken_max_share)
    if not hits:
        return None
    action = max((cfg.mode(reason) for reason in hits), key=_WEIGHT.__getitem__)
    ordered = sorted(hits, key=lambda r: (-_WEIGHT[cfg.mode(r)], REASONS.index(r)))
    return Verdict(ordered[0], tuple(r for r in REASONS if r in ordered[1:]), measures, limits, action)


def drops_chunk(verdict: Optional[Verdict]) -> bool:
    """이 판정으로 chunk 가 빠지는지(drop) 또는 문서가 실패하는지(fail)."""
    return verdict is not None and verdict.action != "report"


def rejects_doc_chunk(cfg: Config):
    """청커 단계 DocChunk 가 초기 검사(Session.check_chunk)에서 버려질지 판정하는 함수.

    짧은 청크 병합이 버려질 청크를 건너뛰고, 합친 결과가 버려질 청크가 되는 병합을 피하는 데
    쓴다. 초기 검사와 같은 입력(청크 본문, 코드·수식 라벨)으로 판정해야 결과가 어긋나지 않는다.
    """
    def _rejects(doc_chunk) -> bool:
        return drops_chunk(judge(doc_chunk.text, code_like=code_like(SimpleNamespace(source=doc_chunk)),
                                      cfg=cfg))
    return _rejects


# ---------------------------------------------------------------------------
# 문서 1건의 검증 진행(코어 청커가 쓴다)
# ---------------------------------------------------------------------------

# 메시지 앞머리 코드 → 응답의 reason_code(#528). 앞머리는 하위호환을 위해 그대로 둔다.
_REASON_CODES = {
    CHUNK_ALL_REJECTED: "CHUNK_D002",
    CHUNK_REJECTED: "CHUNK_D003",
    CHUNK_VALIDATION_ERROR: "CHUNK_P005",
}


def _error(code: str, message: str) -> ChunkValidationError:
    # 재시도로 해결되지 않는 오류다.
    return ChunkValidationError(
        "1", f"{code}: {message}", stage=_STAGE, error_type="permanent",
        reason_code=_REASON_CODES[code])


@dataclass
class _Origin:
    """vector_meta 1건이 어느 청크에서 왔는지. 최종 검사가 접두를 빼는 데 쓴다."""
    vector_meta: Any
    prefix: str
    kind: str
    code_like: bool
    index: int
    page: Any
    flagged: bool = False
    headings: tuple = ()
    item: Optional[dict] = None     # report 모드 초기 검사의 요약 항목(최종 본문으로 채운다)
    expected: Optional[dict] = None  # 이 청크에 그대로 실려야 하는 파서 메타(#528)


def _same_value(expected: Any, actual: Any) -> bool:
    """메타 값이 같은가. 정수·문자열이나 목록·JSON 문자열처럼 표기만 다른 값은 같다고 본다."""
    if expected == actual:
        return True
    if actual is None:
        return False

    def norm(value: Any) -> str:
        if isinstance(value, str) and value[:1] in ("[", "{"):
            try:   # JSON 문자열로 직렬화된 목록·객체는 풀어서 비교한다
                value = json.loads(value)
            except ValueError:
                return value
        if isinstance(value, (dict, list, tuple)):
            return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
        return str(value)
    return norm(expected) == norm(actual)


def _prefix_len(origin: Optional[_Origin], text: str) -> int:
    return (len(origin.prefix) if origin is not None and origin.prefix
            and text.startswith(origin.prefix) else 0)


def _summary_item(verdict: Verdict, page, index) -> dict:
    """응답 요약 1건의 뼈대. preview 는 본문을 알 때 채운다(모르면 빈 문자열).

    index 는 로그의 index 와 같은 원래 청크 순번이다. 같은 페이지의 청크를 구분하는 데 쓴다.
    """
    item: dict = {}
    if isinstance(index, int) and not isinstance(index, bool):
        item["index"] = index
    if isinstance(page, int) and not isinstance(page, bool) and page >= 1:
        item["page"] = page
    item.update(reason=verdict.reason, message=verdict.message(), preview="")
    return item


def _fill_from_output(item: dict, text: str, prefix_len: int, headings) -> None:
    """출력 본문(훅·마스킹·정제를 거친 vector_meta.text)으로 preview 와 section 을 채운다.

    응답에는 data 와 같은 내용만 내보낸다. 섹션 경로는 출력 본문에 그대로 들어 있는 것만
    싣는다 — 헤딩을 따로 내보내면 헤딩과 본문에 걸친 인용문의 마스킹을 피해 간다.
    """
    preview = _display_controls(text[prefix_len:]).strip()[:PREVIEW_MAX_CHARS]
    section = [h[:PREVIEW_MAX_CHARS] for h in headings or () if h and h in text]
    item["preview"] = preview
    if section:
        item["section"] = section[:SECTION_MAX_PATHS]


def _display_controls(text: str) -> str:
    """제어 문자를 눈에 보이는 기호로 바꾼다(C0 는 U+2400 대역, DEL 은 U+2421)."""
    return _CTRL_RE.sub(
        lambda m: "\u2421" if m.group(0) == "\x7f" else chr(0x2400 + ord(m.group(0))), text)


class Session:
    """문서 1건의 검증. 판정·기록·로그를 맡고 코어는 호출만 한다.

    초기 검사(check_chunk)는 청크가 vector_meta 가 되기 전에, 최종 검사(finalize)는
    edit_output 훅이 끝난 뒤 돌려줄 목록에 건다. 훅이 본문을 바꾸거나 새 vector_meta 를
    만들어도 최종 검사를 거친다.
    """

    def __init__(self, cfg: Config, file_path: str = "", marker_vectors=(), display=None):
        self.cfg = cfg
        # 초기 검사에서 뺀 청크의 preview 를 만들 때 쓰는 변환(마스킹·표현 정리). 코어가 넘긴다.
        self._display = display
        self.file_name = os.path.basename(file_path or "") or "-"
        self.rejected = 0            # drop 모드에서 제외한 건수
        self.records: list = []      # 판정에 걸린 청크(모드 무관)
        self._items: list = []       # 응답 요약용 상세(앞 SUMMARY_MAX_ITEMS 건)
        self.n_input = 0
        self._input_pages: Counter = Counter()
        self._origins: dict = {}
        self._markers = {id(v): v for v in marker_vectors}
        self._default_kind = "docling"
        self._flagged_initial = False
        self._pending_item: Optional[dict] = None
        # 청킹 중 빠지거나 다른 값으로 덮어써진 메타 필드(#528). 청크를 버리지 않는 보고 항목이다.
        self.missing_fields: Counter = Counter()
        # 글자 수 상한(max_chars)을 넘은 출력 청크. 버리지 않는 보고 항목이다(#528).
        self.over_length: list = []

    # --- 판정 1건 ---
    def _check(self, text, *, kind, code_like, prefix_len, stage, index, page,
               headings=(), text_only: bool = False) -> Optional[Verdict]:
        """판정 1건.

        초기 검사의 본문은 훅·마스킹을 거치기 전이라 그대로 내보내지 않는다. drop 으로 빠지는
        청크는 출력 본문이 생기지 않으므로 코어가 넘긴 display(마스킹·표현 정리)를 거친 본문으로
        preview 를 만든다. report 의 초기 항목은 뒤에 출력 본문으로 채운다. 최종 검사의 본문은
        data 에 실리는 출력 본문과 같다.
        """
        try:
            verdict = judge(text, kind=kind, code_like=code_like, prefix_len=prefix_len,
                            cfg=self.cfg, headings=headings, text_only=text_only)
        except Exception as exc:
            if not self.cfg.rejects:
                # 모든 검사가 report 면 청크를 빼지 않으므로 판정 실패가 적재 결과를 바꾸지 않는다.
                # 관측용 기능이 적재를 막지 않도록 기록만 하고 통과시킨다.
                _log.error("[chunk_validation] report file=%s index=%s chunk 판정 건너뜀: "
                           "판정 오류 (%s)", self.file_name, index, exc, exc_info=True)
                return None
            # drop 모드는 검증하지 않은 결과를 돌려주지 않는다.
            raise _error(CHUNK_VALIDATION_ERROR,
                         f"chunk 판정 중 오류: {self.file_name} #{index} ({exc})") from exc
        if verdict is None:
            return None
        self.records.append({"stage": stage, "index": index, "page": page,
                             "reason": verdict.reason})
        self._pending_item = None
        if len(self._items) < SUMMARY_MAX_ITEMS:
            item = _summary_item(verdict, page, index)
            if stage == "initial":
                self._pending_item = item
                if self.cfg.rejects and self._display is not None:
                    _fill_from_output(item, self._display(text), 0, headings)
            else:
                _fill_from_output(item, text, prefix_len, headings)
            self._items.append(item)
        _log.info(
            "[chunk_validation] %s file=%s index=%s page=%s stage=%s reason=%s extra=%s "
            "근거=%s measures=%s limits=%s",
            verdict.action, self.file_name, index, page, stage, verdict.reason,
            ",".join(verdict.extra) or "-", verdict.describe(), verdict.measures, verdict.limits)
        self._stop_document(verdict, index)
        if verdict.action == "drop":
            self.rejected += 1
        return verdict

    def _stop_document(self, verdict: Optional[Verdict], index) -> None:
        """fail 판정, 또는 drop_whole_document 문서유형의 drop 판정이면 문서를 실패 처리한다."""
        if verdict is None or verdict.action == "report":
            return
        if verdict.action == "fail":
            raise _error(CHUNK_REJECTED,
                         f"불량 chunk 있어 문서 실패 처리: {self.file_name} "
                         f"#{index} ({verdict.reason}: {verdict.describe()})")
        if self.cfg.drop_scope == "document":
            raise _error(CHUNK_REJECTED,
                         f"불량 chunk 있어 문서 전체 보류(drop_whole_document 문서유형): "
                         f"{self.file_name} #{index} ({verdict.reason}: {verdict.describe()})")

    def _recheck_reported(self, text: str, origin) -> bool:
        """초기 검사에서 기록만 한 chunk 의 출력 본문을 다시 판정한다. 빼야 하면 True."""
        if not self.cfg.rejects:
            return False
        verdict = judge(text, kind=origin.kind, code_like=origin.code_like,
                        prefix_len=_prefix_len(origin, text), cfg=self.cfg, headings=origin.headings)
        self._stop_document(verdict, origin.index)
        if verdict is not None and verdict.action == "drop":
            self.rejected += 1
            return True
        return False

    def check_chunk(self, chunk, index: int) -> bool:
        """초기 검사. 청크를 빼야 하면 True(report 모드는 항상 False)."""
        self._pending_item = None
        self.n_input += 1
        self._input_pages[chunk.page] += 1
        self._default_kind = chunk.kind
        verdict = self._check(chunk.text, kind=chunk.kind, code_like=code_like(chunk),
                              prefix_len=0, stage="initial", index=index, page=chunk.page,
                              headings=chunk.headings)
        self._flagged_initial = verdict is not None
        return drops_chunk(verdict)

    def remember(self, vector_meta, chunk, prefix: str, index: int,
                 expected: Optional[dict] = None) -> None:
        """chunk_to_vector_meta 가 만든 vector_meta 의 출처를 기록한다.

        접두는 끝 공백을 빼고 기록한다. text_cleanup 의 표현 정리가 본문이 빈 청크에서
        접두 끝 줄바꿈까지 지우므로, 그대로 두면 접두만 남은 청크가 접두와 맞지 않아
        `HEADER:` 줄이 본문으로 판정된다.
        """
        self._origins[id(vector_meta)] = _Origin(
            vector_meta, (prefix or "").rstrip(), chunk.kind, code_like(chunk), index, chunk.page,
            flagged=self._flagged_initial, headings=tuple(chunk.headings or ()),
            item=self._pending_item if self._flagged_initial else None, expected=expected)

    # --- 최종 검사 ---
    def finalize(self, vector_metas) -> list:
        """edit_output 뒤 최종 검사. drop 모드면 걸린 것을 뺀 목록을 돌려준다.

        개수가 줄었으면 호출자가 순번을 다시 맞춘다(vector_meta.refresh_stats). 그 모듈이
        docling 타입을 import 하므로 여기서 부르지 않는다.
        """
        items = list(vector_metas or [])
        kept: list = []
        for position, item in enumerate(items):
            if self._markers.get(id(item)) is item:
                # 음성 전사·시트 통째 적재 chunk 는 다른 판정에서 빠지지만, 문서 유형과 상관없이 적용하기로
                # 한 글자 깨짐 판정(char_stutter·foreign_script)은 받는다(#777).
                if any(self.cfg.mode(r) != "disabled" for r in OPTIONAL_REASONS):
                    text = getattr(item, "text", None)
                    verdict = self._check(
                        text if isinstance(text, str) else "", kind="marker", code_like=False,
                        prefix_len=0, stage="final", index=getattr(item, "i_chunk_on_doc", position),
                        page=getattr(item, "i_page", None), text_only=True)
                    if drops_chunk(verdict):
                        continue
                kept.append(item)
                continue
            origin = self._origins.get(id(item))
            if origin is not None and origin.vector_meta is not item:
                origin = None
            if origin is not None and origin.flagged:
                # report 모드에서 초기 검사가 이미 기록한 청크다. 두 번 세지 않고, 요약 항목은
                # 출력 본문으로 채운다. 훅이 버리거나 edit_output 이 뺀 청크는 빈 채로 남는다.
                text = getattr(item, "text", None)
                text = text if isinstance(text, str) else ""
                if origin.item is not None:
                    _fill_from_output(origin.item, text, _prefix_len(origin, text), origin.headings)
                # 기록만 한 chunk 라도 훅이 바꾼 출력 본문이 빼거나 멈출 대상이면 일반 chunk 와 같게
                # 처리한다(#777). 기록은 초기 검사의 것 하나만 남긴다.
                if self._recheck_reported(text, origin):
                    continue
                kept.append(item)
                continue
            text = getattr(item, "text", None)
            text = text if isinstance(text, str) else ""
            # 훅이 본문을 바꿔 접두로 시작하지 않으면 전체로 판정한다(더 관대하다).
            prefix_len = _prefix_len(origin, text)
            verdict = self._check(
                text,
                kind=origin.kind if origin else self._default_kind,
                code_like=origin.code_like if origin else False,
                prefix_len=prefix_len, stage="final",
                index=origin.index if origin else getattr(item, "i_chunk_on_doc", position),
                page=origin.page if origin else getattr(item, "i_page", None),
                # 훅이 새로 만든 청크는 섹션을 알 수 없다.
                headings=origin.headings if origin else ())
            if drops_chunk(verdict):
                if position == 0 and origin is not None and origin.prefix:
                    _log.warning(
                        "[chunk_validation] file=%s 최종 검사에서 첫 chunk 제외: "
                        "첫 chunk 전용 접두는 다시 붙이지 않음", self.file_name)
                continue
            kept.append(item)

        if not kept and items:
            raise all_rejected_error(self)
        self._check_meta(kept)
        if self.cfg.max_chars:
            # 임베딩 모델이 받는 것은 접두를 포함한 출력 본문 전체이므로 그 길이로 잰다.
            for position, item in enumerate(kept):
                text = getattr(item, "text", None)
                n_char = len(text) if isinstance(text, str) else 0
                if n_char > self.cfg.max_chars:
                    self.over_length.append({
                        "index": getattr(item, "i_chunk_on_doc", position),
                        "page": getattr(item, "i_page", None), "n_char": n_char})
        self.log_summary(kept)
        return kept

    def _check_meta(self, kept) -> None:
        """최종 출력 청크에 파서 메타가 그대로 실렸는지 대조한다(#528).

        훅(edit_output 포함)이 끝난 뒤 남은 청크만 본다. 행 청크는 청크마다, 문서 청크는
        문서당 한 번 센다. 훅이 새로 만든 청크는 출처를 모르므로 대조하지 않는다.
        """
        doc_lost: set = set()
        for item in kept:
            origin = self._origins.get(id(item))
            if origin is None or origin.vector_meta is not item or not origin.expected:
                continue
            lost = [key for key, value in origin.expected.items()
                    if not _same_value(value, getattr(item, key, None))]
            if origin.kind == "docling":
                doc_lost.update(lost)
            else:
                self.missing_fields.update(lost)
        self.missing_fields.update(doc_lost)

    # --- 기록 ---

    def summary(self) -> Optional[dict]:
        """성공 응답에 싣는 요약. 판정에 걸린 청크도 빠진 메타 필드도 없으면 None."""
        if not self.records and not self.missing_fields and not self.over_length:
            return None
        out = {"drop_scope": self.cfg.drop_scope, "count": len(self.records),
               "reasons": self.reason_counts(), "items": list(self._items)}
        if self.missing_fields:
            out["missing_fields"] = dict(self.missing_fields)
        if self.over_length:
            out["max_length"] = {"limit": self.cfg.max_chars, "count": len(self.over_length),
                                 "items": self.over_length[:SUMMARY_MAX_ITEMS]}
        return out

    def reason_counts(self) -> dict:
        return dict(Counter(r["reason"] for r in self.records))

    def log_summary(self, survivors) -> None:
        flagged_pages = Counter(r["page"] for r in self.records if r["stage"] == "initial")
        empty_pages = sorted(
            (p for p, n in flagged_pages.items() if n >= self._input_pages.get(p, 0)),
            key=str)
        rate = len(self.records) / self.n_input if self.n_input else 0.0
        _log.info(
            "[chunk_validation] drop_scope=%s file=%s 입력=%d 판정=%d 제외=%d 생존=%d 사유별=%s "
            "판정률=%.1f%% 전체_chunk_판정_페이지=%s",
            self.cfg.drop_scope, self.file_name, self.n_input, len(self.records), self.rejected,
            len(list(survivors)), self.reason_counts(), rate * 100, empty_pages or "-")
        if self.rejected:
            # 문서 일부만 적재되므로 info 요약과 별도로 warning 을 남긴다.
            _log.warning("[chunk_validation] file=%s chunk %d건 제외 후 적재 진행: 사유별=%s",
                         self.file_name, self.rejected, self.reason_counts())
        if self.missing_fields:
            _log.warning("[chunk_validation] file=%s parser 가 만든 메타 필드가 최종 chunk 에서 "
                         "빠지거나 값이 바뀜: 필드별 chunk 수=%s",
                         self.file_name, dict(self.missing_fields))
            _log.warning("processor.py 의 edit_chunk·edit_output 훅이 그 필드를 지우거나 "
                         "덮어쓰는지 확인 필요")
        if self.over_length:
            _log.warning("[chunk_validation] file=%s 글자 수 상한(%d) 초과 chunk=%d건 최대=%d자",
                         self.file_name, self.cfg.max_chars, len(self.over_length),
                         max(item["n_char"] for item in self.over_length))


def all_rejected_error(session: Session) -> ChunkValidationError:
    return _error(
        CHUNK_ALL_REJECTED,
        f"모든 chunk 가 검증 기준에 걸려 제외됨: {session.file_name} "
        f"(입력 {session.n_input}건, 사유별 {session.reason_counts()})")


def start(owner, job, marker_vectors=(), display=None) -> Optional[Session]:
    """문서 1건의 검증을 시작한다. 검증이 꺼져 있으면 None.

    display 는 초기 검사에서 뺀 청크의 preview 에 적용할 변환이다(출력 본문과 같은 마스킹·정제).
    """
    cfg = config_for(owner, getattr(job, "doc_type", None))
    if cfg is None:
        return None
    return Session(cfg, getattr(job, "file_path", ""), marker_vectors, display)
