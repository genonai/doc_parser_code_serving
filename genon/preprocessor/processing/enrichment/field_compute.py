"""계산식 필드(v2 `fields.<이름>.compute`) — 다른 필드 값으로 숫자를 계산한다.

    DISCOUNT_RATE:
      compute: "DISCOUNT_AMT * 100 / PRICE_AMT"
      round: floor          # floor·trunc·half_up·half_even. 생략하면 반올림하지 않는다
      digits: 0             # 소수 자릿수(round 와 함께만). 생략 시 0

`template` 은 값을 글자로 잇고, `compute` 는 숫자를 계산한다. 내부 형태는
`compute: {목표필드: {"expr": 식, "round": 방식|None, "digits": 자릿수|None}}` 이다(config_v2 가 만든다).

## 문법

`+ - * /`, 괄호, 단항 `+ -`, 10진 숫자 리터럴(`100`, `0.5`), 필드 이름(`[_A-Za-z][_0-9A-Za-z]*`).
식은 Python `ast` 로 구문만 분석하고 허용한 노드를 이 모듈이 직접 평가한다. `eval`·`compile` 은 쓰지 않는다.
숫자 리터럴은 원문 그대로 `Decimal` 로 읽는다(float 를 거치지 않는다).

## 값

- 피연산자는 int·유한 float·Decimal·숫자 문자열(앞뒤 공백 허용)만 숫자로 읽는다. 그 밖의 값(None·빈 문자열·
  콤마나 단위가 섞인 문자열·bool·목록·NaN 등)이 하나라도 있으면 결과는 None 이다. 0 나누기도 None 이다.
- 계산과 반올림은 독립 Decimal context 에서 끝내고, 결과는 정수와 같으면 int, 아니면 float 로 낸다.
  compute 끼리 참조할 때는 앞 필드의 반올림까지 끝낸 Decimal 을 읽는다.

## 실행 시점

값 파이프라인의 transform(원천 필드) 뒤, template 앞이다. 그래서 template 은 계산 결과를 참조할 수 있지만,
계산은 template·seq·pack 산출과 rows/records/sections 의 `llm_fields` 산출(값 파이프라인 뒤에 채워진다)을
참조할 수 없다 — 그 시점에 값이 없으므로 기동 시 거부한다. compute 끼리는 선언 순서와 무관하게 의존 순서로 돈다.

이 모듈은 docling 을 import 하지 않는다(설정 dict 와 값만 다룬다).
"""
from __future__ import annotations

import ast
import graphlib
import math
import re
from decimal import (
    ROUND_DOWN, ROUND_FLOOR, ROUND_HALF_EVEN, ROUND_HALF_UP,
    Context, Decimal, DivisionByZero, InvalidOperation, Overflow, localcontext,
)
from typing import Any

COMPUTE_KEY = "compute"

ROUND_MODES = {
    "floor": ROUND_FLOOR,          # 음의 무한대 방향(-42.4 → -43)
    "trunc": ROUND_DOWN,           # 0 방향(-42.4 → -42)
    "half_up": ROUND_HALF_UP,      # 사사오입(0.5 는 0 에서 먼 쪽)
    "half_even": ROUND_HALF_EVEN,  # 가까운 짝수
}

# 자원 상한. 설정 키로 공개하지 않는다.
MAX_EXPR_CHARS = 512
MAX_NODES = 128
MAX_DIGITS = 12
MAX_NUMBER_CHARS = 64            # 숫자 문자열·리터럴 길이
MAX_INT_BITS = 340               # 약 10^102. 이보다 큰 int 는 숫자로 읽지 않는다

# 연산 context. 전역 context 를 바꾸지 않고 이 사본 안에서만 계산한다.
# 0 나누기·정의되지 않은 연산·범위 초과는 예외로 받아 결과를 None 으로 둔다.
_CALC_CONTEXT = Context(
    prec=50, Emax=100, Emin=-100, rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow],
)
# 반올림(quantize) 전용 context. Emax=100 인 값에 소수 MAX_DIGITS 자리를 붙여도 정밀도가 모자라지 않게 한다.
_ROUND_CONTEXT = Context(prec=200, Emax=200, Emin=-200, traps=[InvalidOperation, Overflow])

_ALLOWED_CHARS = re.compile(r"[0-9A-Za-z_+\-*/(). \t]*")
_NAME_RE = re.compile(r"[_A-Za-z][_0-9A-Za-z]*")
_LITERAL_RE = re.compile(r"[0-9]+(?:\.[0-9]*)?|\.[0-9]+")
_NUMBER_TEXT_RE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")

_BIN_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}
_OP_NAMES = {
    ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**", ast.MatMult: "@",
    ast.LShift: "<<", ast.RShift: ">>", ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^",
    ast.Not: "not", ast.Invert: "~",
}
_NODE_NAMES = {
    ast.Call: "함수 호출", ast.Attribute: "속성 접근", ast.Compare: "비교",
    ast.BoolOp: "and/or", ast.IfExp: "조건식", ast.Subscript: "첨자",
}

