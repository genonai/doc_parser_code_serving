"""activity config.yaml 의 `# @options: a | b` 줄(Studio 콤보박스 값 목록)이 코드의 허용 값과 같은지 본다.

주석은 기동 로더가 읽지 않으므로, 코드의 허용 값이 바뀌어도 기동·다른 테스트로는 드러나지 않는다.
"""
import re
from pathlib import Path

import pytest

from genon.preprocessor.processing.chunking import chunk_quality, table_shape, text_norm
from genon.preprocessor.processing.common import config_parse, parser_config

_PREPROC = Path(__file__).resolve().parents[2]
# test_enrichment_yaml_unit.ACTIVITY_CONFIGS 와 같은 대상(표준 + 각 사이트 activity 설정)
ACTIVITY_CONFIGS = sorted(str(p.relative_to(_PREPROC.parent)) for p in [
    *_PREPROC.glob("activities/*/config.yaml"), *_PREPROC.parent.glob("sites/*/activities/*/config.yaml")])
_KEY = re.compile(r"^(\s*)(- )?([A-Za-z_]\w*|\"[^\"]*\"|'[^']*'):(.*)$")
_OPTIONS = re.compile(r"^\s*# @options:(.*)$")
_BOOL = ("true", "false")

# 경로 → 코드의 허용 값. 상수가 없는 log_level(0~5)과 layout_model_type 만 목록을 둔다.
_COMMON = {
    "common.log_level": ("5", "4", "3", "2", "1", "0"),
    "output.table_format": table_shape.TABLE_FORMAT_VALUES,
}
_ALLOWED = {
    "parse": {
        **_COMMON,
        **{f"validation.checks.{k}": v for k, v in parser_config.VALIDATION_CHECKS.items()},
        "layout.layout_model_type": ("genos_layout", "docling_layout"),
        "enrichment.table_text_description.enable": _BOOL,
    },
    "chunk": {
        **_COMMON,
        **{f"validation.checks.{k}": chunk_quality.MODES for k in chunk_quality.REASONS},
        "validation.checks.max_chars": chunk_quality._MAX_CHARS_MODES,
        "chunking.chunk_mode": tuple(dict.fromkeys(config_parse._CHUNK_MODES.values())),
        "chunking.table_as_chunk": _BOOL,
        "chunking.include_chunk_header": _BOOL,
        "chunking.text_cleanup.mode": tuple(text_norm._VALID_MODES),
        "output.table_row_serialization": _BOOL,
    },
}


def _hints(text: str):
    """(@options 값 목록, 바로 아래 옵션의 경로, 그 옵션의 값) 을 차례로 낸다."""
    stack, pending = [], None
    for line in text.splitlines():
        m = _OPTIONS.match(line)
        if m:
            pending = [v.strip() for v in m.group(1).split("|")]
            continue
        if not line.strip() or line.lstrip().startswith("#"):
            assert pending is None, f"@options 뒤에 옵션이 아닌 줄: {line!r}"
            continue
        k = _KEY.match(line)
        if not k:
            continue
        indent = len(k.group(1)) + (2 if k.group(2) else 0)
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack.append((indent, k.group(3)))
        if pending is not None:
            value = k.group(4).split(" #")[0].strip().strip("\"'")
            yield pending, ".".join(key for _, key in stack), value
            pending = None


@pytest.mark.unit
@pytest.mark.parametrize("rel", ACTIVITY_CONFIGS)
def test_options_hint_matches_code(rel):
    allowed = _ALLOWED[Path(rel).parent.name.split("_")[0]]
    for options, path, value in _hints((_PREPROC.parent / rel).read_text(encoding="utf-8")):
        assert path in allowed, f"{rel}: {path} 는 @options 대상이 아님"
        assert sorted(options) == sorted(allowed[path]), f"{rel}: {path} 값 목록 {options} != 코드 {allowed[path]}"
        assert value in options, f"{rel}: {path} 값 {value!r} 가 @options 목록에 없음"
