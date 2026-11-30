"""계산식 필드(`fields.<이름>.compute`) — 식 평가와 기동 시 거부.

입력은 카드쇼핑 실물 `sample_files/monimo/monimo_shopping_hpp_sample.json` 의 레코드 값이다.
  - S230300858907 : price 25000, sale_price 14400, discount_amount 10600
  - SD230501620308: price 31900, sale_price 30100, discount_amount 1800
실물에 없는 경우(0 나누기·빈 값·문자열·음수 등)만 위 레코드 사본에서 해당 필드 하나를 바꿨고, 행마다 사유를 적었다.
"""
from decimal import Decimal

import pytest

from genon.preprocessor.processing.enrichment import config_v2 as cv2
from genon.preprocessor.processing.enrichment.field_compute import apply_compute, compile_compute

pytestmark = pytest.mark.unit

# custom_field_shopping_hpp.yaml 의 원천 필드 선언과 같다.
_SOURCE_FIELDS = {
    "PRICE_AMT": {"alias": ["price"]},
    "SALE_PRICE_AMT": {"alias": ["sale_price"]},
    "DISCOUNT_AMT": {"alias": ["discount_amount"]},
}
_S2303 = {"PRICE_AMT": 25000, "SALE_PRICE_AMT": 14400, "DISCOUNT_AMT": 10600}
_SD2305 = {"PRICE_AMT": 31900, "SALE_PRICE_AMT": 30100, "DISCOUNT_AMT": 1800}
_RATE = "DISCOUNT_AMT * 100 / PRICE_AMT"


def _compile(extra_fields: dict, kind: str = "records") -> dict:
    """v2 설정 → 기동과 같은 로더·컴파일러를 거친 계산 계획."""
    cfg, _ = cv2.load(
        {"schema": "v2", "source": {"kind": kind}, "fields": {**_SOURCE_FIELDS, **extra_fields}},
        label="t",
    )
    return compile_compute(cfg, label="t")


@pytest.mark.parametrize("expr, options, record, expected", [
    # 실물 값
    (_RATE, {"round": "floor"}, _S2303, 42),
    (_RATE, {}, _S2303, 42.4),                                    # round 생략: 반올림하지 않음
    ("(PRICE_AMT - SALE_PRICE_AMT) * 100 / PRICE_AMT", {"round": "half_up", "digits": 1}, _S2303, 42.4),
    ("DISCOUNT_AMT / 4000", {"round": "half_even", "digits": 1}, _S2303, 2.6),   # 2.65: half_up 이면 2.7
    (_RATE, {"round": "half_up"}, _SD2305, 6),                   # 5.64…
    ("PRICE_AMT * 0.1", {}, _S2303, 2500),                       # 리터럴은 float 를 거치지 않음
    ("-(PRICE_AMT - SALE_PRICE_AMT - DISCOUNT_AMT)", {}, _S2303, 0),   # -0 은 0
    # 이하 실물 사본에서 한 필드만 바꿈
    # rows(엑셀) 원천은 셀을 문자열로 넘긴다(xlsx_processor._cell_str)
    (_RATE, {"round": "floor"}, {**_S2303, "PRICE_AMT": "25000", "DISCOUNT_AMT": " 10600 "}, 42),
    # 앞 단계(transform 등)가 float·Decimal 을 줄 수 있다
    (_RATE, {"round": "floor"}, {**_S2303, "PRICE_AMT": 25000.0}, 42),
    (_RATE, {"round": "floor"}, {**_S2303, "DISCOUNT_AMT": Decimal("10600")}, 42),
    # 음수 할인(실물에 없음): floor 와 trunc 의 방향
    (_RATE, {"round": "floor"}, {**_S2303, "DISCOUNT_AMT": -10600}, -43),
    (_RATE, {"round": "trunc"}, {**_S2303, "DISCOUNT_AMT": -10600}, -42),
    # 정가 0·값 없음·숫자로 읽을 수 없는 값(실물에 없음)은 null
    (_RATE, {"round": "floor"}, {**_S2303, "PRICE_AMT": 0}, None),
    (_RATE, {"round": "floor"}, {**_S2303, "PRICE_AMT": None}, None),
    (_RATE, {"round": "floor"}, {**_S2303, "PRICE_AMT": "25000원"}, None),
    (_RATE, {"round": "floor"}, {**_S2303, "PRICE_AMT": True}, None),
    (_RATE, {"round": "floor"}, {**_S2303, "PRICE_AMT": float("nan")}, None),
])
def test_compute_evaluates_with_null_and_rounding_rules(expr, options, record, expected):
    plan = _compile({"R": {"compute": expr, **options}})
    fields = dict(record)
    apply_compute(fields, plan)
    assert (fields["R"], type(fields["R"])) == (expected, type(expected))


@pytest.mark.parametrize("extra, message", [
    ({"R": {"compute": "PRICE_AMT ** 2"}}, "연산자 **"),
    ({"R": {"compute": "PRICE_AMT % 2"}}, "문자 '%'"),
    ({"R": {"compute": "abs(PRICE_AMT)"}}, "함수 호출"),
    ({"R": {"compute": "1e3 * PRICE_AMT"}}, "값 '1e3'"),
    ({"R": {"compute": "{{PRICE_AMT}} * 2"}}, "{{ }} 없이"),
    ({"R": {"compute": "PRICE_AMT +"}}, "문법 오류"),
    ({"R": {"compute": 100}}, "식 문자열 필요"),
    ({"R": {"compute": "PRICE_AMT" + " + 1" * 200}}, "식 길이 초과"),
    ({"R": {"compute": "1+" * 130 + "PRICE_AMT"}}, "식이 너무 김"),
    ({"R": {"compute": "PRICE * 2"}}, "['PRICE'] 를 만드는 설정 없음"),
    # template·seq·pack·llm 산출은 계산 뒤에 만들어진다
    ({"T": {"template": "{{PRICE_AMT}}원"}, "R": {"compute": "T * 2"}}, "계산 뒤에 만들어지는"),
    ({"A": {"compute": "B + 1"}, "B": {"compute": "A - 1"}}, "순환 참조"),
    ({"R": {"compute": _RATE, "transform": "to_int"}}, "compute 와 ['transform'] 함께 사용 불가"),
    ({"R": {"compute": _RATE, "digits": 1}}, "digits 는 round 와 함께"),
    ({"R": {"compute": _RATE, "round": "ceil"}}, "round 는"),
    ({"R": {"compute": _RATE, "round": "floor", "digits": -1}}, "digits 는 0~12"),
    ({"R": {"alias": ["rate"], "round": "floor"}}, "compute 필드에만"),
])
def test_compute_misconfiguration_fails_at_startup(extra, message):
    with pytest.raises(ValueError) as exc_info:
        _compile(extra)
    assert message in str(exc_info.value)