_FORBIDDEN_WITH_COMPUTE = (
    "alias", "select", "attr", "collect", "const", "template", "pack", "seq",
    "default", "values", "keep", "transform", "raw",
)
COMPUTE_OPTION_KEYS = ("round", "digits")


def spec_conflicts(spec: dict) -> list[str]:
    """v2 필드 스펙에서 compute 와 함께 쓸 수 없는 키 목록(config_v2 가 부른다)."""
    return [key for key in _FORBIDDEN_WITH_COMPUTE if key in spec]


def _syntax_error(where: str, detail: str) -> ValueError:
    return ValueError(f"{where} 식 사용 불가: {detail} (쓸 수 있는 것: + - * / 괄호 숫자 필드명)")


def _parse_expression(expr: Any, where: str) -> tuple[Any, list[str]]:
    """식 문자열 → (평가용 트리, 참조 필드 이름 목록). 문법 밖이면 ValueError."""
    if not isinstance(expr, str) or not expr.strip():
        raise ValueError(f'{where} 는 식 문자열 필요 (예: "DISCOUNT_AMT * 100 / PRICE_AMT")')
    if len(expr) > MAX_EXPR_CHARS:
        raise ValueError(f"{where} 식 길이 초과: {len(expr)}자 (상한 {MAX_EXPR_CHARS}자)")
    if "{" in expr:
        raise ValueError(f"{where} 의 필드 이름은 {{{{ }}}} 없이 지정 필요 (예: PRICE_AMT * 2)")
    bad = sorted(set(_ALLOWED_CHARS.sub("", expr)))
    if bad:
        raise _syntax_error(where, f"문자 {' '.join(repr(c) for c in bad)}")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"{where} 식 문법 오류: {exc.offset or '?'}번째 글자 부근 확인 필요") from None
    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_NODES:
        raise ValueError(f"{where} 식이 너무 김: 요소 {len(nodes)}개 (상한 {MAX_NODES}개)")
    source = expr.strip()
    names: list[str] = []

    def build(node: ast.AST) -> Any:
        if isinstance(node, ast.BinOp):
            op = _BIN_OPS.get(type(node.op))
            if op is None:
                raise _syntax_error(where, f"연산자 {_OP_NAMES.get(type(node.op), type(node.op).__name__)}")
            return (op, build(node.left), build(node.right))
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub):
                return ("neg", build(node.operand))
            if isinstance(node.op, ast.UAdd):
                return build(node.operand)
            raise _syntax_error(where, f"연산자 {_OP_NAMES.get(type(node.op), type(node.op).__name__)}")
        if isinstance(node, ast.Name):
            if not _NAME_RE.fullmatch(node.id):
                raise _syntax_error(where, f"필드명 {node.id}")
            if node.id not in names:
                names.append(node.id)
            return ("var", node.id)
        if isinstance(node, ast.Constant):
            text = ast.get_source_segment(source, node) or ""
            if (type(node.value) not in (int, float) or not _LITERAL_RE.fullmatch(text)
                    or len(text) > MAX_NUMBER_CHARS):
                raise _syntax_error(where, f"값 {text or node.value!r}")
            return ("num", Decimal(text))
        raise _syntax_error(where, _NODE_NAMES.get(type(node), type(node).__name__))

    return build(tree.body), names


def _producible(cfg: dict) -> tuple[set[str], set[str], set[str]]:
    """(계산 전에 값이 있는 필드, 계산 뒤에 만들어지는 필드, 다른 방법으로 값을 만드는 출력 필드)."""
    before = (
        set(cfg.get("column_map") or {}) | set(cfg.get("key_map") or {})
        | set(cfg.get("collect_key_map") or {}) | set(cfg.get("shared_fields") or {})
        | set(cfg.get("constants") or {}) | set(cfg.get("defaults") or {})
        | set(cfg.get("front_matter_map") or {}) | set(cfg.get("select_map") or {})
        | {str(f) for f in (cfg.get("file_fields") or [])}
        # 문서형의 LLM·파이썬 산출은 값 파이프라인의 입력이므로 계산 전에 있다.
        | {str(f) for f in (cfg.get("output_fields") or [])}
    )
    llm_outputs = {
        str(f)
        for spec in (cfg.get("llm_fields") or [])
        for f in ((spec or {}).get("output_fields") or [])
    }
    after = (
        set(cfg.get("derive") or {}) | set(cfg.get("pack") or {})
        | set(cfg.get("sequence") or {}) | llm_outputs
    )
    outputs = {str(f) for f in (cfg.get("output_fields") or [])} | llm_outputs
    return {str(n) for n in before}, {str(n) for n in after}, outputs


def compile_compute(cfg: dict, *, label: str) -> dict[str, tuple]:
    """`compute` 블록을 검증해 의존 순서대로 정렬한 계획 `{목표필드: (트리, 반올림, 자릿수)}` 을 만든다.

    식 문법·상한·반올림 옵션·참조 필드·순환을 기동 시 검사한다. 매퍼·enricher 생성자와 설정 점검기가 같은 함수를 부른다.
    """
    spec = (cfg or {}).get(COMPUTE_KEY)
    if not spec:
        return {}

    before, after, outputs = _producible(cfg)
    targets = {str(t) for t in spec}
    parsed: dict[str, tuple] = {}
    deps: dict[str, set[str]] = {}
    for target, entry in spec.items():
        target = str(target)
        where = f"{label}: fields.{target}.compute"
        if target in outputs:
            raise ValueError(f"{label}: fields.{target} 는 llm·python 출력 필드와 이름이 겹침, compute 필드 이름 변경 필요")
        tree, names = _parse_expression(entry.get("expr"), where)

        mode, digits = entry.get("round"), entry.get("digits")
        if mode is None and digits is not None:
            raise ValueError(f"{label}: fields.{target}.digits 는 round 와 함께 지정 필요")
        if mode is not None and (not isinstance(mode, str) or mode not in ROUND_MODES):
            raise ValueError(
                f"{label}: fields.{target}.round 는 {list(ROUND_MODES)} 중 하나여야 함 (받은 값={mode!r})"
            )
        if digits is None:
            digits = 0
        if type(digits) is not int or not 0 <= digits <= MAX_DIGITS:
            raise ValueError(
                f"{label}: fields.{target}.digits 는 0~{MAX_DIGITS} 정수여야 함 (받은 값={digits!r})"
            )

        late = sorted(n for n in names if n in after and n not in before | targets)
        if late:
            raise ValueError(
                f"{where} 가 참조하는 {late} 는 계산 뒤에 만들어지는 필드라 사용 불가 (template·seq·pack·llm 산출)"
            )
        overwritten = sorted(n for n in names if n in after and n in before)
        if overwritten:
            raise ValueError(
                f"{where} 가 참조하는 {overwritten} 는 계산 뒤에 template·seq·pack·llm 이 값을 바꾸는 필드라 사용 불가"
            )
        unknown = sorted(n for n in names if n not in before | targets)
        if unknown:
            raise ValueError(f"{where} 가 참조하는 {unknown} 를 만드는 설정 없음")
        parsed[target] = (tree, ROUND_MODES[mode] if mode else None, digits)
        deps[target] = {n for n in names if n in targets}

    try:
        order = list(graphlib.TopologicalSorter(deps).static_order())
    except graphlib.CycleError as exc:
        cycle = " → ".join(reversed(exc.args[1]))
        raise ValueError(f"{label}: compute 순환 참조: {cycle}") from None
    return {target: parsed[target] for target in order}


def referenced_names(cfg: dict) -> set[str]:
    """compute 식이 참조하는 필드 이름(검증 없이 이름만 모은다). meta: false 의 미사용 판정에 쓴다."""
    names: set[str] = set()
    for entry in ((cfg or {}).get(COMPUTE_KEY) or {}).values():
        expr = entry.get("expr")
        if isinstance(expr, str):
            names |= set(_NAME_RE.findall(expr))
    return names


def to_decimal(value: Any) -> Decimal | None:
    """피연산자 값 → Decimal. 숫자로 읽을 수 없으면 None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        if value.bit_length() > MAX_INT_BITS:
            return None
        number = Decimal(value)
    elif isinstance(value, float):
        if not math.isfinite(value):
            return None
        number = Decimal(repr(value))
    elif isinstance(value, str):
        text = value.strip()
        if len(text) > MAX_NUMBER_CHARS or not _NUMBER_TEXT_RE.fullmatch(text):
            return None
        number = Decimal(text)
    else:
        return None
    return number if number.is_finite() else None


def _evaluate(node: tuple, fields: dict, results: dict) -> Decimal | None:
    kind = node[0]
    if kind == "num":
        return node[1]
    if kind == "var":
        name = node[1]
        return results[name] if name in results else to_decimal(fields.get(name))
    if kind == "neg":
        operand = _evaluate(node[1], fields, results)
        return None if operand is None else -operand
    left = _evaluate(node[1], fields, results)
    right = _evaluate(node[2], fields, results)
    if left is None or right is None:
        return None
    if kind == "+":
        return left + right
    if kind == "-":
        return left - right
    if kind == "*":
        return left * right
    return left / right


def to_plain_number(value: Decimal | None) -> int | float | None:
    """계산 결과 → JSON 숫자. 정수와 같으면 int(-0 은 0), 아니면 float."""
    if value is None:
        return None
    if value == value.to_integral_value():
        return int(value)
    return float(value)


def apply_compute(fields: dict, plan: dict[str, tuple] | None) -> None:
    """계획대로 계산해 결과를 fields 에 쓴다. 숫자로 읽을 수 없는 피연산자·0 나누기는 None."""
    if not plan:
        return
    results: dict[str, Decimal | None] = {}
    with localcontext(_CALC_CONTEXT):
        for target, (tree, rounding, digits) in plan.items():
            try:
                value = _evaluate(tree, fields, results)
                if value is not None:
                    value = +value  # 리터럴·입력값만으로 된 결과도 연산 context 의 범위 검사를 거친다
                    if rounding is not None:
                        value = value.quantize(
                            Decimal(1).scaleb(-digits), rounding=rounding, context=_ROUND_CONTEXT)
            except ArithmeticError:
                value = None
            results[target] = value
    for target, value in results.items():
        fields[target] = to_plain_number(value)
