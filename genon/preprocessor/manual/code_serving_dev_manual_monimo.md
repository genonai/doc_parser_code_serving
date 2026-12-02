# 모니모 전처리기 (파싱, 청킹) 개발 매뉴얼

## 목차

- [0. 시작하기](#0-시작하기)
  - [0.1 화면 구성](#01-화면-구성) · [0.2 문서 유형 추가 작업 순서](#02-문서-유형-추가-작업-순서)
- [1. 파싱 단계: 문서 유형 추가](#1-파싱-단계-문서-유형-추가)
  - [1.1 입력 형태에 맞는 yaml 템플릿 선택](#11-입력-형태에-맞는-yaml-템플릿-선택) · [1.2 입력 형태별 예시](#12-입력-형태별-예시) · [1.3 자주 사용하는 설정](#13-자주-사용하는-설정)
  - [1.4 문서 유형(doc_type) 등록](#14-문서-유형doc_type-등록) · [1.5 processor.py 수정이 필요한 경우](#15-processorpy-수정이-필요한-경우) · [1.6 파싱 옵션 (config.yaml)](#16-파싱-옵션-configyaml)
- [2. 청킹 단계: 확인 사항](#2-청킹-단계-확인-사항)
  - [2.1 청킹 단계 수정이 필요한 경우](#21-청킹-단계-수정이-필요한-경우) · [2.2 문서 유형별 검증 설정](#22-문서-유형별-검증-설정) · [2.3 processor.py 수정이 필요한 경우](#23-processorpy-수정이-필요한-경우) · [2.4 청킹 옵션 (config.yaml)](#24-청킹-옵션-configyaml)
- [3. 문제 해결](#3-문제-해결)
- 부록: [A. custom_fields 설정 레퍼런스](#부록-a-custom_fields-설정-레퍼런스) · [B. processor.py 확장 지점](#부록-b-processorpy-확장-지점) · [C. 결과 형식과 오류](#부록-c-결과-형식과-오류) · [D. 파싱 옵션 상세 (config.yaml)](#부록-d-파싱-옵션-상세-configyaml) · [E. 청킹 옵션 상세 (config.yaml)](#부록-e-청킹-옵션-상세-configyaml)

---

## 0. 시작하기

### 0.1 화면 구성

문서는 파싱 단계(parse activity)에서 원본 파일을 읽어 필드를 추출하고, 청킹 단계(chunk activity)에서 청크로 나뉜 뒤 embedding·적재됩니다.

```
원본 파일 ──파싱 단계(parse)──▶ 파싱 결과 JSON ──청킹 단계(chunk)──▶ chunk 목록 ──▶ embedding·적재
```

설정·코드 편집과 저장·push, activity 추가·복제·삭제, doc_type 추가, 단건 실행은 모두 전처리기 스튜디오에서 하며 화면 사용 방법은 전처리기 스튜디오 사용 설명서를 확인하세요. 이 문서는 파싱과 청킹에 관련된 파일을 수정하는 방법을 다룹니다.

단계마다 편집할 수 있는 항목은 세 가지입니다.


| 편집 항목             | 파싱 단계                          | 청킹 단계           | 하는 일                                     |
| ----------------- | ------------------------------ | --------------- | ---------------------------------------- |
| ① yaml 편집         | `custom_field_<doc_type>.yaml` | 없음              | 문서 유형별 필드 추출과 청크 본문 구성 규칙                |
| ② processor.py 편집 | `processor.py`                 | `processor.py`  | 입력 구조 변환, doc\_type 별 옵션, 청크 수정          |
| ③ 옵션(config.yaml) | 스튜디오의 옵션 화면                | 스튜디오의 옵션 화면 | 단계 공통 옵션과 doc\_type 등록(파싱), 청크 크기·검증(청킹) |


### 0.2 문서 유형 추가 작업 순서

새 문서 유형은 아래 순서로 추가합니다. 앞 단계에서 해결되면 다음 단계로 넘어가지 않습니다. 고객이 직접 수정하는 범위는 1·2단계입니다.


| 단계  | 수정 대상                                            | 이 단계에서 처리하는 것                                       | 다음 단계로 넘어가는 기준                                        |
| --- | ------------------------------------------------ | --------------------------------------------------- | ----------------------------------------------------- |
| 1   | `custom_field_<doc_type>.yaml` 작성 + 등록           | 컬럼·키 이름으로 값 매핑, 값 표기 통일, 날짜 변환, 본문 구성, LLM 으로 필드 생성 | 원하는 값이 컬럼·키·CSS selector로 바로 잡히지 않고 본문 속 규칙으로 찾아야 할 때 |
| 2   | `processor.py`(훅 메소드·`CONFIG_BY_DOC_TYPE`·값 변환기) | 입력 구조 변환, doc\_type 별 옵션, 사이트 전용 값 변환, 청크 수정        | 훅으로도 처리할 수 없을 때(새 입력 형식, 처리 순서 변경 등)                  |
| 3   | 담당자 요청                                           | 훅 추가 또는 전처리기 처리 코드 수정                              | —                                                     |


---

## 1. 파싱 단계: 문서 유형 추가

### 1.1 입력 형태에 맞는 yaml 템플릿 선택

원본의 구조에 따라 yaml 템플릿을 선택합니다. yaml 템플릿에는 필드 추출 규칙을 작성하는 방법이 주석으로 들어 있습니다. 아래 6가지 형태 중 하나를 선택합니다.


| 입력 형태                             | `yaml template` | 문서 유형(doc\_type)                                                                         | 예시                                |
| --------------------------------- | --------------- | ---------------------------------------------------------------------------------------- | --------------------------------- |
| 엑셀, csv 한 행 = 한 건                 | `rows`          | 메뉴(모니모) `menu_ifp`, 금융용어사전(모니모) `term_ifp`                                                                     | [예시 A](#예시-a-엑셀-행-term_ifp)           |
| JSON 배열의 요소 하나 = 한 건              | `records`       | FAQ(모니모) `faq_ifp`, 고객센터(생명) `cs_slf`, 고객센터(증권) `cs_sss`, 고객센터(카드) `cs_hpp`, 이벤트(모니모) `event_ifp`, 뮤직(모니모) `music_ifp`, 쇼핑(카드) `shop_hpp`(JSONL) | [예시 B](#예시-b-json-레코드-배열-cs_slf) |
| 구분자로 항목을 구분한 텍스트 한 줄 = 한 건        | `records`       | 고객센터(화재) `cs_ssf`, AI차트뷰(증권) `chartview_sss`                                                 | [예시 C](#예시-c-구분자-텍스트-cs_ssf)     |
| 비정형 JSON (항목구조의 일관성이 없음)          | `sections`      | 상품설명(카드) `product_hpp`                                                                 | [예시 D](#예시-d-중첩-json-product_hpp)     |
| 마크다운 문서 + front matter            | `document`      | 상품설명(생명) `product_slf`, 상품설명(화재) `product_ssf`                                           | [예시 E](#예시-e-마크다운-문서-product_slf)     |
| 값 위치를 CSS selector로 지정할 수 있는 HTML | `html`          | 관심소식(모니모) `news_ifp`                                                                       | [예시 F](#예시-f-json-안의-html-news_ifp)   |


`rows`·`records`는 기본적으로 한 건이 청크 하나가 되고, `sections`는 섹션마다 청크가 하나씩 만들어집니다. `document`·`html`은 문서 구조에 따라 여러 청크로 나뉩니다. `sections`·`document`·`html`에서 추출한 값은 그 문서의 모든 청크에 실립니다.



아래 표는 yaml 에 작성하는 주요 블록입니다. 블록별 키의 설명과 예제는 [부록 A.2](#a2-키별-설명과-예제)에 있습니다.


| 블록        | 하는 일                                                                                    |
| --------- | --------------------------------------------------------------------------------------- |
| `source`  | 입력 구조(`kind`), 레코드 배열 위치(`records_at`), 섹션(`sections`·`ignore_keys`), 포맷 전처리(`pre`)     |
| `fields`  | 필드마다 값을 얻는 방법(`alias`·`select`·`const`·`default`)과 후처리(`values`·`transform`·`template`) |
| `require` | 이 필드가 비면 그 건을 건너뜁니다(rows·records). sections 는 문서 전체가 실패합니다                              |
| `body`    | 청크 본문 구성(`fields`·`labels`), 긴 본문 분할(`split`), 청크마다 반복할 값(`repeat`)·첫 청크에만 넣을 값(`once`) |
| `llm`     | 원본에 없는 필드를 LLM 으로 만듭니다(`out` 출력 필드, `in` 입력 필드)                                         |


### 1.2 입력 형태별 예시

아래 예시는 모니모 실제 설정 파일에서 작성 방식을 이해하는 데 필요한 핵심 부분만 옮긴 것입니다.

#### 예시 A. 엑셀 행 (term_ifp)

입력(엑셀 시트, 첫 행이 헤더):

```
ID       | 회사명 | 용어(국문)      | 정의·설명                       | 최종수정일
SLF_0001 | 생명   |  해지  환급금   | 보험계약을 중도에 해지할 때…   | 2026-06-01
```

```yaml
schema: v2
source:
  kind: rows
fields:
  BIZ_ID: {alias: [ID, 아이디], default: null}
  GROUP_C:
    alias: [회사명, 회사]
    values: {SLF: [삼성생명, 생명], HPP: [삼성카드, 카드]}
  TERM: {alias: [용어(국문), 용어]}
  TERM_NORM: {alias: [용어(국문), 용어], transform: normalize}
  DEFINITION: {alias: [정의·설명, 설명]}
  SRC_LAST_MOD_DT: {alias: [최종수정일], transform: date_int}
require:
  fields: [TERM, DEFINITION]
body:
  fields: [TERM, DEFINITION]
  labels: {TERM: 용어, DEFINITION: 설명}
```

결과: 행 하나가 청크 하나가 되고, 본문은 `용어: 해지  환급금` / `설명: 보험계약을 중도에…` 두 줄입니다. 메타데이터는 `TERM_NORM="해지 환급금"`, `GROUP_C=SLF`, `SRC_LAST_MOD_DT=20260601`, `BIZ_ID=SLF_0001`입니다.

#### 예시 B. JSON 레코드 배열 (cs_slf)

입력:

```json
{"faq_list": [{"faqId": "LIFE-CS-01", "category1": "보험",
               "question": "보험금 청구는 어떻게 하나요?", "answer": "1) 청구서를…"}]}
```

```yaml
schema: v2
source:
  kind: records
  records_at: faq_list
fields:
  BIZ_ID: {alias: [faqId]}
  GROUP_C: {const: SLF}
  CS_CTGR_L1: {alias: [category1]}
  CUSTOM_TITLE: {alias: [question], transform: to_text}
  CONTENT: {alias: [answer], transform: to_text}
  SRC_LAST_MOD_DT: {alias: [게시일자], default: null, transform: date_int}
require:
  fields: [CUSTOM_TITLE]
body:
  fields: [CS_CTGR_L1, CUSTOM_TITLE, CONTENT]
  labels: {CS_CTGR_L1: 문의유형, CUSTOM_TITLE: 제목, CONTENT: 내용}
  split: true
  repeat: [CS_CTGR_L1, CUSTOM_TITLE]
```

결과: 레코드 하나가 청크 하나가 되고, 본문은 `문의유형: 보험` / `제목: 보험금 청구는…` / `내용: 1) 청구서를…`입니다. 날짜 값이 없으면 `SRC_LAST_MOD_DT=0`입니다. 답변이 길면 여러 청크로 나뉘고, 나뉜 청크마다 문의유형·제목 줄이 반복됩니다.

#### 예시 C. 구분자 텍스트 (cs_ssf)

입력(`.dtms`, 한 줄이 한 건이며 `|@|`로 칸을 나눔):

```
자동차|@|담보|@||@|[보상콜] 휴대품과 소지품…|@|"<style>…<table>…"
```

```yaml
schema: v2
source:
  kind: records
  pre:
    delimited:
      separator: "|@|"
      columns: [대분류, 중분류, 소분류, 제목, 내용]
fields:
  BIZ_ID:
    template: "{{CS_CTGR_L1}}|{{CUSTOM_TITLE}}|{{CONTENT}}"
    transform: {name: hash, prefix: SSF_CS_, length: 16}
  GROUP_C: {const: SSF}
  CS_CTGR_L1: {alias: [대분류]}
  CUSTOM_TITLE: {alias: [제목], transform: to_text}
  CONTENT: {alias: [내용], transform: to_text}
body:
  fields: [CS_CTGR_L1, CUSTOM_TITLE, CONTENT]
  labels: {CS_CTGR_L1: 문의유형, CUSTOM_TITLE: 제목, CONTENT: 내용}
  split: true
  repeat: [CS_CTGR_L1, CUSTOM_TITLE]
```

결과: `BIZ_ID=SSF_CS_…`(16자리 hash)가 만들어지고, 내용 칸의 HTML 표는 `to_text`로 마크다운 표가 됩니다.

#### 예시 D. 중첩 JSON (product_hpp)

입력(파일 하나가 카드 상품 하나):

```json
{"wcmsId": "1202631", "code": "AAP1344", "cardTitle": "새마을금고 삼성카드 7",
 "benefit": ["새마을금고 현금카드 기능", …], "bubble": [{"title": "0.5%~3% 빅포인트 적립", …}], "htmlList": […]}
```

```yaml
schema: v2
source:
  kind: sections
  sections: {benefit: 주요 혜택, bubble: 혜택 상세, htmlList: 상품 문서}
  ignore_keys: [mpo, '*Img*', '*Lottie*', fontColor, bgColor]
fields:
  BIZ_ID: {alias: [wcmsId, id]}
  PRODUCT_C: {alias: [code, productCode]}
  PRODUCT_NM: {alias: [cardTitle, productName]}
  GROUP_C: {const: HPP}
require:
  fields: [PRODUCT_NM]
body:
  fields: [PRODUCT_C, PRODUCT_NM]
  labels: {PRODUCT_C: 상품코드, PRODUCT_NM: 상품명}
```

`mpo`는 다른 카드(추천 상품)의 정보이므로 `ignore_keys`로 제외합니다. 제외하지 않으면 추천 상품 정보도 이 상품의 `BIZ_ID`가 붙은 청크로 만들어집니다.

결과: 섹션마다 요소가 하나씩(위 샘플 기준 8건) 만들어지고, 각 본문은 `[혜택 상세] 0.5%~3% 빅포인트 적립` / `상품코드: AAP1344` / `상품명: 새마을금고 삼성카드 7` / 섹션 내용 순서입니다. `sections`에 적지 않은 나머지 키(예: `cardSlogan`)는 `개요` 섹션으로 모이고, 모든 요소에 `BIZ_ID=1202631`, `GROUP_C=HPP`가 실립니다.

#### 예시 E. 마크다운 문서 (product_slf)

입력:

```markdown
---
title: "삼성 s교통상해보험(2501)(무배당) 상품요약서"
created_at: "2026-01-12"
---
# 삼성 s교통상해보험(2501)(무배당) 상품요약서 …
```

```yaml
schema: v2
source:
  kind: document
  pre:
    markdown:
      front_matter: {exclude_text_fields: ['*'], on_missing: warn}
fields:
  BIZ_ID:
    alias: [$file]
    transform: {name: hash, prefix: SLF_PROD_, length: 16}
  PRODUCT_NM:
    alias: [title]
    transform: [{name: regex_sub, pattern: '\s*상품요약서$', repl: ''}]
  created_date: {alias: [created_at], transform: date_int}
  GROUP_C: {const: SLF}
body:
  once: [created_date]
  labels: {created_date: 출시일}
```

결과: 모든 청크(샘플 기준 7건)에 `PRODUCT_NM="삼성 s교통상해보험(2501)(무배당)"`, `created_date=20260112`, `BIZ_ID=SLF_PROD_…`(16자리 hash)가 실립니다. `출시일: 20260112` 줄은 첫 청크의 `HEADER:` 줄 바로 다음에만 들어가고, front matter 는 본문에서 빠집니다.

#### 예시 F. JSON 안의 HTML (news_ifp)

입력(파일명 `TD00008415_d_5199.html.json`, `content` 키에 HTML):

```
{"content": "<div class=\"newsletter-article-wrap\" newsletter-title=\"이슈산책\">…
             <p class=\"new-banner-headline\">계산대 없는 무인가게, …</p>…"}
```

```yaml
schema: v2
source:
  kind: html
  pre:
    json: {body_from: [content], format: auto, on_missing: skip}
fields:
  BIZ_ID:
    alias: [$file]
    transform: {name: regex_extract, pattern: '^(TD\d+)'}
  GROUP_C: {default: IFP}
  CUSTOM_TITLE: {select: .new-banner-headline}
  CATEGORY: {select: .newsletter-article-wrap, attr: newsletter-title}
  SUMMARY: {select: .article-summary-box}
body:
  once: [CATEGORY, CUSTOM_TITLE]
  labels: {CATEGORY: 카테고리, CUSTOM_TITLE: 제목}
```

결과: 샘플은 청크 2건이 되고, 첫 청크만 `카테고리: 이슈산책` / `제목: 계산대 없는 무인가게, 누가 열고 누가 찾을까요?`로 시작합니다. 모든 청크에 `BIZ_ID=TD00008415`, `CATEGORY=이슈산책`, `GROUP_C=IFP`가 실립니다.

### 1.3 자주 사용하는 설정

**1. 컬럼·키 이름이 원본마다 다를 때** — `alias`에 원본에서 쓰는 이름을 모두 적습니다.

```yaml
  DEFINITION: {alias: [정의·설명, 정의 설명, 설명, 정의]}
```

**2. 날짜를 `YYYYMMDD` 정수로** — `date_int`를 씁니다. "진행중"처럼 날짜로 변환할 수 없을 때 사용할 값은 `on_error`로 정합니다.

```yaml
  SRC_LAST_MOD_DT: {alias: [최종수정일], transform: date_int}       # "2026-06-01" -> 20260601
  VALID_TO: {alias: [종료일], transform: {name: date_int, on_error: 99991231}}
```

**3. 회사명·코드 표기 통일과 고정값** — `values`는 여러 표기를 표준 코드로 바꿉니다. 목록에 없는 값은 바꾸지 않고 그대로 적재하며 경고만 남깁니다. `const`는 원천 값과 관계없이 고정값을 넣을 때 사용합니다.

```yaml
  GROUP_C:
    alias: [mnmFncoCd, 회사명]
    values: {IFP: [0, "00", 모니모], SLF: [2, "02", 삼성생명, 생명]}
  SALE_STATUS: {const: SALE}
```

**4. 원본에 ID 가 없을 때** — 여러 필드를 `template`으로 이어 `hash`를 만들거나 파일명(`$file`)에서 뽑습니다.

```yaml
  BIZ_ID:
    template: "{{CS_CTGR_L1}}|{{CUSTOM_TITLE}}|{{CONTENT}}"
    transform: {name: hash, prefix: SSF_CS_, length: 16}
  # 파일명에서 뽑기: alias: [$file] + transform: {name: regex_extract, pattern: '^(TD\d+)'}
```

**5. 여러 필드를 본문으로 합치고 긴 본문 나누기** — `body.fields` 순서대로 `항목명: 값` 줄을 만들고, `split: true`면 긴 본문을 나누며 `repeat` 필드를 나뉜 청크마다 반복합니다.

```yaml
body:
  fields: [CS_CTGR_L1, CUSTOM_TITLE, CONTENT]
  labels: {CS_CTGR_L1: 문의유형, CUSTOM_TITLE: 제목, CONTENT: 내용}
  split: true
  repeat: [CS_CTGR_L1, CUSTOM_TITLE]
```

원본에 없는 필드를 LLM 으로 만들 때는 `llm` 블록을 사용합니다(예: 상품설명(카드) `product_hpp` 의 연회비 `FEE`). 작성법은 [부록 A.2](#llm--llm-으로-필드-만들기)를 확인하세요.

### 1.4 문서 유형(doc_type) 등록

스튜디오에서 문서 유형을 추가하면 규칙 파일 최상위(`schema: v2` 줄 아래)에 `doc_type: <이름>` 줄이 들어갑니다. 이 줄은 수정하지 않습니다.

```yaml
# activities/parse/custom_field_event_ifp.yaml
schema: v2
doc_type: event_ifp                           # 요청의 doc_type 이 이 값과 같을 때 적용(대소문자 무시)
source:
  kind: records
```

### 1.5 processor.py 수정이 필요한 경우

yaml 로 처리할 수 없을 때 파싱 단계의 `processor.py`를 수정합니다. 자주 쓰는 위치는 아래와 같고, 상황별 완성 예제는 [부록 B.8](#b8-사용-예제)에 있습니다.


| 상황                                     | 수정 위치                                  | 예제                                                                 |
| -------------------------------------- | -------------------------------------- | ------------------------------------------------------------------ |
| 원본 구조가 yaml 이 기대하는 구조와 다름              | `edit_input` 훅                         | [예제 1](#예제-1-관계사별로-한-단계-더-중첩된-이벤트-목록-event_ifp)·[예제 2](#예제-2-목록과-상세가-나뉜-이벤트-결합-event_ifp) 중첩·목록과 상세 결합, [예제 4](#예제-4-앞뒤에-문자열이-붙은-json-읽기-cs_slf) JSON 앞뒤 문자열, [예제 5](#예제-5-엑셀-한-셀에-든-여러-용어를-행으로-나누기-term) 엑셀 행 나누기 |
| 원천이 오류 응답을 보냈는데 0건으로 성공함               | `edit_input` 훅에서 예외 발생                  | [예제 3](#예제-3-원천-오류-응답을-재시도-없는-오류로-중단-event_ifp)                    |
| 기본 변환기(`transform`)에 없는 값 변환이 필요함       | 파일 최상위의 `tb.register_transform(...)` | [예제 6](#예제-6-사이트-전용-값-변환기-등록-event_ifp) 기간 문자열 → 날짜 2개                 |
| 특정 doc\_type 에서만 공통 옵션을 바꿈              | `CONFIG_BY_DOC_TYPE`                   | [예제 7](#예제-7-doc_type-별-옵션-config_by_doc_type)                       |
| doc\_type 이 아닌 조건(파일 크기 등)으로 옵션을 바꿈      | `config_by_condition(job)`             | [예제 8](#예제-8-조건부-옵션-config_by_condition)                            |
| LLM 호출 전에 문서의 일부(표 등)를 제외함              | `edit_document(job, doc)` 훅            | [예제 9](#예제-9-llm-호출-전에-특정-섹션의-표-제외-product_slf--product_ssf)          |
| 문서의 모든 청크에 같은 값을 추가함                   | `edit_output` 훅 + `tb.set_chunk_metadata` | [예제 10](#예제-10-모든-청크에-공통-값-추가-edit_output)                        |
| LLM 응답 형식이 기본 해석(JSON 객체)과 다름          | 규칙 파일 `llm` 의 `parser: {type: python}` | [예제 14](#예제-14-llm-응답-파서-product_hpp)                              |


훅을 쓸 때는 다음을 지킵니다.

- 훅은 모든 문서에 호출됩니다. 첫 줄에서 `doc_type`(필요하면 `ext`)으로 대상을 제한하고, 대상이 아니면 받은 값을 그대로 반환합니다.
- 설정(`filter`, `keep`, `source.merge_rows`, `source.ignore_keys` 등)으로 되는 일은 훅으로 다시 구현하지 않습니다.

processor.py 로 할 수 없는 새 입력 형식의 파서 추가, 처리 순서 변경, 전처리기 처리 코드의 동작 변경은 담당자에게 요청합니다([0.2](#02-문서-유형-추가-작업-순서)의 3단계). 훅 전체 목록과 시그니처, 반환 규칙은 [부록 B](#부록-b-processorpy-확장-지점)에 있습니다.

### 1.6 파싱 옵션 (config.yaml)

`activities/parse/config.yaml`의 주요 옵션입니다. 스튜디오의 옵션 화면에서 수정합니다. 비고에 "재적재"로 표시한 옵션은 바꾸면 파싱 결과나 청크 본문이 바뀌므로 이미 적재한 문서를 다시 적재해야 합니다. 설정 값은 처리기가 준비될 때 읽습니다. 스튜디오 단건 실행은 실행할 때마다 새로 읽지만, 적재 workflow 의 워커는 배포되어 다시 시작한 뒤의 요청부터 바뀐 값을 씁니다.

옵션별 상세 설명과 예시는 [부록 D](#부록-d-파싱-옵션-상세-configyaml)에 있습니다.

| 옵션                                                           | 설명                                                            | 모니모 값                                  | 비고                                                                                    |
| ------------------------------------------------------------ | ------------------------------------------------------------- | -------------------------------------- | ------------------------------------------------------------------------------------- |
| `common.log_level`                                         | 로그 상세도. `5`=DEBUG \~ `1`=CRITICAL, `0`=끄기                     | `4`                                    | 로그 양만 바뀌고 결과는 같습니다. 디버깅 시에만 `5`로 올립니다                                                  |
| `validation.checks.unknown_doc_type`                         | 규칙 파일이 등록되지 않은 doc\_type 요청을 처리하는 방식(`report`·`fail`)                  | `fail`                                 | `report`이면 실패하지 않고 일반 문서로 파싱되어, JSON·구분자 원본이 레코드로 나뉘지 않고 원본 전체가 한 덩어리로 적재됩니다. 요청에 doc\_type 이 없으면 이 검사를 하지 않습니다. `fail`을 유지합니다 |
| `validation.checks.llm_call_failure`                         | LLM·VLM 호출(표 설명, 규칙 파일의 `llm` 필드 등)이 실패했을 때 처리하는 방식(`report`·`fail`)  | `fail`                                 | `fail`은 첫 실패에서 문서 처리를 중단하며, 재시도 대상 오류라 적재 workflow 가 다시 시도합니다. `report`이면 그 결과 없이 성공합니다. 빈 응답이나 모델이 낸 JSON 이 깨진 경우는 `fail`이어도 그 결과 없이 성공합니다 |
| `validation.checks.extension_mismatch`                       | 확장자와 실제 형식이 다른 파일의 처리 방식(`disabled`·`report`·`fail`, `PARSE_D014`)        | `fail`                                 | `disabled`·`report`면 그런 파일이 엉뚱한 본문으로 적재되거나 재시도 대상 오류로 같은 실패를 반복합니다. `fail`을 유지합니다 |
| `validation.checks.broken_table`                             | 표 HTML 이 깨진 파일의 처리 방식(`disabled`·`report`·`fail`, `PARSE_D015`)              | `fail`                                 | `disabled`·`report`면 깨진 표가 칸이 붙은 채 적재됩니다. `fail`을 유지합니다                                   |
| `formats.extension_aliases`                                  | 비표준 확장자를 다른 형식으로 처리. 왼쪽=실제 확장자, 오른쪽=처리할 형식의 확장자                  | `.parsed`→`.md`, `.dtms`→`.json`       | 별칭이 없는 확장자는 실패하지 않고 제목·표 구분 없는 원문 한 덩어리로 파싱됩니다. 새 확장자의 원본이 들어오면 추가합니다. 재적재(그 확장자의 문서) |
| `enrichment`의 `table_text_description.enable`                | LLM 으로 텍스트 표마다 검색용 설명(`[표 검색 설명]` 블록)을 추가할지                       | `true`                                 | 끄면 표 설명 블록과 LLM 호출이 빠지고, 청크 길이가 달라져 청크 경계와 개수가 바뀔 수 있습니다. 요청 `params.table_text_desc`가 우선합니다. 재적재 |
| `table_text_description.model_preset`                        | 표 설명에 쓸 모델 접속 정보의 이름(`model_presets.yaml`의 항목 이름)                | `default`                              | 바꾸면 설명 문장이 달라집니다. 없는 이름은 기동 실패입니다. 모델 연결은 [부록 A.6](#a6-모델-서빙-연결-설정)을 봅니다. 재적재          |
| `table_text_description.model_context_tokens` · `max_tokens` | 모델이 한 번에 받는 전체 길이(입력+응답)와 호출 1회의 응답 길이 상한(token)               | `40000` · `4000`                       | 호출 1회에 담는 표 개수는 `max_tokens`와 아래 `rag` 값이 정하고, `model_context_tokens`는 표가 아주 클 때만 영향을 줍니다. 모델이 변경되면 그 모델의 한도에 맞추고, `max_tokens`는 서빙의 출력 상한 이하로 설정합니다 |
| `table_text_description.prompt_template_file`                | 표 설명 프롬프트 파일(이 폴더 기준)                                         | `prompt_table_text_description_rag.md` | 값을 비우면 표 설명을 건너뜁니다. 재적재                                                               |
| `table_text_description.rag.retrieval_context_max_chars`     | 표 설명 본문의 최대 글자 수                                              | `200`                                  | 값을 늘리면 설명이 길어지고, 표가 많은 문서는 LLM 호출 수가 늘어납니다. 재적재                                        |
| `table_text_description.rag.key_fact_limit` · `key_fact_max_chars` | `핵심 사실:` 줄에 넣는 사실의 최대 개수와 1개의 최대 글자 수                     | `2` · `120`                            | 위와 같습니다. 재적재                                                                          |
| `table_text_description.rag.search_terms`                    | `검색어:` 줄에 넣는 검색어의 최대 개수                                       | 적지 않음                                  | 적지 않으면 LLM 에 검색어를 최대 8개 요구하지만 청크에는 싣지 않습니다. `0`을 적으면 요구하지 않아 호출 1회에 담는 표가 늘어납니다. `1` 이상이면 `검색어:` 줄로 청크에 싣습니다(재적재) |
| `layout.layout_model_type`                                   | 페이지 구조를 찾는 모델                                                 | `genos_layout`                         | PDF 와 PDF 로 바꿔 파싱하는 형식(HWP·DOCX·PPT·이미지)에만 쓰입니다. 현재 모니모 원천(JSON·마크다운·HTML·엑셀·텍스트)에는 영향이 없습니다 |
| `layout.genos_layout.*`                                      | layout 서버 호출 옵션(`model_preset`·`page_batch_size`·`timeout` 등) | `layout` · `128` · `3600` 등            | `page_batch_size`를 늘리면 빨라지지만 서버 부하가 커집니다. 페이지가 시간 초과로 구조만 받으면 `timeout`을 늘립니다         |
| `output.format`                                              | 파싱 결과 형식                                                      | `docling`                              | 청킹 단계 입력용이므로 바꾸지 않습니다. 바꾸면 product\_slf·product\_ssf 규칙 파일을 쓸 수 없어 기동 실패입니다          |
| `output.table_format`                                        | 레코드 단위 문서(cs\_ssf·event\_ifp·product\_hpp 등)의 표를 글로 쓰는 형식(`html`·`markdown`·`auto`) | `markdown`                             | 청킹 config.yaml 의 같은 키와 같은 값으로 둡니다. 바꾸면 표가 든 레코드의 hash `BIZ_ID`(예: cs\_ssf)가 바뀝니다. 모르는 값은 경고 후 `html`로 동작합니다. 재적재 |


- 검사와 오류 처리 방식은 파일 맨 위의 `validation.checks` 한곳에 모여 있습니다. 값은 `disabled`(검사 안 함)·`report`(로그에 기록하고 계속)·`fail`(문서 처리 중단) 중 하나이며, 키를 지우면 각 검사의 기본값(`unknown_doc_type`·`llm_call_failure`는 `report`, 나머지는 `disabled`)으로 동작합니다. 허용하지 않는 값이나 모르는 검사 이름은 기동 실패입니다.
- 예전 위치의 키(`defaults.unknown_doc_type`·`defaults.llm_call_failure`·`formats.verify_extension`·`formats.verify_table_markup`)가 남아 있으면 기동이 실패하고, 오류 메시지에 옮길 위치와 값이 나옵니다. 예전 값은 `warn`→`report`, `true`→`fail`, `false`→`disabled`로 바꿔 옮깁니다.
- `formats.xlsx`·`formats.ppt`·`ocr`과 표 설명의 `concurrency`·`timeout`·`skip` 등은 config.yaml 에 주석으로만 있으며 코드 기본값으로 동작합니다. 변경할 때는 그 주석을 풀고 값을 수정합니다. `pdf_output`, `guardrail`, 표 설명 밖의 `enrichment` 항목 등은 주석으로도 없으므로 추가하기 전에 담당자에게 확인합니다([부록 D.6](#d6-주석으로만-있거나-파일에-없는-옵션)).
- 일부 값은 요청마다 activity 인자의 `params`로 바꿀 수 있으며 config.yaml 보다 우선합니다(예: `{"table_text_desc": 0}`은 그 요청만 표 설명을 끔). 쓸 수 있는 키는 [부록 A.5](#a5-요청-params)에 있습니다.
- 프롬프트는 `activities/parse/prompt_*.md` 파일에 있고 config.yaml 의 `prompt_template_file`이 파일명으로 부릅니다. 적은 파일이 없거나 비어 있으면 기동이 실패합니다.
- 켜고 끄는 값은 따옴표 없이 `true`·`false`로 적습니다. `"false"`처럼 따옴표로 감싸면 글자로 읽혀 켜진 채 동작합니다.

#### 자주 하는 변경

**1. 표 설명 LLM 비용·처리 시간을 줄일 때**

1. 먼저 `rag.search_terms: 0`을 적습니다. 청크 본문은 그대로이고, 쓰이지 않는 검색어를 LLM 이 만들지 않게 되며 호출 1회에 담는 표가 3개에서 4개로 늘어납니다. 재적재는 필요 없습니다.
2. 더 줄이려면 `rag.key_fact_limit`을 `1`로 낮춥니다. 호출 수는 줄지만 `핵심 사실:` 줄이 짧아져 이미 적재한 문서와 새 문서의 청크 모양이 달라집니다. 검색 품질을 확인한 뒤 적용합니다.
3. 특정 문서 유형만 끄려면 그 규칙 파일 최상위에 `table_text_description: {enable: false}`를 적습니다([부록 A.2](#table_text_description--이-문서-유형의-표-설명-설정)). 다른 문서 유형은 그대로입니다.
4. 요청 한 건만 끄려면 `params`에 `{"table_text_desc": 0}`을 보냅니다.

**2. 새 확장자의 원본이 들어올 때**

1. 실제 내용이 어떤 형식인지 확인합니다(마크다운이면 `.md`, JSON 이면 `.json`).
2. `formats.extension_aliases`에 `".새확장자": ".md"`처럼 한 줄 추가합니다.
3. 스튜디오에서 그 파일을 단건 실행해 로그에 `확장자=.새확장자 → .md(확장자 별칭)`이 나오고 본문 요소가 여러 개로 나뉘는지 확인합니다. 별칭이 없어도 실패하지 않고 원문 한 덩어리로 성공하므로, 결과의 요소 개수로 확인해야 합니다.
4. 구분자 텍스트처럼 규칙 파일의 `source.pre.delimited`가 읽는 원본은 별칭 없이도 읽힙니다.

**3. `PARSE_D014`(확장자와 실제 형식 불일치)나 `PARSE_D015`(표 HTML 구조 손상)로 실패할 때**

1. 원천 시스템에 파일 확장자나 표 HTML 수정을 요청합니다. 두 오류 모두 재시도해도 같은 결과입니다.
2. 원천을 고칠 수 없고 그 확장자의 실제 형식이 일정하면, `extension_mismatch`를 낮추지 말고 `extension_aliases`로 실제 형식을 지정합니다. 별칭이 적용된 파일은 검사하지 않습니다.
3. `extension_mismatch`·`broken_table`을 `report`나 `disabled`로 바꾸면 그 파일만이 아니라 모든 파일이 중단 없이 적재됩니다. 그동안 적재된 문서에는 칸이 붙은 표나 JSON 조각이 섞여 있을 수 있습니다. 어떤 파일이 걸리는지 먼저 보려면 `disabled`보다 `report`를 써서 로그에 남깁니다.

**4. LLM 서버 장애로 문서가 계속 실패할 때**

1. `llm_call_failure`는 `fail`로 둡니다. 실패한 문서는 재시도 대상이라 서버가 복구되면 다시 처리됩니다.
2. 장애가 길어 표 설명 없이라도 적재해야 하면 그 요청의 `params`에 `{"table_text_desc": 0}`을 보냅니다. 설정 파일을 바꾸지 않으므로 장애가 끝난 뒤 되돌릴 것이 없습니다. 표 설명 없이 적재한 문서는 장애가 끝난 뒤 다시 적재해야 설명이 붙습니다.
3. 규칙 파일에 `llm` 필드가 있는 문서 유형(예: product\_hpp)은 표 설명을 꺼도 그 필드의 LLM 호출이 남습니다.

**5. 표 형식을 html 로 바꿀 때**

1. 파싱 config.yaml 과 청킹 config.yaml 의 `output.table_format`을 함께 바꿉니다. 한쪽만 바꾸면 레코드 단위 문서와 문서 단위 문서의 표 모양이 달라집니다.
2. cs\_ssf 는 표가 든 레코드의 `BIZ_ID`가 바뀌므로 전체를 다시 적재합니다. 이전 `BIZ_ID`의 행을 정리하는 방법은 담당자에게 확인합니다.

---

## 2. 청킹 단계: 확인 사항

### 2.1 청킹 단계 수정이 필요한 경우

대부분은 청킹 단계를 수정하지 않아도 됩니다. 본문 구성(`body`)처럼 유형별 청크 동작은 파싱 단계의 custom_field yaml 에 적고, 그 결과가 청킹 단계로 넘어오기 때문입니다.


| 상황                                                       | 할 일                                         | 절                                 |
| -------------------------------------------------------- | ------------------------------------------- | --------------------------------- |
| 공통 검증과 기본 청킹으로 충분하고, 유형별 차이를 custom\_field yaml 로 표현했습니다 | 수정하지 않습니다                                   | —                                 |
| 한 문서를 여러 청크로 나누는 유형이라 일부 청크만 빠지면 내용이 끊깁니다                | `validation.drop_whole_document`에 doc\_type 추가 | [2.2](#22-문서-유형별-검증-설정)           |
| 청크를 유형별로 다르게 수정해야 합니다(본문 교체, 일부 제외, 필드 추가)               | 청킹 `processor.py` 수정                        | [2.3](#23-processorpy-수정이-필요한-경우) |


청킹 단계는 doc_type을 파싱 결과에서 가져오지 않고 청킹 호출의 `params.doc_type` 에서만 읽습니다. 따라서 `validation.drop_whole_document`와 청킹 `processor.py`의 `CONFIG_BY_DOC_TYPE`은 청킹 호출에도 doc_type 이 넘어올 때만 적용됩니다. 적재 workflow 가 청킹 호출에 doc_type 을 넘기는지는 담당자에게 확인합니다.

### 2.2 문서 유형별 검증 설정

청킹 단계는 내용이 없거나, 너무 짧거나, 같은 말이 반복되거나, 문자가 깨진 청크를 검사합니다. 검사마다 처리 방식을 정하며 값은 네 가지입니다: `disabled`(검사 안 함), `report`(기록만), `drop`(걸린 청크만 적재에서 제외), `fail`(문서 전체 실패). 설정은 청킹 config.yaml 최상위의 `validation` 블록(`chunking`과 같은 들여쓰기)에 있습니다. 모니모 실제 설정은 다음과 같습니다.

```yaml
# activities/chunk/config.yaml
validation:
  checks:
    blank: drop
    no_content: drop
    broken_chars: drop
    repetition: drop
    min_chars: drop
    char_stutter: fail
    foreign_script: report
    # max_chars: report
  drop_whole_document: [product_slf, product_ssf, product_hpp, news_ifp]
```

- `checks`에는 검사 이름별 처리를 적습니다. 적은 검사만 동작하고, 적지 않은 검사는 `disabled`입니다. 동작하는 검사가 하나도 없거나 `validation` 블록이 없으면 검증을 하지 않습니다.

  | 검사 | 걸리는 청크 | 모니모 값 |
  | --- | --- | --- |
  | `blank` | 본문이 없음 | `drop` |
  | `no_content` | 글자·숫자 없이 기호나 태그만 있음 | `drop` |
  | `broken_chars` | 깨진 문자(U+FFFD, `GLYPH`, 제어 문자, 잘못 읽은 한글)가 많음 | `drop` |
  | `repetition` | 같은 글자·줄·문구가 반복됨 | `drop` |
  | `min_chars` | 글자·숫자가 너무 적음 | `drop` |
  | `char_stutter` | 같은 글자가 겹쳐 반복되는 깨짐(`무무무무배배배배`). 제목 줄을 포함해 봅니다 | `fail`(모든 문서 유형에서 문서 실패) |
  | `foreign_script` | 한국어·영어가 아닌 문자가 섞인 깨짐(`保険나이`). 제목 줄을 포함해 봅니다 | `report`(실제 표본이 없어 기록만 함. 처리를 중단하려면 `fail`로 바꿈) |
  | `max_chars` | 청크 글자 수(`HEADER:` 줄 포함)가 상한을 넘음. 청크를 버리지 않고 기록만 하므로 `disabled`·`report`만 씁니다. `report`이면 `limits.max_chars.count`에 상한을 함께 적어야 합니다 | 주석(검사 안 함) |

- `drop_whole_document`에 적은 문서 유형은 `drop` 검사에 걸린 청크가 하나라도 있으면 그 청크만 빼지 않고 문서 전체를 실패(보류)로 처리합니다. 파일 하나가 `BIZ_ID` 하나이고 여러 청크로 나뉘는 유형(상품설명서, 관심소식)을 넣습니다. 일부만 적재되어 내용이 끊기는 것을 막습니다. `report` 검사는 이 목록과 관계없이 기록만 합니다.
- 목록에 없는 doc\_type(menu\_ifp·term\_ifp·faq\_ifp·cs\_\*·event\_ifp·music\_ifp·shop\_hpp·chartview\_sss)은 문제가 발견된 청크만 제외됩니다. 대부분 레코드 하나가 청크 하나라 다른 청크에 영향이 없습니다. 다만 `body.split: true`인 레코드가 `chunk_size`를 넘어 여러 청크로 나뉘면 그 레코드의 일부 조각만 빠질 수 있습니다(`chunk_size: 1500`에서는 드뭅니다).
- 한 청크가 여러 검사에 걸리면 그중 가장 무거운 처리(`fail` > `drop` > `report`)를 따릅니다.
- 문서 유형별로 검사나 기준 숫자를 다르게 하는 설정은 없습니다. `checks`와 `limits`는 모든 문서 유형에 같이 적용됩니다.
- 판정 기준 숫자는 `limits`로 바꿀 수 있으며 기본값은 다음과 같습니다. 모니모 설정은 기본값을 사용합니다.

  | 키 | 기본값 | 뜻 |
  | --- | --- | --- |
  | `limits.min_chars.text` · `.row` · `.table` | `4` · `0` · `0` | 내용 문자(글자·숫자. 공백·기호·`HEADER:` 줄 제외) 수가 이보다 적으면 "너무 짧음". `text`=문서 단위 유형의 일반 청크, `row`=행·레코드 단위 청크, `table`=표가 든 청크(`0`은 검사 안 함) |
  | `limits.repetition.count` · `.share` | `10` · `0.5` | 같은 글자·줄·구절이 10번 이상 되풀이되고 반복 부분이 본문의 50% 이상이면 "같은 말 반복" |
  | `limits.broken_chars.count` · `.share` | `3` · `0.3` | 깨진 문자가 3개 이상이고 본문의 30% 이상이면 "깨진 문자" |
  | `limits.char_stutter.run` | `3` | 글자마다 3번 이상 겹친 구간이 연달아 붙으면(`무무무무배배배배`) `char_stutter` |
  | `limits.foreign_script.count` | `10` | 한국어·영어가 아닌 문자가 10자 이상이거나 한 낱말 안에 섞이면 `foreign_script` |
  | `limits.max_chars.count` | 없음 | 청크 글자 수가 이 값을 넘으면 `max_chars`. `checks.max_chars: report`일 때 반드시 적습니다 |

- 검증 설정은 요청 `params`로 바꿀 수 없고, 값을 잘못 적으면 전처리기가 기동하지 않습니다. 예전 형식(`chunking` 아래의 `validation`, `enable`·`action`·`by_doc_type`·`max_chars` 키)이 남아 있어도 기동이 실패하며, 오류 메시지에 옮길 위치가 나옵니다. 예전 `action` 값은 기본 검사 5개(`blank`·`no_content`·`broken_chars`·`repetition`·`min_chars`)에 각각 적고, `by_doc_type`에서 `action: fail`이던 유형은 `drop_whole_document`에 넣습니다.

### 2.3 processor.py 수정이 필요한 경우

청킹 단계의 `activities/chunk/processor.py`에서 자주 쓰는 위치는 아래와 같습니다. 상황별 완성 예제는 [부록 B.8](#b8-사용-예제)에 있습니다.


| 수정 위치                                | 하는 일                                                                                               | 예제                                       |
| ------------------------------------ | -------------------------------------------------------------------------------------------------- | --------------------------------------- |
| `CONFIG_BY_DOC_TYPE`                 | doc\_type 별로 청킹 옵션을 변경합니다.                                                                         | [예제 7](#예제-7-doc_type-별-옵션-config_by_doc_type) 관심소식만 청크 크기 변경 |
| `edit_chunk(text, info, **kwargs)` 훅 | 청크마다 호출됩니다. 문자열을 반환하면 본문 교체, `None`이면 그대로, `tb.DROP`이나 빈 문자열이면 그 청크를 제외합니다. `info["fields"]`에 넣은 값은 그 청크의 필드로 실립니다 | [예제 11](#예제-11-청크마다-섹션-이름-필드-추가-product_slf--product_ssf) 섹션 이름 필드, [예제 12](#예제-12-공통-꼬리-문구-제거와-내부용-답변-제외-cs_) 꼬리 문구 제거·청크 제외 |
| `edit_output(vector_metas, **kwargs)` 훅 | 문서의 청크 전체를 한 번에 받습니다. 청크끼리 비교해야 할 때 씁니다 | [예제 13](#예제-13-같은-본문-청크-중복-제거-faq_ifp) 중복 청크 제거 |


모니모는 현재 청킹 `processor.py`를 수정하지 않고 기본 파일을 사용합니다. `CONFIG_BY_DOC_TYPE`과 훅 안의 doc_type 분기는 청킹 호출에도 doc_type 이 넘어올 때만 동작합니다([2.1](#21-청킹-단계-수정이-필요한-경우)). 훅은 doc_type 유무와 관계없이 호출되므로, 특정 유형만 고치려면 훅 안에서 doc_type 을 확인합니다. 다른 훅과 상세 규칙은 [부록 B](#부록-b-processorpy-확장-지점)를 확인하세요.

### 2.4 청킹 옵션 (config.yaml)

`activities/chunk/config.yaml`의 주요 옵션입니다. 스튜디오의 옵션 화면에서 수정합니다. "모니모 값"이 `기본값(…)`인 옵션은 config.yaml 에 값이 적혀 있지 않아 코드 기본값으로 동작합니다. 비고에 "재적재"로 표시한 옵션은 바꾸면 청크 본문이나 경계가 바뀌므로 이미 적재한 문서를 다시 적재해야 합니다.

옵션마다 적용되는 문서 유형이 다릅니다. 문서 단위 유형(`document`·`html`: product\_slf·product\_ssf·news\_ifp)은 섹션 구조를 따라 청크를 나누고 합칩니다. 행·레코드 단위 유형(`rows`·`records`·`sections`: 그 밖의 유형)은 파싱 단계가 청크 본문을 완성하고, 청킹 단계는 `chunk_size`를 넘는 레코드만 나눕니다. 옵션별 상세 설명과 예시는 [부록 E](#부록-e-청킹-옵션-상세-configyaml)에 있습니다.


| 옵션                                 | 설명                                                                                                                                            | 모니모 값                                          | 비고                                            |
| ---------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------- | --------------------------------------------- |
| `chunking.chunk_size`              | 청크 하나의 최대 크기(`HEADER:` 줄 포함 글자 수). `0`은 나누지 않음. 문서 단위 유형은 섹션 경계를 지키며 큰 섹션을 나누고, 행·레코드 단위 유형은 `body.split: true`인 유형과 product\_hpp 에서 이 값을 넘는 레코드만 나눔 | `1500`                                         | 줄이면 청크가 짧아지고 개수가 늘어납니다. 문서 단위 유형은 `min_chunk_size` 미만으로 내려가지 않습니다. 재적재 |
| `chunking.min_chunk_size`          | 문서 단위 유형(`document`·`html`)의 청크 하한. 양수 `chunk_size`가 이 값보다 작으면 이 값으로 올립니다. `0` 이하는 보정 안 함. 행·레코드 단위 유형(`rows`·`records`·`sections`)에는 적용되지 않음 | 기본값(`1024`)                                    | `chunk_size`를 1024보다 작게 하려면 이 값도 함께 낮춥니다. 재적재 |
| `chunking.tokenizer_type`          | 문서 단위 유형의 `chunk_size` 단위. `char`=글자 수, `huggingface`=토큰 수. 행·레코드 단위 유형(`rows`·`records`·`sections`)은 항상 글자 수                                                              | 기본값(`char`)                                    | 바꾸면 같은 `chunk_size` 값의 의미가 달라집니다. 재적재         |
| `chunking.tokenizer_path` · `tokenizer_id` | `tokenizer_type`이 `huggingface`일 때 토큰을 셀 tokenizer 폴더와, 폴더가 없을 때 내려받을 tokenizer 이름                                                     | 적지 않음                                          | 외부망이 막힌 환경에서는 `tokenizer_path`를 지정합니다. 재적재     |
| `chunking.chunk_mode`              | 문서 단위 유형의 청크 경계. `section`=섹션 단위로 나눔(제목만 있는 조각은 이웃과 합침), `section_merge`=본문이 있는 섹션도 크기까지 이어 합치고 큰 섹션은 나눔, `character`=섹션을 무시하고 글자 수로 채워 자름(`HEADER:` 줄 없음)     | `section`                                      | 이웃 청크가 이미 크면 제목만 있는 청크가 남을 수 있습니다. 모르는 값은 경고 후 `section`으로 동작합니다. 재적재 |
| `chunking.character.chunk_overlap` | `chunk_mode`가 `character`일 때 이웃 청크가 겹치는 글자 수. 음수이면 기동 실패, `chunk_size` 이상이면 0                                                                 | 기본값(`0`)                                       | 늘리면 중복 본문이 늘어납니다. 재적재                         |
| `chunking.short_chunk_size`        | 문서 단위 유형에서 본문(`HEADER:` 줄 제외)이 이 글자 수보다 짧은 청크를 이웃에 합침. `0`은 제목만 있는 청크만 합침. `character`에서는 쓰지 않음                                      | 기본값(`0`)                                       | product\_slf·product\_ssf 는 규칙 파일의 [`body.merge_short`](#body--청크-본문-구성)(`200`)가 이 값보다 우선합니다. 재적재 |
| `chunking.table_as_chunk`          | 표를 본문과 섞지 않고 표만 담은 청크로 만들지. 문서 단위·행·레코드 단위 유형 모두 적용. `character`에서는 쓰지 않음                                                                                                 | `false`                                        | `true`면 청크 수가 늘고, 행·레코드 단위 유형은 레코드 하나가 청크 여러 개가 됩니다. `chunk_size`를 넘는 표는 이 값과 관계없이 행 단위로 나뉩니다. 재적재 |
| `chunking.include_chunk_header`    | 문서 단위 유형의 청크 맨 앞에 `HEADER: <문서 제목> > <섹션 경로>` 줄을 붙일지. 행·레코드 단위 유형, 섹션 제목이 없는 문서, `character`에서는 붙지 않음                                                                                        | 기본값(`true`)                                    | 끄면 검색 때 섹션 문맥이 사라지고, 이 줄도 `chunk_size`에 포함되므로 청크 경계가 바뀝니다. 재적재 |
| `chunking.text_cleanup.mode`       | `safe`=깨진 한글·보이지 않는 문자·특수 공백 정리, `off`=정리 안 함. 문서 단위·행·레코드 단위 유형 모두 적용                                                                                                 | `safe`                                         | `off`면 아래 `rules`도 적용되지 않습니다. 재적재                |
| `chunking.text_cleanup.rules`      | `safe` 일 때 추가로 적용할 정규식 규칙. 규칙마다 이름을 붙이고 동작 키 하나(`line` 줄 삭제, `find`/`replace` 치환, `chunk` 청크 삭제)를 적음. `chunk` 규칙은 행·레코드 단위 청크에는 적용되지 않음                                                                    | 장식용 글머리표 삭제 1건(`bullet_marks`)                  | 규칙을 더하면 청크 본문이 바뀝니다. 정규식이 잘못되었거나 모르는 키가 있으면 기동 실패입니다. 재적재 |
| `chunking.recursive.chunk_overlap` | 행·레코드 단위 유형에서 `chunk_size`를 넘는 레코드를 나눌 때 조각끼리 겹치는 글자 수                                                                                      | 기본값(`100`)                                     | `chunk_size`를 작게 줄이면 겹친 만큼 청크가 늘어납니다. 재적재       |
| `validation.checks`                | 이상 청크 검사별 처리(`disabled`·`report`·`drop`·`fail`). 적은 검사만 동작                                                                                                         | 기본 검사 5개 `drop`, `char_stutter: fail`, `foreign_script: report` | `drop`을 `report`로 낮추면 검사에 걸리던 청크도 적재됩니다. [2.2](#22-문서-유형별-검증-설정) |
| `validation.drop_whole_document`   | `drop` 검사에 걸리면 청크 대신 문서 전체를 실패로 처리할 doc\_type 목록                                                                                                                  | `[product_slf, product_ssf, product_hpp, news_ifp]` | 청킹 호출에 doc\_type 이 있어야 적용됩니다. [2.2](#22-문서-유형별-검증-설정) |
| `validation.checks.max_chars` · `validation.limits.max_chars.count` | 청크 글자 수 상한 검사. 넘은 청크는 버리지 않고 기록만 함                                                                                              | 주석(검사 안 함)                            | embedding 모델 입력 한도보다 조금 낮게 둡니다                |
| `output.table_format`              | 문서 단위 유형의 청크 본문에 표를 넣는 형식(`html`·`markdown`·`auto`). 행·레코드 단위 유형은 파싱 config.yaml 의 같은 키가 정함                                                                                                     | `markdown`                                     | 파싱 config.yaml 의 같은 키와 같은 값으로 둡니다. 모르는 값은 경고 후 `html`로 동작합니다. 재적재 |
| `output.compact_tables`            | 문서 단위 유형의 markdown 표에서 칸 맞춤 공백을 없앨지                                                                                                         | 기본값(`true`)                                    | `false`면 공백만큼 청크가 커집니다. 재적재                     |
| `output.table_row_serialization`   | 병합 셀이 있는 표가 `chunk_size`를 넘어 행 단위로 나뉠 때, 조각마다 `[표 행 요약]` 블록(`컬럼=값 \| 컬럼=값`)을 덧붙일지. 문서 단위 유형만 적용                                                                                                        | `true`                                         | 값이 어느 헤더에 속하는지 드러나 검색에 유리하지만 청크가 커집니다. 재적재 |
| `output.table_text_formats`        | 표만 다른 형식(`html`·`markdown`)으로 바꾼 본문을 별도 필드(`text_table_html`·`text_table_md`)로 함께 실을지. 문서 단위 유형만 적용                                            | 기본값(`[]`)                                      | `text` 본문은 바뀌지 않습니다. 적재 쪽이 그 필드를 쓸 때만 켭니다    |
| `common.log_level`               | 로그 상세도. `5`=DEBUG \~ `1`=CRITICAL, `0`=끄기                                                                                                     | `4`                                            | 디버깅 시에만 `5`로 올립니다                             |


- 요청 `params`로 온 값이 config.yaml 보다 우선합니다(`chunk_size`·`chunk_mode`·`short_chunk_size`·`table_as_chunk`·`include_chunk_header`·`text_cleanup`·`table_format`·`compact_tables`·`table_row_serialization`·`table_text_formats`, `character.chunk_overlap`은 `character_chunk_overlap`, `recursive.chunk_overlap`은 `chunk_overlap`). 쓸 수 있는 키는 [부록 A.5](#a5-요청-params)에 있습니다. 검증(`validation`) 설정은 요청으로 바꿀 수 없습니다.
- `validation` 블록과 `text_cleanup.rules`는 잘못 적으면 기동할 때 실패합니다. 그 밖의 값은 오타가 있어도 기동은 되며, 경고 후 기본값으로 동작하거나 키 이름 오타(예: `chunk_szie`)처럼 경고 없이 무시됩니다. 바꾼 뒤에는 단건 실행 로그의 경고와 `chunk 설정:` 줄을 확인합니다.

#### 자주 하는 변경

**1. 청크가 너무 길 때(embedding 모델 입력 한도를 넘을 때)**

1. 먼저 `validation.checks.max_chars: report`와 `validation.limits.max_chars.count`(모델 한도보다 조금 낮은 값)를 적고 단건 실행해, 넘는 청크가 몇 건인지 로그(`글자 수 상한(…) 초과 chunk=N건`)로 확인합니다.
2. `chunk_size`를 줄입니다. 1024보다 작게 하려면 `min_chunk_size`도 함께 낮춥니다. 그러지 않으면 1024로 올라가 원하는 만큼 줄지 않습니다.
3. 그래도 넘는 청크는 대개 헤더 행이 아주 긴 표입니다. 로그 `표 chunk 가 chunk_size(…) 초과로 남음`을 확인하고, `output.table_format: markdown`·`compact_tables: true`를 유지해 표 길이를 줄입니다.
4. 행·레코드 단위 유형도 `chunk_size`를 넘는 레코드가 나뉩니다. 이때 `recursive.chunk_overlap`(기본 100)만큼 조각이 겹치므로, 크기를 많이 줄였다면 이 값도 함께 검토합니다.
5. 바꾼 뒤 그 doc\_type 문서를 재적재합니다.

**2. 섹션 제목만 있는 청크나 지나치게 짧은 청크가 생길 때**

1. product\_slf·product\_ssf 의 짧은 청크 합치기 기준은 규칙 파일의 `body.merge_short`(`200`)입니다. 청킹 config.yaml 의 `short_chunk_size`는 이 두 유형에 반영되지 않으므로 규칙 파일을 고칩니다.
2. 이웃 청크가 이미 `chunk_size`에 가까우면 합치지 못하고 짧은 청크가 남습니다. `chunk_size`를 조금 키우거나, 짧은 섹션이 많은 문서라면 `chunk_mode: section_merge`를 검토합니다.
3. `include_chunk_header: false`로 바꾸면 이런 청크가 생기기 쉬우므로 기본값 `true`를 유지합니다.
4. 남은 짧은 청크를 적재에서 빼려면 `validation.limits.min_chars.text`를 올립니다. 다만 product\_slf·product\_ssf·product\_hpp·news\_ifp 는 `drop_whole_document`에 있어 문서 전체가 실패하므로, 이 유형은 기준을 올리지 말고 합치는 쪽을 조정합니다.

**3. 표가 잘리거나 표 앞뒤 설명과 떨어질 때**

1. `chunk_size`를 넘는 표는 `table_as_chunk` 값과 관계없이 행 단위로 나뉘고, 조각마다 헤더 행이 반복됩니다. 표가 덜 잘리게 하려면 `chunk_size`를 키웁니다.
2. 병합 셀이 많은 표가 나뉘면 `table_row_serialization: true`(모니모 값)가 조각마다 `[표 행 요약]`을 붙여 값과 헤더의 관계를 보강합니다. 이 블록 때문에 청크가 커지는 것이 문제이면 `false`로 바꿉니다.
3. 병합 셀의 상하 관계가 검색에 꼭 필요하면 `output.table_format: auto`를 검토합니다. 병합 셀이 있는 표만 html 로 나가고 나머지는 markdown 을 유지합니다. 행·레코드 단위 유형에도 반영하려면 파싱 config.yaml 의 같은 키를 함께 바꿉니다.
4. 표가 앞 설명 문장과 같은 청크에 있는 편이 검색에 유리하므로 모니모는 `table_as_chunk: false`입니다. `true`로 바꾸면 표만 담은 청크가 생기고, 행·레코드 단위 유형은 레코드 하나가 청크 여러 개가 됩니다.

**4. 모든 청크에 붙는 꼬리 문구나 장식 기호를 지울 때**

1. `text_cleanup.rules`에 규칙을 추가합니다. 일부만 지우려면 `find`, 줄 전체는 `line`, 청크 전체는 `chunk`를 씁니다. `chunk`는 행·레코드 단위 청크에 적용되지 않으므로, 레코드를 빼려면 파싱 규칙 파일의 `filter`나 청킹 `processor.py`의 `edit_chunk` 훅을 씁니다([예제 12](#예제-12-공통-꼬리-문구-제거와-내부용-답변-제외-cs_)).
2. 규칙은 섹션 제목에도 적용됩니다. 섹션 제목과 같은 글자에 맞는 `line` 규칙은 섹션 구분과 `HEADER:` 줄의 섹션 경로까지 지우므로, 정규식은 지울 문구에만 맞도록 좁게 씁니다.
3. 정규식은 기동할 때 검사합니다. 바꾼 뒤 대표 문서로 단건 실행해 전후 청크를 비교하고, 재적재합니다.

**5. 일부 청크만 빠져 문서가 불완전하게 적재되거나 문서가 통째로 실패할 때**

1. 결과의 `chunk_validation`과 로그 `[chunk_validation]`에서 사유(`min_chars`, `char_stutter` 등)와 청크 순번을 확인합니다.
2. 문서 단위 유형에서 일부만 빠졌다면 청킹 호출에 doc\_type 이 없어 `drop_whole_document`가 적용되지 않고 걸린 청크만 제외되었을 가능성이 큽니다. 적재 workflow 의 청킹 호출에 `params.doc_type`이 있는지 확인합니다([2.1](#21-청킹-단계-수정이-필요한-경우)).
3. `char_stutter`로 실패했다면 원천 파일 자체가 깨진 것이므로 원천을 다시 받습니다. 잘못 걸린 것으로 의심되면 `checks.char_stutter`를 `report`로 낮춰 기록을 확인합니다. 이 값은 모든 문서 유형에 적용되므로 확인이 끝나면 되돌립니다.
4. 문서 실패 대신 걸린 청크만 빼고 적재하려면 그 유형을 `drop_whole_document`에서 뺍니다. 걸린 청크까지 모두 적재하려면 그 검사를 `report`로 바꿉니다. 둘 다 모든 문서 유형 또는 그 유형 전체에 적용됩니다.

---

## 3. 문제 해결

custom\_field yaml 은 지원하지 않는 키가 있으면 기동에 실패하고, 오타이면 가장 가까운 키 이름을 함께 보여 줍니다. config.yaml 은 일부 값만 기동할 때 검사하며, 그 밖의 오타는 경고 후 기본값으로 동작하거나 경고 없이 무시됩니다([부록 D](#부록-d-파싱-옵션-상세-configyaml)·[부록 E.8](#e8-잘못-적었을-때의-동작)). 아래는 기동 검사가 잡지
못하거나 결과가 예상과 다른 경우입니다.


| 증상                                                                | 원인과 조치                                                                                                                                                                                                    |
| ----------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `doc_type=… parsing 중단: custom_fields 등록 없음` (`PARSE_P002`)       | 요청한 doc\_type 을 최상위 `doc_type:` 에 적은 규칙 파일이 없습니다. 모니모 설정은 `validation.checks.unknown_doc_type: fail`이라 재시도 없이 실패합니다. 스튜디오에 그 문서 유형이 추가되어 있는지, 요청의 doc\_type 이 그 이름과 같은지 확인하세요([1.4](#14-문서-유형doc_type-등록))         |
| 필드 없이 `doc_type`만 붙거나 metadata가 비어 있음                             | `unknown_doc_type: report`에서 일치하는 등록이 없어 doc\_type 설정 없이 일반 문서로 처리되었습니다. 요청에 doc\_type 이 없을 때도 `fail` 설정과 관계없이 같은 결과가 됩니다                                                                                                                                     |
| 청킹의 doc\_type별 검증·설정이 적용되지 않음                                     | 청킹 호출에 `doc_type`이 없습니다. 스튜디오 단건 실행에서는 청킹 단계에도 doc\_type이 지정되었는지 확인하고, 적재 workflow는 담당자에게 확인합니다([2.1](#21-청킹-단계-수정이-필요한-경우))                                                                              |
| 특정 필드만 계속 `null`                                                  | `alias`·CSS selector가 입력 표기와 다르거나, `llm`의 `out` 이름과 프롬프트가 내놓는 JSON 키가 다릅니다. `rows`·`records`에서 `require`에 넣지 않은 필드는 경고 없이 `null`이 됩니다                                                                     |
| 엉뚱한 값이 실림                                                         | 같은 이름 key가 얕은 곳과 깊은 곳에 모두 있으면 얕은 쪽이 우선합니다([부록 A.2](#alias--원천-이름으로-값-찾기))                                                                                                                                     |
| 레코드 일부가 경고 없이 빠짐                                                  | `records_at`은 이름이 맞는 첫 배열만 찾습니다. 여러 부모 아래 나뉜 배열은 `edit_input`에서 합칩니다([예제 1](#예제-1-관계사별로-한-단계-더-중첩된-이벤트-목록-event_ifp)). 찾은 값이 객체이면 그 안의 dict 배열과 객체 자체(바로 아래 값만 셈) 중 `alias`가 더 많이 맞는 쪽을 레코드로 씁니다(동점이면 안쪽 배열, 같은 이름의 다른 key는 합치지 않습니다) |
| 부모 객체의 값이 모든 레코드에서 기본값                                            | `alias`는 레코드 안에서만 찾습니다. `edit_input`에서 부모 값을 레코드에 넣습니다                                                                                                                                                    |
| `body.fields`의 필드가 본문에서 빠짐                                        | `fields`와 `llm` 어디에서도 값을 만들지 않는 필드입니다. `llm`을 주석 처리하고 그 출력 필드를 남긴 경우가 가장 흔합니다                                                                                                                             |
| `values`에 없는 값이 그대로 실림                                            | `values`는 목록에 없는 값을 바꾸지 않고 경고만 남깁니다                                                                                                                                                                       |
| 보강 단계가 실패했는데 activity는 성공                                         | 기본 `error_policy: lenient`입니다. LLM 호출 실패는 모니모 설정(`validation.checks.llm_call_failure: fail`)이 실패로 처리하므로, 성공했다면 빈 응답·응답 해석 실패처럼 호출 실패가 아닌 경우입니다. 검증은 `strict`로 실행합니다([부록 A.5](#a5-요청-params))             |
| 모든 레코드가 제외됨                                                       | `skipped N/N records (missing required)` 경고를 확인합니다. 입력 표기가 `alias`와 달라 `require` 필드가 `null`이 되었습니다                                                                                                        |
| `필수 Excel 컬럼 매핑 실패`                                               | rows의 `require` 필드와 일치하는 컬럼이 없습니다. 메시지의 `available` 목록과 `alias`를 대조합니다. 값만 빈 행은 제외만 됩니다                                                                                                                   |
| sections가 0건으로 성공                                                 | `source.on_missing: skip`이면 필수값이 없을 때 경고 후 0건을 반환합니다(기본 `error`는 실패)                                                                                                                                      |
| 본문이 빈 레코드가 빠짐                                                     | 정상입니다. 빈 vector 적재를 막기 위해 경고와 함께 제외합니다                                                                                                                                                                    |
| 청크 수가 예상보다 적음                                                     | 청크 검증(`validation.checks`의 `drop`)에서 제외되었습니다. 결과 요약의 `chunk_validation`과 로그의 `[chunk_validation]`을 확인합니다([2.2](#22-문서-유형별-검증-설정))                                                                                      |
| 청크가 1개만 나오거나 합쳐지지 않음                                              | `chunk_size: 0`은 병합·분할을 끄는 값입니다. 충분히 큰 양수를 쓰고, 필요하면 `chunk_mode: section_merge`를 지정합니다                                                                                                                    |
| xlsx가 행별로 나뉘지 않음, `doc_type`도 붙지 않음                               | 일치하는 매핑이 없어 일반 표로 처리되었습니다. 등록과 `alias`를 확인합니다                                                                                                                                                             |
| `등록되지 않은 transform 변환기: …` · `… 에 쓸 수 없는 인자: …`                   | 기본 제공 11종([부록 A.3](#a3-transform-11종))과 `tb.register_transform`으로 등록한 것만 씁니다([부록 B.5](#b5-값-변환기와-llm-응답-파서)). 인자는 메시지의 `쓸 수 있는 인자`와 대조합니다                                                                 |
| `… 의 DocumentProcessor 는 ParserCore 를 상속해야 함` (청킹은 `ChunkerCore`) | `processor.py`의 클래스 이름이나 부모 클래스를 바꿨습니다. 되돌립니다                                                                                                                                                             |
| `parser 결과 형식 오류: document/elements 없음`                           | 파싱 `edit_output`이 `document` 또는 `elements`를 지웠습니다                                                                                                                                                         |
| 파싱 결과가 Docling 문서가 아니라 `elements`임                                | `elements` 목록으로 반환되는 정상 결과일 수 있습니다. 적용된 매핑과 `output.format`을 확인합니다([부록 C.1](#c1-파싱-결과-형식))                                                                                                                |
| 모델 연결 오류로 실패                                                      | 모델 서빙 주소나 키가 실행 환경과 맞지 않습니다([부록 A.6](#a6-모델-서빙-연결-설정))                                                                                                                                                    |
| 원본이 레코드·제목·표로 나뉘지 않고 한 덩어리로 파싱됨                              | 확장자가 표준이 아니고 `formats.extension_aliases`에 별칭이 없습니다. 실패하지 않으므로 결과의 요소 개수로 확인하고, 별칭을 추가합니다([부록 D.2](#d2-파일-형식-formats))                                                                    |
| config.yaml 을 바꿨는데 결과가 그대로임                                         | 키 이름 오타는 경고 없이 무시되거나 경고 후 기본값으로 동작합니다. 단건 실행 로그의 경고를 확인합니다. 적재 workflow 의 워커는 배포되어 다시 시작한 뒤의 요청부터 바뀐 값을 씁니다                                                                       |


---

## 부록 A. custom_fields 설정 레퍼런스

custom_field yaml(`custom_field_<doc_type>.yaml`)의 작성 규칙과 키별 설명입니다. 처음 작성할 때는 [1.2](#12-입력-형태별-예시)에서 입력 형태가 같은 예시를 골라 시작하고, 필요한 키를 이 부록에서 찾아 더합니다. 아래에서 "kind"는 `source.kind` 값(`rows`·`records`·`sections`·`document`·`html`)입니다. 예제의 파일명은 모니모 실제 규칙 파일입니다.

### A.1 작성 기본 규칙

**1. 파일 첫 줄은 `schema: v2`입니다.** 이 줄이 없으면 기동이 실패합니다. 스튜디오가 넣은 `doc_type:` 줄([1.4](#14-문서-유형doc_type-등록))도 지우지 않습니다.

**2. 필드는 항상 `{키: 값}` 형태로 적습니다.**

```yaml
fields:
  TERM: {alias: [용어]}        # 올바름
  TERM: [용어]                 # 기동 실패: "fields.TERM 는 object 여야 함"
```

**3. 필드 이름(적재 컬럼 이름) 규칙**

- 영문·숫자·밑줄만 씁니다(`CS_CTGR_L1`). rows·records·sections 에서 한글 이름은 기동이 실패합니다.
- 청크에 이미 있는 이름(`text`, `title`, `created_date`, `appendix`, `file_path`, `n_char`, `i_page`, `has_table` 등, [부록 C.2](#c2-청크-출력-스키마))은 쓰지 않습니다. 예외로 `document`의 front matter 작성일은 `created_date`로 받을 수 있습니다([예시 E](#예시-e-마크다운-문서-product_slf)).
- `NO`, `YES`, `ON`, `OFF`, `TRUE`, `FALSE`를 따옴표 없이 필드 이름으로 쓰면 YAML 이 불리언으로 읽어 필드 이름이 `False`/`True`가 됩니다. `"NO":`처럼 따옴표로 감싸거나 다른 이름을 씁니다. `values`의 별칭에 쓰는 `yes`·`no`·`on`·`off`도 따옴표로 감쌉니다.

**4. 잘못 적으면 기동이 실패합니다.** 모르는 키, 그 kind 에서 쓸 수 없는 키, 만드는 설정이 없는 필드를 참조한 키(`template`·`pack`·`filter`·`body.repeat`·`merge_rows`), 잘못된 변환기 이름·정규식은 기동할 때 실패하고, 오타에는 가장 가까운 키를 제안합니다(`` 쓸 수 없는 키 있음: `aliass` (혹시 `alias`?) ``). 경고만 남는 경우는 `body.fields`·`body.labels`가 만들지 않는 필드를 가리킬 때, `meta: false` 필드가 어디에도 쓰이지 않을 때, `table_text_description` 블록을 잘못 적었을 때입니다.

**5. 값은 다음 순서로 만들어집니다.** kind 마다 조금씩 다릅니다.

```
rows·records : 원천 값(alias·collect) -> 같은 건 제거·merge_rows -> default -> const -> values -> keep
               -> transform -> compute -> template -> filter·keep 제외 -> require -> seq -> pack -> llm -> pack
sections     : 원천 값(alias) -> default -> const -> values -> transform -> compute -> template -> pack
               -> require -> llm(문서 1회) -> pack
document     : llm -> default -> front matter·$file·$h1 -> const -> values -> transform -> compute -> template -> pack
html         : select -> default -> $file -> const -> values -> transform -> compute -> template -> pack
```

- `default`는 그 앞 단계에서 값이 비었을 때만 채우고, `const`는 항상 덮어씁니다. 따라서 document 는 `default` < LLM 응답 < front matter·파일명 < `const`, html 은 `default` < CSS selector < 파일명 < `const` 순으로 우선합니다.
- rows·records 는 `merge_rows`로 합친 뒤에 `transform`을 적용하므로 변환은 합친 값에 걸립니다.
- `template`은 `transform`·`compute`가 끝난 값을 씁니다. `template` 필드에 적은 `transform`은 결합한 결과에 적용됩니다.

### A.2 키별 설명과 예제

#### 최상위 블록


| 키                        | 필수        | 하는 일                                         |
| ------------------------ | --------- | -------------------------------------------- |
| `schema`                 | 필수        | 값은 `v2` 하나뿐입니다                               |
| `doc_type`               | 스튜디오가 넣음  | 이 파일을 쓰는 문서 유형 이름                            |
| `source`                 | 필수        | 입력 구조(`kind`)와 원천을 읽는 방법                     |
| `fields`                 | 대부분 적음    | 필드(적재 컬럼)마다 값을 만드는 규칙                        |
| `require`                | 선택        | 값이 반드시 있어야 하는 필드(rows·records·sections)      |
| `filter`                 | 선택        | 값 조건으로 건을 거름(rows·records)                   |
| `body`                   | kind 별    | 청크 본문 구성                                     |
| `llm`                    | 선택        | 원천에 없는 필드를 LLM 으로 만듦(html 제외)                |
| `table_text_description` | 선택        | 이 문서 유형에서만 표 설명 설정을 덮어씀                      |


최상위에 다른 키를 적으면 기동이 실패합니다.

#### `source.kind` — 입력 구조

값은 `rows`·`records`·`sections`·`document`·`html` 중 하나입니다. 고르는 기준은 [1.1](#11-입력-형태에-맞는-yaml-템플릿-선택)에 있습니다.


| kind      | 입력                               | 청크                                          |
| --------- | -------------------------------- | ------------------------------------------- |
| rows      | 엑셀·CSV 의 행                       | 행 1개 = 청크 1개(`split: true`면 긴 행만 나뉨)        |
| records   | JSON·JSONL 배열의 원소, 구분자 텍스트의 한 줄   | 레코드 1개 = 청크 1개(`split: true`면 긴 레코드만 나뉨)    |
| sections  | 대상 하나를 깊게 설명하는 중첩 JSON           | 섹션 1개 = 청크 1개. 공통 필드는 모든 청크에 실림             |
| document  | md·pdf·docx·hwp 등 서술형 문서          | 문서 구조로 나눈 청크. 추출한 값은 모든 청크에 실림              |
| html      | `.html` 또는 HTML 을 값으로 담은 `.json` | document 와 같으며 값을 CSS selector 로 가져옴        |


#### `source.records_at` — 레코드 배열 위치 (records)

레코드 배열이 담긴 **key 이름**을 적습니다. 경로가 아니라 이름이며, 문서 어느 깊이에 있어도 얕은 쪽부터 찾아 처음 찾은 것을 씁니다.

```yaml
# custom_field_cs_slf.yaml — {"faq_list": [{...}, {...}]}
source:
  kind: records
  records_at: faq_list
```

- 생략하면 입력이 배열이면 원소마다 1건, 객체이면 그 안의 객체 배열 중 `alias`가 더 많이 맞는 배열을 씁니다. 최상위 객체 자신이 더 많이 맞으면 객체 1건이 됩니다. key 이름은 대소문자·구분자 차이를 무시하고 비교합니다. 후보를 구별할 수 없으면 실패하므로("source.records_at 에 배열 키 지정 필요") 원천에 배열이 여럿이면 지정합니다.
- 지목한 key 의 값이 객체이면 그 안의 배열과 객체 자신 중 `alias`가 더 많이 맞는 쪽을 씁니다.
- 흔한 실수: `data.eventList`처럼 경로로 적으면 그 이름의 key 를 찾지 못합니다. `eventList`만 적습니다.
- 이름이 같은 배열이 여러 부모 아래 나뉘어 있으면 첫 배열만 읽습니다. 이때는 `edit_input`에서 합칩니다([예제 1](#예제-1-관계사별로-한-단계-더-중첩된-이벤트-목록-event_ifp)).

#### `source.on_missing` — 찾지 못할 때 (records·sections)

`error`(기본, 요청 실패) 또는 `skip`(경고 후 0건)입니다. records 는 `records_at`으로 지목한 key 가 없을 때, sections 는 `require.fields` 값이 비었을 때 적용됩니다.

#### `source.merge_rows` — 나뉘어 온 건 합치기 (rows·records)

원천이 값 하나를 여러 행·레코드에 나눠 보낼 때 한 건으로 합칩니다. 이름은 모두 **필드 이름**(원천 컬럼명이 아님)으로 적습니다.


| 키           | 필수  | 설명                                               |
| ----------- | --- | ------------------------------------------------ |
| `group_by`  | 필수  | 이 값이 같은 건을 한 건으로 합침(떨어져 있어도 모음)                  |
| `concat`    | 필수  | 순서대로 이어 붙일 필드. 나머지 필드는 첫 건의 값을 씀                 |
| `order_by`  | 선택  | 이어 붙일 순서. 숫자면 숫자 순, 생략하면 원본 순서                   |
| `part_by`   | 선택  | 한 건 안에서 문서가 바뀌는 경계. 나뉜 문서가 모두 JSON 이면 배열로, 아니면 줄바꿈으로 합침 |
| `separator` | 선택  | 이어 붙일 때 넣을 문자. 기본 `""`(문자 단위로 잘려 온 값이면 비워 둠)    |


```yaml
# custom_field_chartview_sss.yaml — 종목·일자별로 나뉘어 온 분석 본문을 합침
source:
  kind: records
  merge_rows:
    group_by: [JONG_CODE, NEWS_DATE]
    part_by: REGT_NO
    order_by: NTC_OBJLINE_NO
    concat: [DETAIL_DESC, DETAIL_TEXT]
```

결과: 실물 원본 20줄이 종목·일자별 4건이 됩니다. `group_by: [K]`, `order_by: N`, `concat: [V]`, `separator: "|"`일 때 (K, N, V) 가 (a,2,y)·(b,1,q)·(a,1,x)인 3건은 `a: "x|y"`, `b: "q"` 2건이 됩니다.

#### `source.sheets` — 처리할 시트 (rows)

처리할 시트 이름 목록입니다. 생략하면 모든 시트를 읽습니다. 없는 시트를 적으면 요청이 실패합니다(`지정한 시트 없음(source.sheets): [...]; available=[...]`).

```yaml
source:
  kind: rows
  sheets: [용어사전]
```

#### `source.sections` · `source.ignore_keys` — 섹션 이름과 제외 (sections)

`sections`는 JSON key 이름별 표시 이름입니다. 청크 첫 줄이 `[표시 이름] 제목`이 되고, 하위 key 는 표시 이름을 물려받습니다. 적지 않은 key 도 섹션이 되며, 루트의 남는 값은 `개요` 섹션으로 모입니다. `ignore_keys`는 그 key 아래 전체를 뺍니다(`*` 패턴 가능, 대소문자 구분).

```yaml
# custom_field_product_hpp.yaml
source:
  kind: sections
  sections: {ksp: 주요 혜택, benefit: 주요 혜택, bubble: 혜택 상세, htmlList: 상품 문서}
  ignore_keys:
    - mpo          # 추천 상품(다른 카드)의 정보
    - '*Img*'
    - '*Lottie*'
```

- sections 는 모든 청크에 `SECTION_NM`(섹션 표시 이름)과 `SOURCE_JSON_PATH`(원천 위치, 예: `$.htmlList.feeUrl`)를 자동으로 싣습니다.
- 흔한 실수: 다른 대상의 내용(`mpo`)을 빼지 않으면 그 내용이 이 상품의 `BIZ_ID`를 단 청크로 만들어집니다.

#### `source.pre.delimited` — 구분자 텍스트 읽기 (records)

한 줄이 한 레코드인 구분자 텍스트를 읽습니다. `columns`의 이름이 `alias`가 찾는 key 가 됩니다. 이 설정이 있으면 파일 확장자와 관계없이 텍스트 파일을 먼저 이 방식으로 읽습니다.


| 키             | 필수  | 기본      | 설명                                  |
| ------------- | --- | ------- | ----------------------------------- |
| `separator`   | 필수  | —       | 구분자. 여러 글자 가능                       |
| `columns`     | 필수  | —       | 줄에 나오는 순서대로 칸 이름. 빈 이름·중복 이름은 기동 실패  |
| `quote`       | 선택  | `"`     | 구분자를 포함한 값을 감싸는 1글자                 |
| `encoding`    | 선택  | 자동      | 생략하면 utf-8-sig → utf-8 → cp949 순으로 시도 |
| `skip_header` | 선택  | `false` | 첫 줄이 머리글이면 `true`                   |


예는 [예시 C](#예시-c-구분자-텍스트-cs_ssf)에 있습니다.

#### `source.pre.json` — JSON 안의 본문 꺼내기 (document·html)

`.json` 원천에서 본문(HTML 또는 Markdown)이 담긴 key 를 꺼내 문서로 읽습니다. html kind 에서 원천이 `.json`이면 필수입니다.


| 키            | 필수  | 기본     | 설명                                     |
| ------------ | --- | ------ | -------------------------------------- |
| `body_from`  | 필수  | —      | 본문이 담긴 key 이름 목록(경로 아님, 어느 깊이든 찾음)     |
| `format`     | 선택  | `auto` | `auto` / `html` / `markdown`           |
| `on_missing` | 선택  | `skip` | key 가 없을 때 `skip`(경고 후 빈 문서) / `error` |


예는 [예시 F](#예시-f-json-안의-html-news_ifp)에 있습니다. 실물은 `wcmsData.html.content`에 HTML 이 있지만 `body_from: [content]` 이름만으로 찾습니다.

#### `source.pre.markdown` — Markdown 전처리 (document, `.md` 원천)


| 하위 블록              | 키                                   | 설명                                                              |
| ------------------ | ----------------------------------- | --------------------------------------------------------------- |
| `front_matter`     | `exclude_text_fields`               | 본문에서 뺄 front matter 키. `['*']`는 전체                              |
|                    | `on_missing` · `on_invalid`         | front matter 가 없거나 깨졌을 때 `ignore`(기본) / `warn` / `error`        |
| `heading_metadata` | `header_from` · `exclude_text_fields` | 제목 바로 뒤 yaml 블록의 이 키를 그 섹션의 `HEADER:` 경로로 쓰고, 블록을 본문에서 뺌      |
| `sections`         | `after_heading` · `exclude`         | 이 제목 이후만 본문으로 씀, 본문에서 뺄 제목 패턴 목록(`*` 가능)                       |
| `text_fence`       | `enable` · `langs` · `min_hangul_ratio` | ```` ```text ```` 코드 블록 안의 한국어 본문을 일반 단락으로 되돌림                |
| `marker_headings`  | `true` / `false`                    | `◈ 기본내용`처럼 도형 기호로만 계층을 나타낸 줄을 제목으로 바꿈(`pre` 바로 아래에 적으면 html 에도 적용) |


front matter 는 파일 맨 앞의 `---` 블록(또는 첫 `##` 제목 앞의 ```` ```yaml ```` 블록)입니다. 어느 키를 어느 필드로 가져올지는 `fields.<필드>.alias`에 적습니다. 요청 `params.front_matter`(`{키: 값}`)에 같은 키가 있으면 그 값이 원천 front matter 보다 우선합니다.

```yaml
# custom_field_product_slf.yaml
source:
  kind: document
  pre:
    markdown:
      front_matter: {exclude_text_fields: ['*'], on_missing: warn}
      heading_metadata: {header_from: context_path, exclude_text_fields: ['*']}
      text_fence: {enable: true, langs: ['', text], min_hangul_ratio: 0.3}
      sections:
        after_heading: '## 원문 전사'
        exclude: ['## 문서 개요', '## 핵심 키워드', '## 내용 색인', '## 원문*쪽-목차']
```

#### `alias` — 원천 이름으로 값 찾기

값이 담긴 원천 이름(엑셀 머리글, JSON key, front matter 키)을 적습니다. 여러 개면 앞에 적은 것을 먼저 찾습니다. 원본마다 이름이 다르면 모두 적습니다.

```yaml
# custom_field_term_ifp.yaml
  DEFINITION:
    alias: [설명, 정의·설명, 정의 설명, 정의]
```

- 필드 이름 자체도 첫 번째 별칭입니다. `code: {default: x}`만 적어도 원천의 `code` 값을 찾습니다.
- 대소문자·공백·`_-./`·전각/반각 차이는 무시하고 비교합니다(정확히 같은 이름을 먼저 찾음). document 의 front matter 는 정확히 같은 키만 찾습니다.
- 경로로 해석하지 않습니다. `detail.htmlText`가 아니라 `htmlText`만 적습니다.


| kind     | 찾는 범위                                     | 같은 이름이 여러 곳에 있을 때                   |
| -------- | ----------------------------------------- | ----------------------------------- |
| rows     | 머리글 행(자동 판정), 시트 이름 `sheet_name`, 표 제목 `title` | 실제 머리글 > 시트·표 제목, 같은 곳이면 적은 순서        |
| records  | 레코드 안 어느 깊이든                              | **얕은 쪽이 우선**, 같은 깊이면 적은 순서           |
| sections | 문서 루트의 값만(하위 객체 안은 찾지 않음)                 | 적은 순서                               |
| document | front matter 최상위 키                        | 적은 순서                               |


- 객체(`{…}`)는 값이 아니라 더 들어갈 구조로 보므로 `alias`만으로는 `null`이 됩니다. 객체를 그대로 받으려면 `raw: true`를 씁니다.
- rows 에서 `require`에 넣은 필드의 머리글이 표에 아예 없으면 요청이 실패합니다(`필수 Excel 컬럼 매핑 실패`).

#### `alias: [$file]` · `$h1` — 파일명·첫 제목에서 가져오기

- `$file`: 입력 파일명을 원천 값으로 씁니다. 다른 이름과 함께 적을 수 없고, 필요한 부분은 `regex_extract`로 잘라냅니다(records·document·html). 패턴이 맞지 않으면 `null`이 되고 경고가 남습니다.
- `$h1`: Markdown 문서의 첫 `# 제목`입니다. 다른 이름과 함께 적어 순서대로 고릅니다(document).

```yaml
# custom_field_news_ifp.yaml — TD00008415_d_5199.html.json → TD00008415
  BIZ_ID:
    alias: [$file]
    transform: {name: regex_extract, pattern: '^(TD\d+)'}
    default: null
# custom_field_product_slf.yaml — front matter 의 title, 없으면 첫 # 제목
  PRODUCT_NM:
    alias: [title, $h1]
    transform: [{name: regex_sub, pattern: '\s*상품요약서$', repl: ''}]
```

#### `select` · `attr` — CSS selector 로 가져오기 (html)

`select`는 CSS selector 이며, 처음 일치한 요소의 내용을 평문으로 가져옵니다(표는 행·열 구조 유지). 값이 속성에 있으면 `attr`을 함께 적습니다. 찾지 못하면 `null`과 경고가 남고, 주석(`<!-- -->`) 안 요소는 찾지 않습니다.

```yaml
# custom_field_news_ifp.yaml
  CUSTOM_TITLE: {select: .new-banner-headline}
  CATEGORY: {select: .newsletter-article-wrap, attr: newsletter-title}   # → 이슈산책
```

`select` 필드에도 `default`·`values`·`transform`을 함께 쓸 수 있습니다. 다만 `template`·`pack`의 재료로는 쓸 수 없습니다(기동 실패).

#### `const` · `default` — 고정값과 기본값

- `const`: 원천 값이 있어도 항상 이 값을 씁니다. 원천에 없는 고정값(회사 코드 등)에 씁니다. `alias`와 함께 적으면 `alias`는 효과가 없습니다.
- `default`: 원천 값이 비었을 때(`null`·빈 문자열)만 채웁니다. `default: null`은 "원천에 없어도 이 컬럼을 `null`로 출력"한다는 표시입니다.

```yaml
# custom_field_cs_slf.yaml
  GROUP_C: {const: SLF}
  CS_CTGR_L2:
    alias: [category2, 중분류, 분류(중)]
    default: null
```

#### `values` — 여러 표기를 표준 코드로 통일

`표준값: [별칭, …]` 형태로 적습니다. 표준값 자신도 별칭이며 대소문자·공백·구분자 차이는 무시합니다. 같은 별칭을 두 표준값에 적으면 기동이 실패합니다.

```yaml
# custom_field_event_ifp.yaml
  GROUP_C:
    alias: [mnmFncoCd, 회사명]
    default: IFP
    values:
      IFP: [0, "00", 모니모]
      HPP: [1, "01", 삼성카드, 카드]
      SLF: [2, "02", 삼성생명, 생명]
```

결과: `생명` → `SLF`. 목록에 없는 값(`카드사`)은 **바꾸지 않고 그대로 적재**하며 경고(`values 미등록 값 … GROUP_C='카드사'`)만 남깁니다. 코드 컬럼이면 경고 로그를 확인합니다.

#### `keep` — 목록 값 줄이기 (rows·records)

목록 값에서 적은 값만 원천 순서대로 남깁니다. 단일 값도 원소 1개짜리 목록으로 적재합니다. 남은 값이 없으면 **그 건을 적재하지 않습니다**. `keep: []`는 줄이지 않습니다.

```yaml
# custom_field_shop_hpp.yaml
  SHOP_IDS:
    alias: [shop_ids]
    keep: [S000000293, S000025345, S000000389]
    transform: [{name: to_json, key: shop_ids}]
```

결과: `keep: [A01, b02]`이면 `a01` → `["A01"]`, `["B02", "C"]` → `["b02"]`, `Z` → 그 건 제외. 파일의 모든 건이 빠지면 오류 없이 빈 결과와 경고로 끝납니다. LLM 이 만드는 필드(`llm.out`)에는 쓸 수 없습니다.

#### `transform` — 값 변환

이름 하나, `{name: …, 인자: …}`, 또는 그 목록(순서대로 적용)으로 적습니다. 변환기 목록은 [A.3](#a3-transform-11종)에 있습니다.

```yaml
# custom_field_product_slf.yaml — "2025-12-1 ~ 진행중" → VALID_TO=99991231
  VALID_TO:
    alias: [sales_end_date, sales_period, version]
    transform:
    - {name: regex_extract, pattern: '([^~]*)$'}               # "~" 뒤만 남김
    - {name: date_int, on_empty: 99991231, on_error: 99991231}  # 날짜가 아니면 99991231
```

#### `template` — 여러 필드를 이어 새 값 만들기

다른 필드 값을 `{{필드명}}` 자리에 넣습니다. 빈 자리는 빈 문자열이 되고, 결과가 비면 `null`입니다. 원천에 ID 가 없을 때 `hash`와 함께 결합 키를 만듭니다.

```yaml
# custom_field_cs_ssf.yaml
  BIZ_ID:
    template: "{{CS_CTGR_L1}}|{{CS_CTGR_L2}}|{{CS_CTGR_L3}}|{{CUSTOM_TITLE}}|{{CONTENT}}"
    transform: {name: hash, prefix: SSF_CS_, length: 16}    # → SSF_CS_6a7063fd2d749c78
```

구분자(`|`)를 남겨야 `A||B`와 `A|B|`가 다른 코드가 됩니다. 재료 값이 바뀌면 코드도 바뀌므로 재적재 때 다른 `BIZ_ID`가 됩니다.

#### `compute` · `round` · `digits` — 계산식

다른 필드 값으로 숫자를 계산합니다. `template`은 글자를 잇고 `compute`는 숫자를 계산합니다.

```yaml
# custom_field_shop_hpp.yaml — 할인율(정수 %, 내림)
  DISCOUNT_RATE:
    compute: "DISCOUNT_AMT * 100 / PRICE_AMT"
    round: floor
```

- 식에는 `+ - * /`, 괄호, 부호, 숫자(`100`, `0.5`), 필드 이름만 씁니다(`{{ }}` 없이). `%`·`//`·`**`·함수는 기동 실패입니다.
- `round`는 `floor`(내림)·`trunc`(0 쪽 버림)·`half_up`(사사오입)·`half_even`(가까운 짝수) 중 하나이며, 생략하면 반올림하지 않습니다. `digits`는 소수 자릿수(0~12)이고 `round`와 함께만 씁니다.
- 참조한 값이 비었거나 숫자로 읽을 수 없거나(`"25,000"`·`"25000원"` 포함) 0으로 나누면 결과는 `null`입니다. 쉼표·단위가 든 원천은 먼저 그 필드에 `to_int`를 겁니다.
- `compute` 필드에는 `round`·`digits`·`meta` 말고 다른 키(`alias`·`transform` 등)를 함께 적을 수 없습니다.
- `template`·`seq`·`pack` 필드와 rows·records·sections 의 `llm.out` 필드는 계산 시점에 값이 없으므로 식에 쓸 수 없습니다(기동 실패). `compute` 필드끼리는 적은 순서와 관계없이 참조할 수 있습니다.
- 결과: `PRICE_AMT="30000"`, `DISCOUNT_AMT="10600"`이면 35, `round: half_up, digits: 1`이면 35.3, `PRICE_AMT=0`이면 `null`.

#### `raw` — 객체를 값으로 받기 (records·sections)

원천의 객체(`{…}`)를 값으로 받습니다. 보통 `to_json`과 함께 JSON 컬럼에 담습니다. sections 에서는 루트의 객체만 받습니다.

```yaml
# custom_field_shop_hpp.yaml
  CATEGORIES:
    alias: [categories]
    raw: true
    default: null
    transform: [{name: to_json, key: categories}]
```

#### `collect` — 반복되는 key 모두 모으기 (records)

한 레코드 안에서 여러 번 나오는 key 의 값을 모두 모아 목록으로 만듭니다(같은 값은 한 번만). `alias`와 함께 쓸 수 없습니다.

```yaml
# custom_field_shop_hpp.yaml
  CATEGORY_NM:
    collect: [name]
    meta: false
```

결과: `items: [{serviceUrl: u1}, {serviceUrl: u2}]`에 `collect: [serviceUrl]` → `["u1", "u2"]`, 본문에는 `u1, u2`로 실립니다.

#### `seq` — 순번 매기기 (rows·records)

원천에 항목 번호가 없을 때 순번을 매깁니다. `filter`·`require`를 통과한 건에만 문서 전체(시트를 넘어)에 이어서 매깁니다. 키는 `prefix`(앞 글자), `width`(0 채움 자릿수), `start`(시작 번호, 기본 1)입니다.

```yaml
  ROW_NO: {seq: {prefix: "T-", width: 3}}     # T-001, T-002 …
```

재처리 때 순서가 바뀔 수 있으므로 `BIZ_ID` 같은 영구 식별자로 쓰지 않습니다.

#### `pack` — 여러 필드를 JSON 하나로 묶기

여러 필드를 JSON 객체 문자열 하나로 묶어 컬럼 하나에 담습니다. 값이 없는 키도 `null`로 남고, LLM 이 만든 필드도 담깁니다.

```yaml
# custom_field_product_hpp.yaml
  PRODUCT_ATTRS:
    pack: [FEE]            # FEE 는 llm 이 만드는 필드 → {"FEE": "국내전용 18,000원"}
```

본문(`body`)·`require`·`filter`에는 쓸 수 없고, `to_json`을 건 필드나 html 의 `select` 필드는 묶을 수 없습니다.

#### `meta: false` — 적재 컬럼에서만 빼기

값은 만들지만 청크 메타데이터(적재 컬럼)에는 싣지 않습니다. `template`·`pack`·`compute`의 재료, `filter`·`require` 조건, 본문 재료로만 쓰는 필드에 씁니다.

```yaml
# custom_field_shop_hpp.yaml — 적재용 JSON 과 본문용 목록을 나눔
  KEYWORDS:      {alias: [keywords], default: null, transform: [unique, {name: to_json, key: keywords}]}
  KEYWORDS_TEXT: {alias: [keywords], meta: false, transform: [unique]}
```

#### `require.fields` — 필수값


| kind     | 값이 비었을 때                                    | 원천에 그 이름이 아예 없을 때 |
| -------- | ------------------------------------------- | ----------------- |
| rows     | 그 행만 건너뜀(경고)                                | 요청 실패(머리글 없음)     |
| records  | 그 레코드만 건너뜀(경고)                              | 그 레코드만 건너뜀        |
| sections | `source.on_missing`에 따라 요청 실패(기본) 또는 0건     | 같음                |


```yaml
# custom_field_term_ifp.yaml
require:
  fields: [GROUP_C, TERM, TERM_NORM, DEFINITION]
```

`default`·`const`가 적용된 뒤에 판정합니다. document·html 에는 쓸 수 없고, `llm`·`pack` 필드도 쓸 수 없습니다.

#### `filter` — 값으로 건 거르기 (rows·records)

조건을 모두 만족하는 건만 남깁니다. 항목마다 `field`와 `in` 또는 `not_in` 중 하나를 적습니다. 비교는 `values`처럼 대소문자·공백 차이를 무시합니다.

```yaml
filter:
  - {field: DEL_YN, not_in: [Y]}             # 삭제 표시된 건 제외
  - {field: STATUS, in: [ACTIVE, PENDING]}
```

모든 건이 빠지면 오류 없이 빈 결과와 경고로 끝납니다. 거르는 데만 쓰는 필드는 `meta: false`로 둡니다.

#### `body` — 청크 본문 구성


| 키             | rows        | records     | sections  | document | html |
| ------------- | ----------- | ----------- | --------- | -------- | ---- |
| `fields`      | 선택          | 필수          | 선택(뜻 다름)  | ✗        | ✗    |
| `labels`      | ✔           | ✔           | ✔         | ✔        | ✔    |
| `split`       | ✔           | ✔           | ✗         | ✗        | ✗    |
| `repeat`      | ✔(split 일 때) | ✔(split 일 때) | ✗         | ✔        | ✔    |
| `once`        | ✗           | ✗           | ✔         | ✔        | ✔    |
| `mirror_to`   | ✗           | ✗           | ✗         | ✔        | ✔    |
| `merge_short` | ✗           | ✗           | ✗         | ✔        | ✔    |


✗ 는 적으면 기동이 실패합니다.

- **`fields`**: rows·records 의 본문을 만들 필드입니다. 적은 순서대로 줄바꿈으로 이으며 이 본문이 embedding 입력이 됩니다. 값이 JSON·HTML 이면 본문에는 평문으로 싣고, 목록은 `a, b`로 잇습니다. rows 에서 생략하면 그 행의 모든 칸을 잇고, records 는 필수입니다. 본문이 빈 레코드는 청크를 만들지 않습니다. sections 에서는 청크 앞에 실을 공통 필드를 고르는 스위치이며, 섹션 본문은 자동으로 만들어집니다.
- **`labels`**: 본문 줄을 `항목명: 값`으로 싣습니다. rows 는 labels 에 없는 필드에 `alias` 첫 값(엑셀 머리글)을 항목명으로 쓰고, records·sections 는 값만 싣습니다.
- **`split`**: `true`면 본문이 `chunk_size`를 넘는 건만 여러 청크로 나눕니다. 기본은 1건 = 청크 1개입니다.
- **`repeat`**: rows·records 는 나뉜 모든 청크 앞에 반복할 식별 필드입니다(`split: true`일 때만 동작). document·html 은 모든 청크 앞에 붙일 필드입니다.
- **`once`**: 첫 청크에만 한 번 싣는 필드입니다(작성일·연회비 등). 값은 모든 청크의 메타데이터에 실리므로 필터 검색은 모든 청크에서 됩니다.
- **`mirror_to`**: 청크 본문과 같은 값을 받을 필드입니다(본문 검색용 컬럼).
- **`merge_short`**: 본문(`HEADER:` 줄 제외)이 이 글자 수보다 짧은 청크를 이웃에 합칩니다.

```yaml
# custom_field_cs_slf.yaml (records)
body:
  fields: [CS_CTGR_L1, CUSTOM_TITLE, CONTENT]
  labels: {CS_CTGR_L1: 문의유형, CUSTOM_TITLE: 제목, CONTENT: 내용}
  split: true
  repeat: [CS_CTGR_L1, CUSTOM_TITLE]
# custom_field_product_slf.yaml (document)
body:
  once: [created_date]
  labels: {created_date: 출시일}
  merge_short: 200
```

흔한 실수: `llm`을 주석 처리하면서 그 출력 필드를 `body.fields`에 남겨 두면 경고 후 본문에서 빠집니다.

#### `llm` — LLM 으로 필드 만들기

원천에 없는 필드(요약, 연회비 등)를 LLM 으로 만듭니다. 목록이며 항목 하나가 호출 하나입니다.


| kind         | 호출 단위                     | 입력                                      |
| ------------ | ------------------------- | --------------------------------------- |
| rows·records | 건마다 1회                    | `in`에 적은 필드 값                           |
| sections     | 문서 1회, 결과를 모든 섹션에 복사      | `in`: 공통 필드, JSON key 이름(그 key 아래 섹션 본문) |
| document     | 문서 1회                     | 문서 본문(`{{raw_text}}`), `in`은 쓸 수 없음     |
| html         | 쓸 수 없음                    | —                                       |


| 키             | 설명                                                                                   |
| ------------- | ------------------------------------------------------------------------------------ |
| `out`         | 필수. 만들 필드. **프롬프트가 반환하는 JSON 키와 같아야 하며** 다르면 오류 없이 `null`. rows·records·sections 는 `fields`에 따로 선언하지 않음. document 는 LLM 이 값을 주지 않을 때의 기본값이 필요하면 `{default: …}`만 적어 선언할 수 있음 |
| `in`          | rows·records·sections 필수. LLM 에 넘길 필드                                                |
| `endpoint`    | `model_preset: default`처럼 모델 이름을 적음([A.6](#a6-모델-서빙-연결-설정))                        |
| `params`      | `max_tokens`(기본 1000)·`temperature`(0.0)·`timeout`(60초) 등                           |
| `prompt`      | `system`·`user`(또는 `system_file`·`user_file`로 같은 폴더의 파일), `variables`, `mode`(`strict` 기본 / `lenient`) |
| `parser`      | `{type: json}`(기본). 응답 형식이 다르면 `{type: python, …}`([예제 14](#예제-14-llm-응답-파서-product_hpp)) |
| `concurrency` | rows·records. 동시 호출 수(기본 4)                                                          |
| `on_error`    | rows·records. 호출 실패 시 `null`(그 필드만 비움) / `skip_record`(그 건 제외). 모니모는 `validation.checks.llm_call_failure: fail`이라 호출 실패 시 문서가 실패합니다 |


```yaml
# custom_field_product_hpp.yaml (sections, 문서 1회)
llm:
- out: [FEE]
  in: [feeUrl]                     # $.htmlList.feeUrl 섹션(연회비 표)을 입력으로
  endpoint: {model_preset: default}
  params: {max_tokens: 500, temperature: 0.0, timeout: 120}
  prompt:
    system: |
      … 키는 `FEE` 하나다 …
    user: |
      <fee>
      {{raw_text}}
      </fee>
```

```yaml
# document 예: 문서 제목을 LLM 으로 뽑아 모든 청크 앞에 붙임
schema: v2
source: {kind: document}
fields:
  TITLE: {default: null}
body:
  repeat: [TITLE]
  labels: {TITLE: 문서 제목}
llm:
  - out: [TITLE]
    endpoint: {model_preset: default}
    params: {temperature: 0.0, max_tokens: 1000, timeout: 60}
    prompt:
      system: '문서 제목을 TITLE 키의 JSON 객체로 반환하세요. 제목이 없으면 null을 반환하세요.'
      user: |
        다음 문서에서 제목을 추출하세요.
        {{raw_text}}
```

- document 프롬프트에 쓸 수 있는 변수는 `raw_text`, `full_text`, `filename`, `page_count`, `table_count` 등과 `prompt.variables`에 정의한 이름뿐이며, 그 밖의 `{{변수}}`는 기동 실패입니다(`prompt.mode: lenient`이면 통과).
- `require`·`keep`·`filter`에는 `out` 필드를 쓸 수 없습니다(LLM 호출 전에 적용되기 때문). rows·records 에서 LLM 값을 본문에 넣으려면 `body.fields`에, document 에서는 `body.repeat`·`once`에 추가합니다.

#### `table_text_description` — 이 문서 유형의 표 설명 설정

parse `config.yaml`의 텍스트 표 설명 설정([1.6](#16-파싱-옵션-configyaml))을 이 문서 유형에서만 덮어씁니다. 적은 키만 덮어쓰고 나머지는 공통 값을 씁니다. 요청 `params.table_text_desc`가 있으면 그 값이 우선합니다. 잘못 적으면 기동 실패가 아니라 경고 후 무시합니다.


| 키                            | 설명                                    |
| ---------------------------- | ------------------------------------- |
| `enable`                     | 켜고 끔                                  |
| `skip.single_value_table`    | 값이 한 칸뿐이거나 데이터 행이 없는 표 제외             |
| `skip.nested_table`          | 다른 표의 칸 안에 든 표 제외                     |
| `skip.duplicate_table`       | 앞선 표에 모든 행이 이미 실린 표 제외                |
| `skip.self_describing_table` | 제목이 있고 값이 문장인 작은 표 제외                 |
| `skip.long_text_table`       | 값 칸 평균 글자 수가 이 값 이상인 표 제외(`0`은 끔)     |
| `before_items` · `after_items` | 표 앞·뒤에서 문맥으로 가져올 본문 항목 수(기본 3·2)    |


```yaml
# custom_field_product_slf.yaml
table_text_description:
  skip:
    single_value_table: true
    nested_table: true
    duplicate_table: true
    self_describing_table: false
    long_text_table: 100
```

### A.3 transform 11종

여러 개를 목록으로 이어 붙이면 순서대로 적용됩니다. 인자가 있으면 `{name: ...}` 형태로 적습니다. 잘못된 이름·인자·정규식은 기동할 때 실패합니다.


| 이름              | 인자(기본값)                                         | 동작                                                                         | 예                                                    |
| --------------- | ----------------------------------------------- | -------------------------------------------------------------------------- | ---------------------------------------------------- |
| `date_int`      | `on_error`(`0`), `on_empty`(`0`)                | 날짜를 `YYYYMMDD` 정수로. `2026-07-01`·`26.07.01`·`20260713`·`260701`을 받음. `null`은 항상 `0`, 빈 문자열은 `on_empty`, 날짜가 아니면 `on_error` | `"26.07.01"` → `20260701`, `"진행중"` + `on_error: 99991231` → `99991231` |
| `normalize`     | —                                               | NFKC, 양끝 공백 제거, 연속 공백 1칸, 소문자화(중복 판정용)                                    | `" 해지  환급금 "` → `해지 환급금`                            |
| `to_text`       | —                                               | JSON·HTML·평문을 자동 판별해 표·목록을 살린 평문으로                                         | `<b>봄</b> 이벤트` → `봄 이벤트`, HTML 표 → 마크다운 표             |
| `regex_sub`     | `pattern`(필수), `repl`(`""`)                     | 정규식 치환                                                                     | `pattern: '<[^>]+>'` → 태그 제거                         |
| `regex_extract` | `pattern`(필수), `group`(`1`), `on_error`(`null`) | 정규식 추출. 캡처 그룹이 없는 패턴은 `group: 0`                                          | `'^(TD\d+)'` → `TD00008415`                          |
| `to_int`        | `on_error`(`null`)                              | 정수 하나로. 쉼표·단위는 무시, 소수(`1.5`)나 숫자가 둘 이상(`3~5개`)이면 `on_error`                | `"18,000원"` → `18000`, `"3~5개"` → `null`             |
| `percent`       | —                                               | `"분자/분모"`를 백분율 정수(내림)로. 새 설정에는 `compute` 권장                               | `"10600/25000"` → `42`                               |
| `unique`        | —                                               | 목록에서 같은 값 제거(처음 순서 유지). 목록이 아니면 그대로                                       | `["a", "b", "a"]` → `["a", "b"]`                     |
| `hash`          | `length`(`16`), `prefix`(`""`)                  | SHA-1 16진 코드. 같은 값이면 항상 같은 코드                                             | `{prefix: EV_, length: 8}` → `EV_07460df1`           |
| `truncate`      | `length`(필수), `suffix`(`""`)                    | 길이 자르기(적재 컬럼 길이 맞춤, `suffix` 포함 길이)                                       | `{length: 2, suffix: "…"}`: `봄 이벤트` → `봄…`          |
| `to_json`       | `on_scalar`(`wrap`/`drop`), `key`(`value`)      | 항상 유효한 JSON 문자열로. 단일 값은 `wrap`이면 `{key: 값}`, `drop`이면 `null`                | `"abc"` + `key: kw` → `{"kw": "abc"}`                |


- `on_error`는 값이 있는데 변환하지 못했을 때 적용됩니다.
- `to_json`은 목록의 맨 뒤에만 두며, `body.fields`·`repeat`·`once`·`mirror_to`·`pack`의 재료로 쓸 수 없습니다. 본문에도 넣으려면 같은 `alias`로 평문 필드를 하나 더 둡니다(위 `meta: false` 예).
- 기본 변환기로 안 되는 변환은 `processor.py`에 등록해 씁니다([예제 6](#예제-6-사이트-전용-값-변환기-등록-event_ifp)).

```yaml
# 여러 변환 잇기: "10% 할인(최대 5,000원)" → 5000
  MAX_DISCOUNT_AMT:
    alias: [할인내용]
    transform:
      - {name: regex_extract, pattern: '최대\s*([\d,]+)원'}   # 숫자가 둘이라 to_int 만으로는 null
      - to_int
```

### A.4 kind 별 지원 범위와 오류 메시지 이름

✔ = 지원, ✗ = 적으면 기동 실패, △ = 기동은 되지만 무시되거나 일부만 동작합니다.


| 기능                                                  | 설정 키                                                                               | rows      | records   | sections | document | html         |
| --------------------------------------------------- | ---------------------------------------------------------------------------------- | :---------: | :---------: | :--------: | :--------: | :------------: |
| 별칭                                                  | `alias`                                                                            | ✔         | ✔         | ✔ 루트만    | ✔ front matter | ✗ (`select`) |
| 파일명 · 첫 제목에서 가져오기                                   | `alias: [$file]` · `$h1`                                                           | ✗         | ✔ · ✗     | ✗        | ✔ · ✔    | ✔ · ✗        |
| 반복 key 전부 수집                                        | `collect`                                                                          | ✗         | ✔         | ✗        | ✗        | ✗            |
| 상수 · 기본값 · 값 표기 통일 · 값 변환 · 계산식 · 메타 제외             | `const` · `default` · `values` · `transform` · `compute` · `meta: false`           | ✔         | ✔         | ✔        | ✔        | ✔            |
| 필드 결합 · JSON 묶기                                     | `template` · `pack`                                                                | ✔         | ✔         | ✔        | ✔        | △¹           |
| 객체를 값으로 받기                                          | `raw`                                                                              | ✗         | ✔         | ✔ 루트만    | ✗        | ✗            |
| 순번 매기기 · 목록 값 줄이기 · 값으로 거르기                         | `seq` · `keep` · `filter`                                                          | ✔         | ✔         | ✗        | ✗        | ✗            |
| 필수값                                                 | `require.fields`                                                                   | ✔ 건별      | ✔ 건별      | ✔ 문서 전체  | ✗        | ✗            |
| 레코드 배열 위치                                           | `source.records_at`                                                                | ✗         | ✔         | ✗        | ✗        | ✗            |
| 찾지 못할 때 정책                                          | `source.on_missing`                                                                | ✗         | ✔         | ✔        | ✗        | ✗            |
| 여러 건 합치기                                            | `source.merge_rows`                                                                | ✔         | ✔         | ✗        | ✗        | ✗            |
| 처리 대상 시트                                            | `source.sheets`                                                                    | ✔         | ✗         | ✗        | ✗        | ✗            |
| 섹션 표시 이름 · 서브트리 제외                                  | `source.sections` · `source.ignore_keys`                                           | ✗         | ✗         | ✔        | ✗        | ✗            |
| Markdown 전처리                                        | `source.pre.markdown`                                                              | △ 무시      | △ 무시      | △ 무시     | ✔ `.md`만  | △ `.md`만     |
| 도형 마커 줄을 제목으로 · JSON 안 본문 꺼내기                     | `source.pre.marker_headings` · `source.pre.json`                                   | △ 무시      | △ 무시      | △ 무시     | ✔        | ✔            |
| 구분자 텍스트 원천                                          | `source.pre.delimited`                                                             | △ 무시      | ✔         | △ 무시     | △ 무시     | △ 무시         |
| 필드별 LLM 생성                                          | `llm`                                                                              | ✔ 행별      | ✔ 레코드별    | ✔ 문서 1회  | ✔ 문서 1회  | ✗            |
| doc\_type 별 표 설명 덮어쓰기                               | `table_text_description`                                                           | ✔         | ✔         | ✔        | ✔        | ✔            |


¹ html 에서 `select`로 만든 필드는 `template`·`pack`의 재료로 쓸 수 없습니다. `const`·`default`·`$file`·`compute` 필드만 재료가 됩니다. `body` 키의 지원 범위는 위 `body` 표에 있습니다.

**기동 실패 로그를 읽을 때.** 오류 메시지에는 설정 키 대신 다음 내부 이름이 나올 수 있습니다.


| 설정 키                                                                    | 오류 메시지의 이름                                                                                      |
| ----------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| `alias` · `alias: [$file]` · `select`                                   | rows `column_map` · records `key_map` · sections `shared_fields` · document `front_matter_map`, `file_fields` · `select_map` |
| `const` · `default` · `values` · `transform` · `template`               | `constants` · `defaults` · `value_map` · `transforms` · `derive`                                |
| `collect` · `raw` · `seq` · `meta: false`                               | `collect_key_map` · `raw_fields` · `sequence` · `meta_include`                                  |
| `require.fields` · `llm`                                                | `required`(sections 는 `required_shared_fields`) · `llm_fields`(document 는 `output_fields`·`system_prompt` 등) |
| `body.fields` · `labels` · `repeat` · `once` · `mirror_to` · `merge_short` | `text_fields` · `field_labels` · `chunk_prefix_fields` · `first_chunk_fields` · `body_fields` · `short_chunk_size` |
| `source.records_at` · `on_missing` · `merge_rows` · `pre.json.body_from` | `records` · `missing_policy` · `row_merge` · `json.text_fields`                                  |



### A.5 요청 params

적재 workflow 가 parse·chunk activity 를 부를 때 인자의 `params`에 요청별 값을 담습니다. 파싱과 청킹은 별도 호출이므로 `params.doc_type`도 각각 실려야 합니다([2.1](#21-청킹-단계-수정이-필요한-경우)). 스튜디오 단건 실행에서는 화면에서 지정합니다.

`params`는 config.yaml보다 우선하며 그 호출에만 적용됩니다.


| activity | 자주 쓰는 `params` 키                                                                                                                                                                                                                                |
| -------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| parse    | `doc_type`, `toc`, `img_desc`, `chart_desc`, `table_desc`, `table_refine`, `table_text_desc`, `ocr_mode`, `doc_summary`, `save_images`, `use_hwp_sdk`                                                                                           |
| chunk    | `doc_type`, `chunk_size`, `chunk_mode`, `include_chunk_header`, `chunk_overlap`, `character_chunk_overlap`, `table_as_chunk`, `export_to_html`, `table_format`, `compact_tables`, `table_row_serialization`, `text_cleanup`, `short_chunk_size` |
| 공통       | `llm_cache`, `workflow_id`(pipeline 워커가 넣습니다), `error_policy`, `request_deadline` — 동작 조건은 아래 표                                                                                                                                                 |


- `chunk_overlap`은 `elements` 형식의 문자 기반 분할(행·레코드 단위 유형의 긴 레코드 분할 포함)에만, `character_chunk_overlap`은 `chunk_mode`가 `character`일 때만 적용됩니다.
- 0/1 플래그 형태의 키는 `0`/`1`과 `true`/`false`를 모두 받습니다.
- 로그 수준은 config.yaml의 `common.log_level`로만 정합니다. `params`의 `log_level`은 반영되지 않습니다.
- `table_desc`는 이미지 표 설명, `table_text_desc`는 텍스트 표 설명의 스위치입니다. 모니모 설정에서 켜져 있는 것은 텍스트 표 설명이므로, 호출별로 표 설명 LLM 호출을 끄려면 `table_text_desc: 0`을 사용합니다.

다음 세 키는 동작 조건이 따로 있습니다.


| 키                  | 값                    | 동작                                                                                                                                                                                      |
| ------------------ | -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `error_policy`     | `strict` / `lenient` | 기본 `lenient`. 보강 단계 예외를 `strict`는 실패로, `lenient`는 경고 후 계속 처리합니다. 훅 예외와 파싱 실패에는 적용되지 않습니다. LLM 호출 실패는 모니모 설정 `validation.checks.llm_call_failure: fail` 이 요청 값과 관계없이 실패로 처리합니다(`lenient` 로 해제 불가) |
| `request_deadline` | 양수 초                 | 워커와 단건 실행의 처리 시간 제한. 넘기면 `type: timeout`으로 실패합니다(재시도 대상)                                                                                                                                |
| `llm_cache`        | `0` / `1`            | 파싱 단계의 LLM 응답 캐시. 실행 환경에 캐시 저장소가 설정되어 있고 `params.workflow_id`가 함께 전달될 때만 동작하며, 아니면 경고 없이 캐시를 쓰지 않습니다. 사용 가능 여부는 담당자에게 확인합니다                                                             |


### A.6 모델 서빙 연결 설정

activity 설정은 모델 접속 정보를 `model_preset: <이름>`으로 참조합니다. preset은 다음 세 층을 키 단위로 합쳐 만들며 뒤의 층이 우선합니다.


| 순서  | 층                                              | 내용                                 |
| --- | ---------------------------------------------- | ---------------------------------- |
| 1   | `resource/model_presets.yaml`                  | 표준 preset. 주소·키는 자리표시 값입니다         |
| 2   | `activities/<이름>/config.yaml`의 `model_presets` | 그 activity만의 조정(예: 시간 제한)          |
| 3   | 실행 환경의 모델 접속 파일                                | 모델 접속 실제 값. 담당자가 넣으며 바꿀 키만 적혀 있습니다 |


실제 접속 값은 담당자가 실행 환경에 넣으며, 바꿀 때는 담당자에게 요청합니다. 적용되면 `[model_preset] GENOS_MODEL_PRESETS_FILE 의 모델 preset 적용: <경로>` 로그가 남습니다.


| 용도                           | preset 이름                                                         |
| ---------------------------- | ----------------------------------------------------------------- |
| 문서 레이아웃 분석                   | `layout` (`endpoint`, `api_key`)                                  |
| 목차·메타데이터·문서 요약·텍스트 표 설명      | `default`                                                         |
| 이미지 설명·이미지 표 설명 / PPT 페이지 설명 | `image` / `page`                                                  |
| OCR                          | `ocr` (`ocr_endpoint`. 서빙 ID가 아니라 주소)                             |
| 음성 인식 / 민감정보 분류              | `whisper` (`url`) / `guardrail` (`url`, `workflow_id`, `api_key`) |


- 자리표시 값이 남으면 `모델 preset N개(…) 접속 정보가 비어 있음` 경고가 남고 처리는 계속됩니다. 경고에 나온 preset이 모두 사용하지 않는 기능용인지 확인합니다. 없는 preset 이름을 부르면 처리기 준비가 실패합니다.
- 사용하지 않는 기능은 끕니다. OCR은 기본이 `disable`(config.yaml 에 값 없음)이며 필요한 문서만 `params`의 `ocr_mode: "auto"`나 doc_type별 설정으로 켭니다. enrichment는 각 항목의 `enable: false`로 끕니다. PPT 페이지 설명(`formats.ppt.page_description`)은 기본으로 꺼져 있습니다.
- API 키는 비밀번호처럼 취급하고 문서·채팅·저장소에 쓰지 않습니다. 실제 값은 `resource/`나 activity 폴더에 쓰지 않습니다.

---

## 부록 B. processor.py 확장 지점

### B.1 수정 위치 한눈에 보기

`processor.py`는 설정(`params` → `config.yaml` → `custom_field_*.yaml`)으로 표현할 수 없을 때만 수정합니다. 설정으로 처리할 수 있는 작업을 코드로 구현하면 릴리스마다 다시 반영해야 합니다. 판단 기준은 [0.2](#02-문서-유형-추가-작업-순서)에 있습니다.


| 파일    | 수정 위치                                  | 하는 일                                     | 예제                                               |
| ----- | -------------------------------------- | ---------------------------------------- | ------------------------------------------------ |
| parse | `edit_input` 훅                         | 파싱 전에 원본 구조를 yaml 이 읽을 수 있는 구조로 정리      | [1](#예제-1-관계사별로-한-단계-더-중첩된-이벤트-목록-event_ifp) · [2](#예제-2-목록과-상세가-나뉜-이벤트-결합-event_ifp) · [3](#예제-3-원천-오류-응답을-재시도-없는-오류로-중단-event_ifp) · [4](#예제-4-앞뒤에-문자열이-붙은-json-읽기-cs_slf) · [5](#예제-5-엑셀-한-셀에-든-여러-용어를-행으로-나누기-term) |
|       | `ROUTES`                               | 확장자별 처리 경로 추가(새 확장자, [B.2](#b2-처리-흐름과-훅-호출-시점))            | —                                                |
|       | 파일 최상위 `tb.register_transform`       | yaml `transform`에서 부를 사이트 전용 값 변환기 등록    | [6](#예제-6-사이트-전용-값-변환기-등록-event_ifp)              |
|       | `CONFIG_BY_DOC_TYPE`                   | doc\_type 별로 파싱 옵션 변경                    | [7](#예제-7-doc_type-별-옵션-config_by_doc_type)       |
|       | `config_by_condition(job)`             | doc\_type 이 아닌 조건으로 파싱 옵션 변경             | [8](#예제-8-조건부-옵션-config_by_condition)              |
|       | `edit_document(job, doc)` 훅            | 파싱된 문서에서 LLM 호출 전에 일부 항목 제외·수정          | [9](#예제-9-llm-호출-전에-특정-섹션의-표-제외-product_slf--product_ssf) |
|       | `edit_output` 훅                        | 응답 직전 결과 수정, 모든 청크에 같은 값 추가             | [10](#예제-10-모든-청크에-공통-값-추가-edit_output)              |
| chunk | `CONFIG_BY_DOC_TYPE` · `config_by_condition(job)` | doc\_type·조건별로 청킹 옵션 변경             | [7](#예제-7-doc_type-별-옵션-config_by_doc_type)       |
|       | `edit_input` 훅                         | 청킹 전에 파싱 결과 정리                          | —                                                |
|       | `edit_chunk` 훅                         | 청크 하나씩 본문 수정·제외·필드 추가                   | [11](#예제-11-청크마다-섹션-이름-필드-추가-product_slf--product_ssf) · [12](#예제-12-공통-꼬리-문구-제거와-내부용-답변-제외-cs_) |
|       | `edit_output` 훅                        | 청크 전체를 비교해 제외·정렬                        | [13](#예제-13-같은-본문-청크-중복-제거-faq_ifp)                     |
|       | `GenOSVectorMeta`                      | 적재 컬럼(필드) 선언과 타입 검사                     | [11](#예제-11-청크마다-섹션-이름-필드-추가-product_slf--product_ssf) |
| 규칙 파일 | `llm` 항목의 `parser: {type: python}`    | LLM 응답을 직접 해석                           | [14](#예제-14-llm-응답-파서-product_hpp)                  |


위 위치 밖의 메소드(`__call__`, `route_*`, `_`로 시작하는 메소드)는 처리 순서와 설정 적용을 담당하므로 수정하지 않습니다. 청킹 `processor.py`의 그 밖의 클래스 상수(`ROW_CATEGORIES`, `CHUNK_HEADER_PREFIX` 등)는 담당자와 협의한 뒤 바꿉니다. 전처리기 처리 코드(activity 폴더 밖의 코드)도 직접 수정하지 않고 담당자에게 훅 추가를 요청합니다.

### B.2 처리 흐름과 훅 호출 시점

```
파싱   요청 -> 확장자 판정 -> doc_type별 설정 -> ROUTES -> 입력 읽기 -> [edit_input] -> 파싱
            -> 문서 경로(pdf·hwp·docx·html·md 등): [edit_document] -> enrichment(LLM) -> [edit_output] -> 응답
            -> 행·레코드 경로(엑셀·JSON 매핑): 값 추출·LLM 필드 생성 -> 표 설명(LLM) -> [edit_output] -> 응답
청킹   파싱 결과 -> 형태 판별 -> doc_type별 설정 -> [edit_input] -> 분할 -> [edit_chunk] (청크마다)
            -> 민감정보 마스킹·text_cleanup -> 청크 필드 조립 -> [edit_output] -> 응답
```

- 파싱 `edit_input`은 JSON·엑셀·CSV·Markdown·HTML 처럼 내용을 읽어 넘기는 형식에서는 위 순서대로 읽은 뒤 호출됩니다. pdf·hwp 처럼 파일 경로를 넘기는 형식에서는 `ROUTES`보다 먼저 호출됩니다.
- 확장자만 다르고 내용은 기존 형식과 같으면 parse `config.yaml`의 `formats.extension_aliases`에 추가합니다([1.6](#16-파싱-옵션-configyaml)). 내용을 기존 형식으로 바꿔야 하면 `ROUTES` 맨 앞에 그 확장자를 등록하고 `edit_input`에서 `ext` 조건으로 변환하며, 필요하면 담당자에게 문의합니다.

### B.3 CONFIG_BY_DOC_TYPE 과 config_by_condition

특정 doc\_type 에만 다른 옵션을 쓰려면 `CONFIG_BY_DOC_TYPE`에, doc\_type 만으로 구분할 수 없는 조건(파일 크기, 요청 파라미터 등)은 `config_by_condition(job)`에 정의합니다. 작성 예는 [예제 7](#예제-7-doc_type-별-옵션-config_by_doc_type)·[예제 8](#예제-8-조건부-옵션-config_by_condition)에 있습니다.

- 우선순위는 `config.yaml` → `CONFIG_BY_DOC_TYPE` → `config_by_condition()` → 요청 `params` 순서이며 뒤에 올수록 우선합니다.
- 키에 쓰는 doc\_type 은 parse activity 에 등록된 이름이어야 합니다. 청킹의 `CONFIG_BY_DOC_TYPE`은 받은 doc\_type 문자열을 그대로 비교하므로 공백 없는 소문자로 넘깁니다.
- 값의 키는 설정 경로의 점 표기 또는 같은 뜻의 요청 파라미터 이름입니다. 자주 쓰는 키는 다음과 같습니다.
  - 파싱: `table_text_desc`(텍스트 표 설명), `enrichment.table_description.enable`(`table_desc`, 이미지 표 설명), `enrichment.image_description.enable`(`img_desc`), `enrichment.doc_summary.enable`(`doc_summary`), `enrichment.toc.enable`(`toc`), `ocr.ocr_mode`
  - 청킹: `chunking.chunk_size`, `chunking.chunk_mode`, `chunking.character.chunk_overlap`, `chunking.recursive.chunk_overlap`, `chunking.short_chunk_size`
- 지원하지 않는 점 표기 키는 경고 후 건너뛰고, 점이 없는 이름은 오타여도 경고 없이 무시될 수 있습니다. 모델 연결·프롬프트·`min_chunk_size`처럼 기동할 때 읽는 값은 `config.yaml`에서 바꿉니다.
- `config_by_condition`은 바꿀 것이 없으면 빈 dict(`{}`)를 반환합니다.

### B.4 훅 메소드


| 파일    | 훅                                                          | 호출 시점                  | 받는 것                                                    | 반환                         |
| ----- | ---------------------------------------------------------- | ---------------------- | ------------------------------------------------------- | -------------------------- |
| parse | `edit_input(ext, doc_type, data, work_dir=None, **kwargs)` | 파싱 전                   | 아래 표                                                    | 정리한 `data`                 |
|       | `edit_document(job, doc)`                                  | 파싱 후, LLM enrichment 전 | `DoclingDocument` 객체                                    | `doc` (`None`이면 그대로)       |
|       | `edit_output(ext, doc_type, result, **kwargs)`             | 응답 직전                  | 응답 dict                                                 | `result`                   |
| chunk | `edit_input(kind, data, **kwargs)`                         | 청킹 전                   | `kind=="parse"`이면 `list[dict]`, `"docling"`이면 직렬화된 dict | 정리한 `data`                 |
|       | `edit_chunk(text, info, **kwargs)`                         | 청크 1건마다                | 본문 str과 `info` dict                                     | 새 본문 · `None`(그대로) · `tb.DROP`(제외) |
|       | `edit_output(vector_metas, **kwargs)`                      | 응답 직전                  | `GenOSVectorMeta` 목록                                    | 목록                         |


| 파싱 `edit_input`의 입력 형식 | `ext`와 `data`                                         | `work_dir` |
| --------------------- | ---------------------------------------------------- | ---------- |
| JSON·JSONL             | `.json`, dict/list. JSON 으로 읽지 못한 파일과 `.jsonl` 파일은 원문 str | `None`     |
| 엑셀·CSV                | `.xlsx`(CSV·XLSM 포함), `{시트명: [[셀, …], …]}`(병합 셀은 펴진 상태) | 제공         |
| Markdown·HTML          | 해당 확장자와 원문 str                                       | `None`     |
| 그 밖의 파일(pdf·hwp 등)     | 확장자와 파일 경로 str                                       | 제공         |


**공통 규칙**

1. 훅은 모든 문서에 호출됩니다. 첫 줄에서 doc\_type 으로 대상을 제한하고, 대상이 아니면 받은 값을 그대로 반환합니다. 파싱 훅의 `doc_type`은 소문자로 정규화되어 있고, 청킹 훅은 `tb.normalize_doc_type(kwargs.get("doc_type"))`로 비교합니다.
2. 바꿀 때는 새 dict·list·문자열을 만들어 반환합니다. 엑셀·Markdown·HTML·파일 경로는 받은 객체를 고쳐 그대로 반환하면 "변경 없음"으로 보고 원본을 씁니다.
3. 요청 파라미터는 `**kwargs`로 받습니다. `job`은 `config_by_condition(job)`·`edit_document(job, doc)`에만 전달되며(`job.doc_type`, `job.params`, `job.file_path` 등), 요청별 값을 `self`에 저장하지 않습니다.
4. 외부 호출은 `async def`와 비동기 클라이언트로 하고, 동기 I/O는 `await asyncio.to_thread(...)`로 실행합니다.
5. 훅 안에서 쓰는 `tb`(toolbox)와 `GenosServiceException`은 파일 상단에 이미 import 되어 있습니다. `json`·`re`·`os` 같은 표준 모듈은 필요하면 상단에 추가합니다.

**청킹 `edit_chunk`의 `info`**


| `info` 키         | 값                                                                                                        |
| ---------------- | -------------------------------------------------------------------------------------------------------- |
| `kind`           | `"docling"`(문서) · `"row"`(레코드/표 행) · `"text"`(그 밖)                                                       |
| `page` · `index` | 페이지, 0부터 시작하는 분할 순번                                                                                      |
| `headings`       | 문서 단위 유형의 섹션 경로 목록. 각 항목은 `"문서 제목 > 섹션"`처럼 ` > `로 이은 문자열이고, 짧은 섹션이 합쳐진 청크는 항목이 여러 개입니다. `None`일 수 있으므로 `info.get("headings") or []`로 읽습니다 |
| `metadata`       | 문서 또는 레코드 메타데이터. 복사한 값이므로 고쳐도 저장되지 않습니다                                                                  |
| `fields`         | 이 청크에만 실을 값                                                                                              |


`text`는 접두와 `HEADER:` 줄이 붙은 뒤의 본문입니다. `edit_chunk`에서 바꾸거나 뺀 청크는 통계(`n_char` 등)와 순번이 자동으로 다시 계산됩니다. `edit_output`에서 바꿨다면 `tb.refresh_stats(vector_metas)`(본문만 바꿨으면 `reindex=False`)를 호출합니다.

### B.5 값 변환기와 LLM 응답 파서

설정에서 이름으로 부르는 확장 지점은 두 가지입니다.

- **값 변환기.** 파싱 `processor.py` 최상위(클래스 밖)에서 `tb.register_transform("이름", 함수)`로 등록하고, 규칙 파일의 `transform:`에서 이름으로 부릅니다. 함수는 값 하나를 받아 값 하나를 반환합니다. 등록하지 않은 이름을 쓰면 기동이 실패합니다. 기본 변환기 이름은 쓰지 않습니다. 인자를 받는 변환기(`regex_sub`·`regex_extract`·`hash`·`to_int`·`truncate`·`to_text`·`to_json`)와 같은 이름은 기동이 실패하고, `date_int`·`normalize`·`percent`·`unique`와 같은 이름으로 등록하면 기본 변환기를 대체해 모든 문서 유형의 변환 결과가 바뀝니다. [예제 6](#예제-6-사이트-전용-값-변환기-등록-event_ifp)
- **LLM 응답 파서.** 모델 응답이 기본 해석(JSON 객체)과 다르면 규칙 파일 `llm` 항목에 `parser: {type: python, file: <파일>, callable: <함수>}`를 지정하고, 같은 폴더에 그 파일을 둡니다. 함수는 응답 문자열을 받아 dict 를 반환합니다. [예제 14](#예제-14-llm-응답-파서-product_hpp)

### B.6 청크 메타데이터 추가


| 추가 대상           | 수정 위치                                                     | 비고                                        |
| --------------- | --------------------------------------------------------- | ----------------------------------------- |
| 문서의 모든 청크에 같은 값 | 파싱 `edit_output`에서 `tb.set_chunk_metadata(result, {...})` | `result["metadata"]`에 직접 쓰면 청크에는 실리지 않습니다. [예제 10](#예제-10-모든-청크에-공통-값-추가-edit_output) |
| 청크마다 다른 값       | 청킹 `edit_chunk`에서 `info["fields"][...]`                   | 본문·통계·순번 필드 이름을 쓰면 청킹이 실패합니다. [예제 11](#예제-11-청크마다-섹션-이름-필드-추가-product_slf--product_ssf) |
| 적재 컬럼으로 선언      | 청킹 `processor.py`의 `GenOSVectorMeta`                      | 선언하면 타입까지 검사합니다. 선언하지 않아도 실립니다            |


`tb.set_chunk_metadata`에 `tb.FIRST_CHUNK_FIELDS_KEY: ["필드명"]`을 함께 넣으면 그 필드를 첫 청크 본문에만 붙입니다. 추가한 필드가 적재 DB 컬럼으로 들어가는지는 적재 매핑과 컬럼을 확인합니다([부록 C.2](#c2-청크-출력-스키마)).

### B.7 제한 사항과 오류 처리


| 하지 않을 것                                                                      | 이유                                                                                                                                                  |
| ---------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| `processor.py`끼리 import                                                      | activity별 독립 실행과 교체가 어려워집니다                                                                                                                         |
| `self`에 요청 상태 저장                                                             | 인스턴스는 워커 프로세스마다 activity당 1개이며 동시 작업이 함께 씁니다                                                                                                        |
| 전처리기 처리 코드나 docling 수정                                                       | 릴리스 갱신에서 사라지거나 wheel로 설치되어 수정할 수 없습니다                                                                                          |
| 파싱 결과 element의 기본 키 삭제·이름 변경                                                 | 청킹이 이 키에 의존합니다                                                                                                                                      |
| rows·records·sections에서 예약 필드(`title`·`created_date`·`appendix` 등)와 같은 필드 이름 | 설정 로딩에서 거부되거나, 훅에서 넣은 값이 덮어써질 수 있습니다([부록 C.2](#c2-청크-출력-스키마)). document의 front matter를 `created_date`로 매핑하는 것은 지원합니다([예시 E](#예시-e-마크다운-문서-product_slf)) |


훅에서 예외를 발생시키면 그 문서의 파싱 또는 청킹 전체가 실패합니다(`error_policy`는 훅에 적용되지 않습니다). `processor.py` 상단에 import된 `GenosServiceException`을 사용합니다.

```python
raise GenosServiceException(
    error_code="1",
    error_msg="event_ifp 원천 응답 오류: resultCode=9999",   # 첫 줄에 대상과 결과
    error_type="permanent",      # transient / permanent / timeout: 재시도 여부 결정
)
```

같은 입력이면 늘 실패하는 오류는 `error_type="permanent"`로 지정해야 재시도하지 않습니다. 원천 시스템 점검처럼 다시 받으면 해결되는 경우는 `"transient"`로 둡니다([부록 C.3](#c3-activity-결과와-오류)). 일부 항목만 실패를 허용하려면 예외 대신 해당 항목만 제외하고 경고 로그를 남깁니다.

### B.8 사용 예제

모니모 doc\_type 과 실제 원본 형태를 기준으로 한 예제입니다. 모든 예제는 기본 `processor.py`에 붙여 그대로 동작합니다(예제 14는 응답 해석까지만 확인). 코드의 `...`는 기존 코드를 그대로 둔다는 뜻입니다. 한 훅에 여러 예제를 넣을 때는 `if` 분기를 이어 붙이고 마지막에 한 번만 `return data`(청킹 `edit_chunk`는 `return None`)를 둡니다.

#### 예제 1. 관계사별로 한 단계 더 중첩된 이벤트 목록 (event_ifp)

**상황.** 규칙 파일은 `source.records_at: eventList`로 레코드를 찾고 각 필드를 `alias`로 레코드 안에서 찾습니다. 그런데 원본이 관계사별로 한 단계 더 중첩되어 들어왔습니다.

```json
{"companyList": [{"mnmFncoCd": "1", "eventList": [{"cmpId": "E01", …}, …]},
                 {"mnmFncoCd": "3", "eventList": [ … ]}]}
```

첫 배열의 이벤트만 청크가 되고, `mnmFncoCd`가 레코드 밖에 있어 `GROUP_C`가 모두 기본값이 됩니다. 오류가 나지 않으므로 결과를 확인해야 알 수 있습니다.

**수정 위치.** 파싱 `edit_input`.

```python
class DocumentProcessor(ParserCore):
    ...
    def edit_input(self, ext, doc_type, data, work_dir=None, **kwargs):
        if (ext == ".json" and doc_type == "event_ifp"
                and isinstance(data, dict) and "companyList" in data):
            return {"eventList": [                       # records_at 이 찾도록 eventList 키로 반환
                {**event, "mnmFncoCd": company.get("mnmFncoCd")}   # 부모 값을 레코드마다 넣음
                for company in data["companyList"]
                for event in company.get("eventList") or []
            ]}
        return data
```

**결과.** 모든 관계사의 이벤트가 청크가 되고, `GROUP_C`가 관계사마다 맞게 실립니다.

#### 예제 2. 목록과 상세가 나뉜 이벤트 결합 (event_ifp)

**상황.** 목록(`eventList`)과 상세(`detailList`)가 `cmpId`로만 연결되어 들어왔습니다. 상세 값이 레코드에 없어 청크 본문에 제목만 남습니다.

**수정 위치.** 파싱 `edit_input`. 예제 1과 함께 쓰면 마지막 `return data` 앞에 이 분기를 추가합니다.

```python
        if (ext == ".json" and doc_type == "event_ifp"
                and isinstance(data, dict) and "detailList" in data):
            detail = {d.get("cmpId"): d for d in data["detailList"]}
            return {**data, "eventList": [
                {**event, **detail.get(event.get("cmpId"), {})}   # 같은 cmpId 의 상세 값을 합침
                for event in data.get("eventList") or []]}
```

**결과.** 레코드마다 상세 값이 합쳐져 본문에 실립니다.

#### 예제 3. 원천 오류 응답을 재시도 없는 오류로 중단 (event_ifp)

**상황.** 이벤트 API 가 오류 응답 `{"resultCode": "9999", "eventList": []}`를 보내도 파일 형식은 정상이라 0건으로 성공합니다. 오류인지 실제로 이벤트가 없는지 구분할 수 없습니다.

**수정 위치.** 파싱 `edit_input`.

```python
class DocumentProcessor(ParserCore):
    ...
    def edit_input(self, ext, doc_type, data, work_dir=None, **kwargs):
        if ext == ".json" and doc_type == "event_ifp" and isinstance(data, dict):
            code = data.get("resultCode")
            if code not in (None, "0000"):
                raise GenosServiceException(
                    error_code="1",
                    error_msg=f"event_ifp 원천 응답 오류: resultCode={code}\n"
                              f"원천 시스템에서 정상 응답을 다시 받아 반입 필요",
                    error_type="permanent",   # 같은 입력이면 다시 실행해도 실패하므로 재시도하지 않음
                )
        return data
```

**결과.** 파싱이 실패하고 메시지 첫 줄이 `event_ifp 원천 응답 오류: resultCode=9999`로 남습니다.

**주의.** 메시지 첫 줄에 대상과 결과를 적습니다. 스튜디오 콘솔은 한 줄을 220자에서 자릅니다.

#### 예제 4. 앞뒤에 문자열이 붙은 JSON 읽기 (cs_slf)

**상황.** 원천 시스템이 JSON 앞에 `while(1);` 같은 보호 문자열을, 끝에 `[END]` 같은 표시를 붙여 보내 JSON 으로 읽히지 않습니다.

**수정 위치.** 파싱 `edit_input`. JSON 으로 읽지 못한 파일은 `data`에 원문 문자열이 들어옵니다. 파일 상단에 `import json`을 추가합니다.

```python
import json
...
class DocumentProcessor(ParserCore):
    ...
    def edit_input(self, ext, doc_type, data, work_dir=None, **kwargs):
        if ext == ".json" and doc_type == "cs_slf" and isinstance(data, str):
            start, end = data.find("{"), data.rfind("}")
            if start >= 0 and end > start:
                return json.loads(data[start:end + 1], strict=False)   # 바깥 객체만 잘라 읽음
        return data
```

**결과.** 앞뒤에 문자열이 붙은 원천(`while(1);\n{"faq_list": [...]}\n[END]`)도 정상 JSON 과 같이 레코드마다 청크가 됩니다.

**주의.**
- 정상 JSON 은 dict/list 로 들어오므로 `isinstance(data, str)` 조건으로 이 분기를 타지 않습니다.
- `.jsonl` 파일도 원문 str 로 들어옵니다. 이 분기는 `doc_type`으로 JSON 원천에만 제한하고 JSONL 원천(예: shop\_hpp)에는 적용하지 않습니다. 받은 str 을 그대로 반환하면 기본 처리가 줄마다 읽으며, BOM·CP949 인코딩도 기본 처리가 읽습니다.
- 잘라낸 뒤에도 읽히지 않으면 `json.loads`가 예외를 던져 문서가 실패합니다. 원천 형식이 바뀐 것이므로 실패가 맞습니다.

#### 예제 5. 엑셀 한 셀에 든 여러 용어를 행으로 나누기 (term_ifp)

**상황.** 금융용어사전 엑셀의 `용어(국문)` 셀에 `AOT / 상환유예`처럼 같은 뜻의 용어가 여러 개 들어 있어 하나의 용어로 적재됩니다. 한 행을 여러 행으로 늘리는 것은 yaml 로 할 수 없습니다.

**수정 위치.** 파싱 `edit_input`. 엑셀·CSV 는 `ext=".xlsx"`, `data={시트명: [[셀, …], …]}`로 들어옵니다.

```python
class DocumentProcessor(ParserCore):
    ...
    def edit_input(self, ext, doc_type, data, work_dir=None, **kwargs):
        if ext == ".xlsx" and doc_type == "term_ifp":
            out = {}
            for sheet, rows in data.items():
                # 머리글 행 위치를 찾음(위쪽에 안내 행이 있어도 됨)
                header_idx = next((i for i, r in enumerate(rows) if "용어(국문)" in r), None)
                if header_idx is None:
                    out[sheet] = rows
                    continue
                col = rows[header_idx].index("용어(국문)")
                new_rows = rows[:header_idx + 1]
                for row in rows[header_idx + 1:]:
                    terms = [t.strip() for t in str(row[col]).split(" / ") if t.strip()]
                    if len(terms) <= 1:
                        new_rows.append(row)
                        continue
                    for term in terms:   # 용어마다 나머지 열을 복사한 행을 만듦
                        new_rows.append(row[:col] + [term] + row[col + 1:])
                out[sheet] = new_rows
            return out                   # 새 dict 를 반환해야 반영됨
        return data
```

**결과.** `AOT / 상환유예` 행이 `AOT` 행과 `상환유예` 행 두 개가 되어 청크도 두 건이 됩니다.

**주의.**
- 나뉜 행은 `BIZ_ID`가 같습니다. 적재 테이블이 `BIZ_ID` 하나에 한 행만 두면 뒤 행이 앞 행을 덮어쓰므로, 필요하면 ID 열에도 `-1`, `-2` 같은 접미사를 붙입니다.
- 엑셀·CSV 는 받은 dict 를 고쳐 그대로 반환하면 반영되지 않습니다. 새 dict 를 만들어 반환합니다.
- 값 조건으로 행을 빼는 것은 yaml `filter`로 합니다.

#### 예제 6. 사이트 전용 값 변환기 등록 (event_ifp)

**상황.** 이벤트 원천의 `evtTodaySubCopy`에 `26.07.01~26.07.31` 형식의 기간이 들어 있습니다. 연도가 두 자리이고 시작일·종료일이 한 문자열에 있어 기본 변환기 `date_int`로 바꿀 수 없습니다.

**수정 위치.** 파싱 `processor.py` **파일 최상위**(클래스 밖)에서 등록하고, 규칙 파일에서 이름으로 부릅니다.

```python
# activities/parse/processor.py — import 아래, class 위
import re

_PERIOD = re.compile(r"(\d{2,4})\.(\d{1,2})\.(\d{1,2})")


def _period_part(index):
    """'26.07.01~26.07.31' 형식의 기간에서 index 번째 날짜를 YYYYMMDD 정수로 바꾼다."""
    def convert(value):
        if value in (None, ""):
            return value
        found = _PERIOD.findall(str(value))
        if len(found) <= index:
            return None
        y, m, d = found[index]
        year = int(y) + 2000 if len(y) == 2 else int(y)
        return year * 10000 + int(m) * 100 + int(d)
    return convert


tb.register_transform("period_start", _period_part(0))
tb.register_transform("period_end", _period_part(1))
```

```yaml
# activities/parse/custom_field_event_ifp.yaml — fields: 아래
  EVENT_PERIOD_FROM: {alias: [evtTodaySubCopy], transform: period_start, default: null}
  EVENT_PERIOD_TO:   {alias: [evtTodaySubCopy], transform: period_end, default: null}
```

**결과.** `"26.07.01~26.07.31"` → `EVENT_PERIOD_FROM=20260701`, `EVENT_PERIOD_TO=20260731`.

**주의.**
- 변환 함수는 값 하나를 받아 값 하나를 반환합니다. 인자가 필요하면 위처럼 함수로 감싸 인자 없는 함수를 만듭니다.
- 기본 변환기([부록 A.3](#a3-transform-11종))와 다른 이름으로 등록합니다. 같은 이름이면 기동이 실패하거나 기본 변환기를 대체합니다([부록 B.5](#b5-값-변환기와-llm-응답-파서)).
- 변환기를 등록한 `processor.py`와 그 이름을 쓰는 규칙 파일은 같은 activity 폴더에 있어야 합니다.
- 단순한 변환은 기본 변환기를 이어 붙여 먼저 시도합니다(예: `"1,200원"` → `1200`은 `to_int` 하나로 됩니다).

#### 예제 7. doc_type 별 옵션 (CONFIG_BY_DOC_TYPE)

**상황.** 모니모 설정은 텍스트 표 설명(LLM)을 모든 문서에 켭니다. 이벤트·AI차트뷰는 표 설명이 검색에 쓰이지 않아 LLM 호출만 늘어납니다. 관심소식은 청크를 더 작게 나누려 합니다.

**수정 위치.** 파싱·청킹 `processor.py`의 `CONFIG_BY_DOC_TYPE`(이미 빈 dict 로 있음).

```python
# activities/parse/processor.py
class DocumentProcessor(ParserCore):
    ...
    CONFIG_BY_DOC_TYPE = {
        "event_ifp":  {"table_text_desc": False},   # 텍스트 표 설명 LLM 호출 생략
        "chartview_sss": {"table_text_desc": False},
    }
```

```python
# activities/chunk/processor.py
class DocumentProcessor(ChunkerCore):
    ...
    CONFIG_BY_DOC_TYPE = {
        "news_ifp": {"chunking.chunk_size": 800},
    }
```

**결과.** `event_ifp` 파싱은 표 설명 없이 처리됩니다. 같은 요청에 `params.table_text_desc=1`을 보내면 요청 값이 우선합니다. 청킹에 `doc_type=news_ifp`가 넘어오면 `chunk_size=800`으로 나눕니다(재적재 필요).

#### 예제 8. 조건부 옵션 (config_by_condition)

**상황.** 상품설명서 중 일부 파일은 표가 아주 많아 텍스트 표 설명 LLM 호출이 오래 걸립니다. doc\_type 만으로는 가를 수 없어 파일 크기로 가릅니다.

**수정 위치.** 파싱 `config_by_condition(job)`. 파일 상단에 `import os`를 추가합니다.

```python
import os
...
class DocumentProcessor(ParserCore):
    ...
    LARGE_FILE_BYTES = 2 * 1024 * 1024   # 이 크기를 넘는 상품설명서는 표 설명 생략

    def config_by_condition(self, job):
        if job.doc_type in ("product_slf", "product_ssf"):
            if os.path.getsize(job.file_path) > self.LARGE_FILE_BYTES:
                return {"table_text_desc": False}
        return {}
```

**결과.** 2MB 를 넘는 상품설명서만 표 설명 없이 처리되고, 나머지는 변경 없이 처리됩니다.

**주의.** `job.file_path`는 원본 파일 경로, `job.doc_type`은 소문자로 정규화된 값, `job.params`는 요청 파라미터입니다.

#### 예제 9. LLM 호출 전에 특정 섹션의 표 제외 (product_slf · product_ssf)

**상황.** 상품설명서의 「보험료 예시」 섹션 표는 숫자만 많고 검색에 쓰이지 않는데, 표마다 텍스트 표 설명 LLM 이 호출됩니다.

**수정 위치.** 파싱 `edit_document(job, doc)`. LLM enrichment 전에 호출되며 `doc`은 DoclingDocument 객체입니다.

```python
class DocumentProcessor(ParserCore):
    ...
    SKIP_TABLE_SECTIONS = ("보험료 예시",)   # 이 문구가 든 섹션 아래 표를 제외

    def edit_document(self, job, doc):
        if job.doc_type not in ("product_slf", "product_ssf"):
            return doc
        section, drop = "", []
        for item, _level in doc.iterate_items():
            label = str(getattr(item, "label", ""))
            if label.endswith("section_header") or label.endswith("title"):
                section = item.text                      # 현재 섹션 제목
            elif label.endswith("table") and any(k in section for k in self.SKIP_TABLE_SECTIONS):
                drop.append(item)
        if drop:
            doc.delete_items(node_items=drop)
        return doc
```

**결과.** 제목에 「보험료 예시」가 든 섹션 아래 표가 문서에서 빠지고, 그 표에 대한 LLM 호출도 생략됩니다.

**주의.**
- 표를 삭제하므로 **청크 본문에서도 빠집니다.** 검색에 필요한 표라면 삭제하지 말고 표 설명만 끄는 예제 7·8 방식을 씁니다.
- 문서 경로(pdf·hwp·docx·html·md)에서만 호출됩니다. JSON 레코드·엑셀 행 경로에서는 호출되지 않습니다.

#### 예제 10. 모든 청크에 공통 값 추가 (edit_output)

**상황.** 적재 workflow 가 요청 `params.batch_id`로 적재 배치 번호를 넘기며, 이를 문서의 모든 청크에 실어 재적재 대상을 찾을 때 쓰려 합니다.

**수정 위치.** 파싱 `edit_output`.

```python
class DocumentProcessor(ParserCore):
    ...
    def edit_output(self, ext, doc_type, result, **kwargs):
        if doc_type in ("product_slf", "product_ssf", "event_ifp"):
            tb.set_chunk_metadata(result, {"LOAD_BATCH_ID": kwargs.get("batch_id") or "-"})
        return result
```

**결과.** `params.batch_id="B20261201"`로 처리하면 그 문서의 모든 청크에 `LOAD_BATCH_ID=B20261201`이 실립니다.

**주의.**
- `result["metadata"]`에 직접 쓰면 청크에 실리지 않습니다. `tb.set_chunk_metadata`를 씁니다.
- 적재 workflow 가 해당 키를 `params`에 넣는지는 담당자에게 확인합니다.
- 예약 필드 이름(`title`, `created_date`, `appendix`, 통계·순번 필드)은 쓰지 않습니다.

#### 예제 11. 청크마다 섹션 이름 필드 추가 (product_slf · product_ssf)

**상황.** 상품설명서 청크가 어느 섹션의 내용인지 별도 필드(`SECTION_NM`)로 두어 검색 결과 화면에 표시하려 합니다.

**수정 위치.** 청킹 `processor.py`의 `GenOSVectorMeta`(필드 선언)와 `edit_chunk`. 파일 상단에 `import re`를 추가합니다.

```python
import re
...
class GenOSVectorMeta(BaseModel):
    ...
    SECTION_NM: Optional[str] = None          # 추가: 청크가 속한 섹션 이름


_PAGE_PREFIX = re.compile(r"^원문\s*\d+쪽\s*-\s*")   # "원문 3쪽 - " 접두 제거


class DocumentProcessor(ChunkerCore):
    ...
    def edit_chunk(self, text, info, **kwargs):
        doc_type = tb.normalize_doc_type(kwargs.get("doc_type"))
        if doc_type in ("product_slf", "product_ssf"):
            # headings 의 각 항목은 "문서 제목 > 섹션" 형식. 합쳐진 청크는 항목이 여러 개
            names = [_PAGE_PREFIX.sub("", path.split(" > ")[-1])
                     for path in info.get("headings") or []]
            if names:
                info["fields"]["SECTION_NM"] = " | ".join(names)
        return None                           # 본문은 바꾸지 않음
```

**결과.** `headings`가 `["삼성 s교통상해보험(2501)(무배당) 상품요약서 > 원문 1쪽 - 상품요약서", "… > 원문 2쪽 - 상품의 특이사항"]`인 청크에 `SECTION_NM="상품요약서 | 상품의 특이사항"`이 실립니다.

**주의.**
- 짧은 섹션은 한 청크로 합쳐지므로 `headings`가 여러 개일 수 있습니다. 마지막 하나만 쓰면 앞 섹션 이름이 빠집니다.
- `info["fields"]`에 본문·통계·순번 필드(`text`, `n_char`, `i_chunk_on_doc` 등)를 넣으면 청킹이 실패합니다.
- 청킹 호출에 `params.doc_type`이 넘어와야 분기가 동작합니다.

#### 예제 12. 공통 꼬리 문구 제거와 내부용 답변 제외 (cs_*)

**상황.** 고객센터 답변마다 `※ 자세한 사항은 고객센터(…)로 문의하세요.`가 붙어 검색 유사도를 흐리고, `[내부용]`이 든 상담 스크립트는 적재하지 않아야 합니다.

**수정 위치.** 청킹 `edit_chunk`.

```python
import re
...
_CS_FOOTER = re.compile(r"\s*※\s*자세한 사항은 고객센터.*$", re.S)


class DocumentProcessor(ChunkerCore):
    ...
    def edit_chunk(self, text, info, **kwargs):
        doc_type = tb.normalize_doc_type(kwargs.get("doc_type"))
        if doc_type in ("cs_slf", "cs_sss", "cs_hpp", "cs_ssf"):
            if "[내부용]" in text:
                return tb.DROP                  # 이 청크 제외
            return _CS_FOOTER.sub("", text)     # 바꾼 본문 반환
        return None
```

**결과.** 꼬리 문구가 지워진 본문으로 적재되고, `[내부용]` 청크는 빠집니다. `n_char` 등 통계는 자동으로 다시 계산됩니다.

**주의.**
- 모든 doc\_type 에 같은 정제라면 청킹 `config.yaml`의 `chunking.text_cleanup.rules`가 먼저입니다.
- 원본 값 조건으로 레코드를 빼는 것은 파싱 yaml 의 `filter`로도 할 수 있습니다(LLM 호출 전에 빠지므로 더 쌉니다).

#### 예제 13. 같은 본문 청크 중복 제거 (faq_ifp)

**상황.** FAQ 원천에 같은 질문·답변이 여러 메뉴에 중복 등록되어 같은 본문의 청크가 여러 건 적재됩니다. 청크끼리 비교해야 하므로 청크 한 건씩 보는 `edit_chunk`로는 할 수 없습니다.

**수정 위치.** 청킹 `edit_output`.

```python
class DocumentProcessor(ChunkerCore):
    ...
    def edit_output(self, vector_metas, **kwargs):
        if tb.normalize_doc_type(kwargs.get("doc_type")) != "faq_ifp":
            return vector_metas
        seen, kept = set(), []
        for vm in vector_metas:
            key = tb.normalize(vm.text)        # 공백·전각 차이를 무시한 비교 값
            if key in seen:
                continue
            seen.add(key)
            kept.append(vm)
        if len(kept) != len(vector_metas):
            tb.refresh_stats(kept)             # 순번(i_chunk_on_doc, n_chunk_of_doc)과 통계 재계산
        return kept
```

**결과.** 같은 본문 레코드가 3건이면 먼저 나온 1건만 남고, 남은 청크의 `i_chunk_on_doc`이 0부터 다시 매겨지며 `n_chunk_of_doc`도 남은 개수로 바뀝니다.

**주의.** `edit_output`에서 청크를 빼거나 본문을 바꾸면 `tb.refresh_stats`를 호출해야 합니다. 본문만 바꿨으면 `tb.refresh_stats(vector_metas, reindex=False)`입니다.

#### 예제 14. LLM 응답 파서 (product_hpp)

**상황.** 모델이 `{"result": {"FEE": "…"}}`처럼 감싼 객체나 코드 블록 표시(```` ```json ````)를 붙인 응답을 돌려줘 `FEE` 값이 비어 적재됩니다.

**수정 위치.** 규칙 파일 `llm` 항목에 `parser`를 추가하고, 같은 폴더(`activities/parse/`)에 `response_parser.py`를 만듭니다. `processor.py`는 고치지 않습니다.

```yaml
# activities/parse/custom_field_product_hpp.yaml
llm:
- out: [FEE]
  in: [feeUrl]
  parser: {type: python, file: response_parser.py, callable: parse}
  ...
```

```python
# activities/parse/response_parser.py
import json


def parse(llm_output, **kwargs):
    """{"result": {...}} 로 감싸 오거나 코드 블록 표시가 붙은 응답에서 객체만 꺼낸다."""
    text = llm_output.strip()
    if text.startswith("```"):
        text = text.strip("`").split("\n", 1)[-1]
    value = json.loads(text)
    result = value.get("result", value) if isinstance(value, dict) else value
    if not isinstance(result, dict):
        raise ValueError("LLM 출력은 객체여야 합니다.")
    return result
```

**결과.** `{"result": {"FEE": "국내전용 18,000원"}}` → `{"FEE": "국내전용 18,000원"}`.

**주의.**
- 함수는 응답 문자열을 첫 인자로 받고 그 밖의 정보를 키워드 인자로 받으므로 `**kwargs`를 둡니다. 반환값은 dict 여야 합니다.
- `file`은 규칙 파일이 있는 폴더 기준이며, 그 폴더 밖 경로는 쓸 수 없습니다. 파일이 없으면 기동이 실패합니다.

---


## 부록 C. 결과 형식과 오류

### C.1 파싱 결과 형식


| 입력과 처리 조건                                           | 파싱 결과                                                                                                                   |
| --------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| 엑셀·CSV에 `rows` 매핑, JSON에 `records`·`sections` 매핑 적용 | `elements` 형식 `{elements: [...]}`                                                                                       |
| 매핑 없는 엑셀·CSV                                        | `processing_mode: tabular`이면 `elements` 형식, `docling`이면 문서로 파싱                                                          |
| PDF·HWP·DOCX·HTML·Markdown 등 문서, JSON 본문 추출 설정 적용   | `output.format: docling`이면 Docling 문서 형식 `{document: {...}}`, `json`이면 `elements` 형식, `html`·`markdown`이면 `content` 문자열 |
| PPT·PPTX                                            | PDF 변환에 성공하면 문서 경로, 실패하면 `elements` 형식                                                                                  |


위 표는 처리기 응답 기준입니다. 스튜디오 단건 실행과 적재 workflow가 저장하는 결과 JSON에서 Docling 문서 형식은 `document` 내부 객체만 저장되므로, 최상위에 `schema_name`·`texts`·`tables` 등이 있습니다. `elements` 형식은 그대로 저장됩니다.

element의 공통 키는 `{category, content, coordinates, id, page}`이며, 행 기반 element에는 `metadata`가 추가됩니다.
청킹은 입력이 문서 객체 자체이거나 `document`가 객체이면 Docling 문서 형식, 그렇지 않고 `elements`가 목록이면 `elements` 형식으로 처리합니다.


| 구분    | Docling 문서 형식                                                                    | 행·레코드형                                    | 그 밖의 `elements` 형식                 |
| ----- | -------------------------------------------------------------------------------- | ----------------------------------------- | ---------------------------------- |
| 분할 방식 | 문서 구조 기반 분할·병합. `character`이면 글자 수로 채워 자름                                        | 기본 1건당 1청크. `body.split`이면 긴 본문 분할        | 문자 기반 분할                           |
| 관련 설정 | `chunk_size`, `chunk_mode`, `min_chunk_size`, `chunking.character.chunk_overlap` | `body.split`, `body.repeat`, `chunk_size`, `chunking.recursive.chunk_overlap` | `chunking.recursive.chunk_overlap` |


섹션 인식은 정규식이 아니라 파싱 단계가 붙인 제목 라벨로 판정합니다. "제N조" 같은 텍스트 패턴으로 나누어야 하면
담당자에게 요청합니다. 청크 본문이나 경계가 바뀌면 재색인이 필요합니다.

### C.2 청크 출력 스키마

청크 하나가 vector DB 1행이 됩니다. 추가 필드를 허용하므로 선언 없이도 필드와 문서 메타데이터가 실립니다.


| 분류    | 필드                                                                                                                     |
| ----- | ---------------------------------------------------------------------------------------------------------------------- |
| 본문    | `text` (Docling 문서 형식에서 섹션 경로가 있으면 `HEADER:` 줄이 붙습니다)                                                                  |
| 통계    | `n_char` · `n_word` · `n_line`                                                                                         |
| 위치    | `i_page` · `e_page` · `n_page` · `i_chunk_on_page` · `n_chunk_of_page` · `i_chunk_on_doc` · `n_chunk_of_doc` (순번은 0부터) |
| 참조    | `chunk_bboxes` · `media_files` (`elements` 형식은 `"."`일 수 있음)                                                            |
| 문서 메타 | `title` · `reg_date` · `created_date` · `appendix` · `file_path` · `guardrail_categories`                              |
| 표 메타  | `has_table` · `table_refs` · `table_split_index` · `table_split_total`                                                 |


추가 필드가 허용된다고 적재 DB가 자동으로 확장되지는 않습니다. 필드를 추가·삭제하거나 이름·타입을 바꿀 때는
적재 매핑, DB 컬럼, 검색 필터와의 호환성을 확인합니다. rows·records·sections에서는 위 필드와 같은 이름의 필드를 만들지 않습니다. document의 front matter를 `created_date`로 매핑하는 것은 예외로 지원합니다.

### C.3 activity 결과와 오류

activity는 결과 JSON을 `output_ref` 위치에 저장하고, 호출한 쪽에는 요약만 돌려줍니다.


| 키                                      | 뜻                                              |
| -------------------------------------- | ---------------------------------------------- |
| `stage` · `activity` · `ref` · `bytes` | 단계, activity 이름, 결과 위치(`output_ref`), 파일 크기    |
| `count`                                | parse는 요소 수(Docling 문서는 텍스트 항목 수), chunk는 청크 수 |
| `summary` · `preview` · `duration_ms`  | 한 줄 요약, 앞부분 미리보기, 처리 시간                        |
| `chunk_validation`                     | chunk 단계에서 청크 검증에 걸린 것이 있을 때만 포함               |


실패하면 오류에 `type`과 `non_retryable`(재시도하지 않음)이 붙습니다. `details[0]`에는 사유 코드(`reason_code`·`error_category`·`error_kind`)가 실리고, 메시지는
`<activity 이름> <원본 이름 또는 output_ref>: <예외 클래스명>: <error_msg>` 형식입니다.


| 예외                                                                                                                  | `type`              | 재시도 |
| ------------------------------------------------------------------------------------------------------------------- | ------------------- | --- |
| `error_type='timeout'`, `TimeoutError`, `request_deadline` 초과                                                       | `timeout`           | 함   |
| `error_type='transient'`, NFS 일시 오류(`ESTALE` · `EIO` · `ETIMEDOUT` 등)                                               | `transient`         | 함   |
| `error_type='permanent'`, 그 밖의 `OSError`, 입력·설정 오류(`ValueError` · `KeyError` · `TypeError` · `FileNotFoundError` 등) | `permanent`         | 안 함 |
| 워커 프로세스가 재기동을 기다리는 중                                                                                                | `worker_restarting` | 함   |
| 그 밖의 예외(`error_type` 없는 `GenosServiceException` 포함)                                                                 | 예외 클래스명             | 함   |


`strict`에서 보강 단계가 실패하면 메시지 앞에 `[stage]`가 붙으며, 모델 서빙의 연결 오류·HTTP 5xx·429는
`transient`, 시간 초과는 `timeout`, 그 밖의 HTTP 4xx는 `permanent`입니다. 설정 파일을 찾지 못하면 기본값으로
대신하지 않고 항상 오류입니다. activity 폴더에 `config.yaml`이 없으면 그 activity를 실행할 수 없고, 설정에 적은
`custom_field_*.yaml`이나 프롬프트 파일이 없거나 비어 있으면 재시도 없이 실패합니다.

---

## 부록 D. 파싱 옵션 상세 (config.yaml)

[1.6](#16-파싱-옵션-configyaml) 표에 있는 파싱 config.yaml 옵션의 상세 설명입니다. 아래에서 "기본값"은 그 키를 config.yaml 에서 지웠을 때 쓰이는 값입니다. 예시는 모니모 실제 샘플로 실행한 결과입니다.

yaml 에서 `yes`·`no`·`on`·`off`를 따옴표 없이 쓰면 `true`·`false`로 읽힙니다. 켜고 끄는 값은 따옴표 없이 `true`·`false`로 적고, `report`·`fail` 같은 글자 값은 그대로 적습니다.

### D.1 검사·오류 처리와 로그 (`validation`·`defaults`)

파일 맨 위의 `validation.checks`에 검사 이름별 처리 방식을 적습니다. 값은 `disabled`(검사 안 함)·`report`(로그에 기록하고 계속)·`fail`(문서 처리 중단) 중 하나입니다. 키를 지우면 그 검사의 기본값으로 동작하며, 허용하지 않는 값이나 모르는 검사 이름은 기동 실패입니다.

```yaml
validation:
  checks:
    unknown_doc_type: fail
    llm_call_failure: fail
    extension_mismatch: fail
    broken_table: fail
```

예전 위치의 키(`defaults.unknown_doc_type`·`defaults.llm_call_failure`·`formats.verify_extension`·`formats.verify_table_markup`)가 남아 있으면 기동이 실패합니다. 오류 메시지에 옮길 위치와 값이 나오며, 예전 키를 모두 한 번에 알려 줍니다. 예전 값은 `warn`→`report`, `true`→`fail`, `false`→`disabled`로 바꿔 옮깁니다.

예: `validation` 블록 없이 예전 키 3개를 남긴 경우의 기동 오류

```text
parse 설정 오류: defaults.unknown_doc_type 설정 거부: 지원하지 않는 키임, validation.checks.unknown_doc_type: fail 로 지정 필요
formats.verify_extension 설정 거부: 지원하지 않는 키임, validation.checks.extension_mismatch: fail 로 지정 필요
formats.verify_table_markup 설정 거부: 지원하지 않는 키임, validation.checks.broken_table: fail 로 지정 필요
```

새 키와 예전 키를 함께 적어도 기동이 실패합니다(`defaults.unknown_doc_type 설정 거부: validation.checks.unknown_doc_type 와 함께 지정됨, defaults.unknown_doc_type 삭제 필요`). 예전 키는 지웁니다.

#### `validation.checks.unknown_doc_type`

요청의 doc_type 을 등록한 규칙 파일(`custom_field_<doc_type>.yaml`)이 없을 때의 처리입니다. 모니모 값 `fail`, 기본값 `report`입니다.

- `fail`: 파싱을 시작하기 전에 재시도 없는 오류(`PARSE_P002`)로 실패합니다. 아무것도 적재되지 않습니다.
- `report`: 경고만 남기고 일반 문서로 파싱합니다. 필드를 추출하지 않으므로 JSON·구분자 원본은 레코드로 나뉘지 않고 원본 전체가 본문 한 덩어리가 됩니다.

예: doc_type 을 `cs_slff`(오타)로 보낸 고객센터(생명) JSON

```text
fail: doc_type=cs_slff parsing 중단: custom_fields 등록 없음 (validation.checks.unknown_doc_type=fail)
report: 성공. 본문 요소 1개 = 원본 JSON 문자열 전체({"_note": ..., "faq_list": [...]})
        같은 파일을 doc_type=cs_slf 로 보내면 레코드 4건으로 나뉩니다
```

- `report`는 오타나 등록되지 않은 doc_type 문서를 알아채지 못한 채 적재하게 되므로 바꾸지 않습니다.
- 요청에 doc_type 이 아예 없으면 이 검사를 하지 않습니다. `fail`이어도 위 `report`와 같은 결과(원본 한 덩어리)로 성공하므로, 적재 workflow 가 `params.doc_type`을 빠짐없이 싣는지 확인합니다.
- `report`·`fail` 이외의 값은 기동 실패입니다(`validation.checks.unknown_doc_type 값 오류: 'stop' (허용 값: report | fail)`). 검사를 끄는 `disabled`는 이 검사에 쓸 수 없습니다.

#### `validation.checks.llm_call_failure`

LLM 호출(텍스트 표 설명, 규칙 파일의 `llm` 필드 등)이 실패했을 때 문서를 실패시킬지 정합니다. 모니모 값 `fail`, 기본값 `report`입니다.

- 실패로 보는 경우는 연결 오류, HTTP 오류, 시간 초과(`request_deadline` 포함), 응답 형식 오류, 입력 길이 초과입니다. 빈 응답이나 모델이 낸 JSON 이 깨진 경우는 실패로 보지 않으며, `fail`이어도 그 결과 없이 성공합니다.
- `fail`: 첫 실패에서 문서 처리를 중단합니다. 오류 종류가 재시도 대상(`transient`)이라 적재 workflow 가 다시 시도합니다.
- `report`: 경고 `레코드 표 설명 실패(원문 유지)`를 남기고 표 설명이 없는 본문으로 성공합니다.

예: 표 설명 LLM 주소에 접근할 수 없을 때(고객센터(화재) 샘플)

```text
fail: 실패(PARSE_S101) enrichment table_description LLM 호출 실패로 parse 중단(validation.checks.llm_call_failure=fail)
report: 성공. 청크 본문은 table_text_desc=0 으로 실행한 결과와 같음([표 검색 설명] 없음)
```

- `report`로 바꾸면 LLM 서버 장애 중에 들어온 문서가 표 설명 없이 적재되고, 장애가 끝난 뒤 그 문서를 찾아 다시 적재해야 합니다. 모니모는 `fail`을 유지합니다.
- `report`·`fail` 이외의 값은 기동 실패입니다. `warn`은 `값 오류: 'warn' (허용 값: report | fail), warn 은 report 로 지정 필요`로 실패하고, 따옴표 없는 `yes`는 `true`로 읽혀 `값 오류: True`로 실패합니다. `disabled`는 이 검사에 쓸 수 없습니다.
- 요청 `params`의 `error_policy: strict`는 `fail`과 같게 동작합니다. 설정이 `fail`일 때 요청으로 `report`처럼 바꿀 수는 없습니다([부록 A.5](#a5-요청-params)).

#### `validation.checks.extension_mismatch`

확장자와 실제 내용의 형식이 다를 때의 처리입니다(`PARSE_D014`). 모니모 값 `fail`, 기본값 `disabled`입니다.

- `fail`: 재시도 없는 오류로 문서 처리를 중단합니다.
- `report`: 경고 로그를 남기고 그대로 처리합니다. 결과는 `disabled`와 같습니다.
- `disabled`: 검사하지 않습니다.
- 검사 대상은 PDF·오피스·한글·이미지·텍스트 계열 사이의 불일치와, 내용이 JSON 인 `.html`·`.htm`·`.xml`입니다. 같은 계열 안의 차이(doc↔docx, hwp↔hwpx, jpg↔png), `extension_aliases`가 적용된 파일, 모르는 확장자는 검사하지 않습니다.

예: 값을 바꾼 경우

```text
관심소식 JSON 을 .html 이름으로 보낸 경우
  fail    : 실패(PARSE_D014) 확장자(.html)와 실제 형식(JSON) 불일치. 재시도 없음
  report  : 경고 "확장자(.html)와 실제 형식(JSON) 불일치, 처리 계속" 을 남기고 아래 disabled 와 같은 결과
  disabled: 성공. JSON 문자열 조각("{", "\"wcmsData\": {" …)이 본문 요소 51개로 적재되고
            CSS selector 필드 5개가 비었다는 경고만 남음

상품설명(화재) 마크다운을 .pdf 이름으로 보낸 경우
  fail    : 실패(PARSE_D014) 확장자(.pdf)와 실제 형식(텍스트) 불일치. 재시도 없음
  disabled: 실패(ConversionError). 재시도 대상이라 같은 실패를 반복함
```

- 모니모는 `fail`을 유지합니다. `disabled`·`report`·`fail` 이외의 값(예: `true`, `maybe`)은 기동 실패입니다.

#### `validation.checks.broken_table`

표 HTML 이 깨졌을 때의 처리입니다(`PARSE_D015`). 모니모 값 `fail`, 기본값 `disabled`입니다.

- `fail`: 재시도 없는 오류로 문서 처리를 중단합니다.
- `report`: 경고 로그를 남기고 그대로 처리합니다. 결과는 `disabled`와 같고, 경고는 문서당 한 번만 남습니다.
- `disabled`: 검사하지 않습니다.
- 검사 대상은 셀·행이 닫히기 전에 다음 셀·행이 시작되는 경우, `<tr>` 밖의 셀, 닫히지 않은 `<table>`입니다. HTML·마크다운 입력과 레코드의 HTML 필드(예: event_ifp 의 상세 HTML)를 검사하며, 표 안의 표는 제외합니다.

예: 상품설명(화재) 샘플의 한 행에서 `</td>` 하나가 빠진 경우

```text
원본: <tr><td>보험기간<td>여행 일정과 동일 (최대 90일)</td></tr>

fail    : 실패(PARSE_D015) 표 HTML 구조 손상(셀 닫는 태그 누락 1건). 재시도 없음
report  : 경고 "표 HTML 구조 손상, 처리 계속: 셀 닫는 태그 누락 1건" 을 남기고 아래 disabled 와 같은 결과
disabled: 성공. 그 행이 칸 1개가 됨
  가입나이 | 만 0세 ~ 79세
  보험기간여행 일정과 동일 (최대 90일)        <- 두 칸이 붙음
  납입기간 | 일시납
```

- 원천 HTML 을 고칠 수 없고 일부 칸이 붙어도 적재해야 할 때만 `report`로 바꿉니다. 어떤 문서가 깨졌는지 로그에 남으므로 `disabled`보다 `report`를 씁니다. 잘못된 값은 `extension_mismatch`와 같이 기동 실패입니다.

#### `common.log_level`

스튜디오 콘솔과 워커 로그에 남길 로그의 상세도입니다. 모니모 값과 기본값은 `4`이고, `5`=DEBUG, `4`=INFO, `3`=WARNING, `2`=ERROR, `1`=CRITICAL, `0`=끄기입니다.

- 로그 양만 바뀌고 결과는 바뀌지 않습니다. `3` 이하로 낮추면 `parsing 시작`, `표 2개를 1개 배치로 호출` 같은 진행 로그가 남지 않아 문제를 추적하기 어렵습니다. 원인을 찾을 때만 `5`로 올리고, 확인이 끝나면 `4`로 되돌립니다.
- 정수가 아닌 값(예: `debug`)은 경고 `common.log_level='debug': 정수 값이 아니라 미지정으로 처리함`을 남기고 `4`로 동작합니다.
- 요청 `params`의 `log_level`은 반영되지 않습니다.

### D.2 파일 형식 (`formats`)

#### `formats.extension_aliases`

표준이 아닌 확장자의 파일을 어떤 형식으로 읽을지 정합니다. 왼쪽이 실제 확장자, 오른쪽이 처리할 형식의 확장자입니다. 모니모 값은 `".parsed": ".md"`, `".dtms": ".json"`이고 기본값은 없습니다.

- 별칭이 없는 확장자는 구조 없는 텍스트로 처리되어, 본문이 제목·표 구분 없이 원문 한 덩어리가 됩니다. 실패하지도 경고를 남기지도 않습니다. 별칭을 추가하면 그 확장자를 오른쪽 형식과 똑같이 처리합니다.

예: 상품설명(생명) 마크다운 원본이 `.crawl` 확장자로 들어온 경우

```yaml
formats:
  extension_aliases:
    ".parsed": ".md"
    ".dtms": ".json"
    ".crawl": ".md"      # 추가
```

```text
추가 전: 성공. 본문 요소 1개 = front matter(---) 를 포함한 원문 전체. 제목·표 구조 없음
추가 후: 본문 요소 7개. 같은 내용의 .md 파일과 같은 결과
         로그: 확장자=.crawl → .md(확장자 별칭)
```

- 고객센터(화재) 원본(`.dtms`)은 규칙 파일의 `source.pre.delimited`가 확장자와 관계없이 읽으므로, doc_type=cs_ssf 로 보내면 `.dtms` 항목을 지워도 결과가 같습니다. 다만 별칭이 적용된 파일은 `extension_mismatch` 검사에서 빠지므로 그대로 둡니다.
- 확장자로 볼 수 없는 값(`.tar.gz`처럼 점이 둘인 값, 경로가 섞인 값)은 경고 `확장자 별칭 무시: '.tar.gz' -> '.json'`을 남기고 그 항목만 무시합니다. 대소문자와 앞의 점은 자동으로 맞춥니다(`MD` = `.md`). 별칭을 이어 적어도(`.a`→`.b`, `.b`→`.c`) 한 번만 바꿉니다.
- 요청 `params`로 바꿀 수 없습니다.

### D.3 텍스트 표 설명 (`table_text_description`)

`enrichment`의 `table_text_description` 항목은 HTML·마크다운 표마다 LLM 으로 검색용 설명을 만들어 표 바로 앞에 `[표 검색 설명]` 블록으로 넣습니다. 레코드 단위 문서(cs\_ssf, event\_ifp 등)는 파싱 결과의 본문에, 문서 단위 문서(product\_slf 등)는 청킹 단계에서 청크 본문에 들어갑니다. 문서 유형별로 다르게 하려면 규칙 파일의 `table_text_description` 블록([부록 A.2](#table_text_description--이-문서-유형의-표-설명-설정))에 적습니다. 적은 키만 덮어씁니다.

#### `table_text_description.enable`

텍스트 표 설명을 만들지 정합니다. 모니모 값 `true`이며, 항목 안에 `enable` 키가 없으면 켜진 것으로 봅니다.

- `false`로 바꾸면 청크 본문에서 `[표 검색 설명]` 블록이 빠지고 표 설명 LLM 호출이 없어집니다. `BIZ_ID`는 바뀌지 않지만, 청크 길이가 달라지므로 청크 경계와 개수가 바뀔 수 있습니다.

예 1: 고객센터(화재) 레코드 1건. 켜면 표 앞에 아래 3줄이 들어가 본문이 206자에서 380자가 되고, `BIZ_ID`는 같습니다.

```text
내용:
휴대품

**소지품(보상가능)**

[표 검색 설명]
보상 가능한 소지품의 정의와 면책 범위를 구분·내용 축으로 정리한 표. …
핵심 사실: 소지품은 휴대품을 제외하고 … 물품 | 상품 판매 목적의 탑승자·통행인 훼손 소지품은 면책
| **구 분** | **내 용** |
| - | - |
…
```

예 2: 상품설명(생명) 샘플(표 2개). 끄면 청크 2건으로 두 번째 청크에 두 표가 함께 들어가고, 켜면 설명이 붙어 길어진 두 표가 각각 별도 청크가 되어 청크 3건입니다.

- 표 설명은 문서마다 LLM 호출을 추가하므로 처리 시간이 늘어납니다. LLM 비용·처리 시간을 줄여야 하거나 LLM 서버 장애 중에 급히 적재해야 할 때 끕니다. 검색 품질이 떨어질 수 있으므로 끈 채 운영할지는 검색 결과로 판단합니다.
- 키 이름 오타(예: `enabel`)는 경고 `모르는 키 'enabel' 무시 (혹시 'enable'?)`를 남기고, `enable`이 없는 것으로 보아 켜진 채 동작합니다. `"false"`처럼 따옴표로 감싸도 경고 없이 켜진 채 동작하므로 따옴표 없이 `false`로 적습니다.
- 요청 `params`의 `table_text_desc: 0`/`1`이 이 값보다 우선합니다. `enable: false`여도 요청에 `table_text_desc: 1`을 보내면 표 설명을 만듭니다.

#### `table_text_description.model_preset`

표 설명에 쓸 모델 접속 정보 묶음(preset)의 이름입니다. 모델 이름이 아니라 `model_presets.yaml`의 항목 이름이며, 그 항목에 주소·키·모델 이름이 들어 있습니다([부록 A.6](#a6-모델-서빙-연결-설정)). 모니모 값 `default`는 목차·메타데이터·문서 요약과 같은 텍스트 LLM 입니다.

- 바꾸면 다른 LLM 서버로 호출하므로 같은 문서도 설명 문장이 달라져 청크 본문이 바뀝니다. 모델을 바꾸면 `model_context_tokens`·`max_tokens`도 그 모델의 한도에 맞춥니다.
- 표 설명만 다른 서빙으로 보내려면 `model_presets.yaml`에 preset 을 추가하고 이 값을 바꿉니다. 없는 preset 이름은 처리기 준비가 실패합니다.
- 이 키를 지우면 표 설명이 일부 문서 유형에만 붙거나 아예 붙지 않으므로 지우지 않습니다.

#### `table_text_description.model_context_tokens` · `max_tokens`

- `model_context_tokens`: 모델이 한 번에 받는 최대 길이(입력+응답, token)입니다. 호출에 실을 수 있는 입력 길이는 `model_context_tokens - max_tokens`이며, 모니모 값이면 36,000 token(약 24,000자)입니다.
- `max_tokens`: 호출 1회의 응답 길이 상한(token)입니다. 호출 1회에 담는 표 개수도 이 값으로 정해집니다.

모니모 값은 `40000` · `4000`, 기본값은 `128000` · `4000`입니다.

- `max_tokens`를 늘리면 호출 1회에 담는 표가 늘어 호출 수가 줄고, 줄이면 호출 수가 늘어납니다. 모니모 값이면 1회 최대 표 3개입니다(아래 [호출 1회에 담는 표 개수](#호출-1회에-담는-표-개수)). 모델 서버의 응답 상한보다 크게 적으면 호출이 실패할 수 있습니다.
- `model_context_tokens`는 표가 아주 큰 문서에만 영향을 줍니다. 입력이 한도를 넘으면 앞뒤 문맥을 줄이고, 그래도 넘으면 HTML 표를 markdown 으로 바꿔 다시 시도합니다. 표 하나만으로 한도를 넘으면 그 표는 설명 없이 지나가고 경고 `표 설명 생략: 표 하나만으로 모델 입력 상한(model_context_tokens) 초과`가 남습니다. 실제 모델 한도보다 크게 적지 않습니다.
- 정수가 아닌 값은 기본값으로 동작합니다.

#### `table_text_description.prompt_template_file`

표 설명 프롬프트 파일(이 폴더 기준)입니다. 모니모 값은 `prompt_table_text_description_rag.md`입니다.

- 바꾸면 설명 문장의 형식과 내용이 바뀝니다. 프롬프트가 요구하는 응답 형식(`retrieval_context`·`key_facts` JSON)을 바꾸면 설명이 붙지 않습니다.
- 값을 `""`로 비우면 경고 `표 설명 건너뜀: table_text_description.prompt_template_file 미설정`을 남기고 표 설명 없이 성공합니다.
- 적은 파일이 없거나 내용이 비어 있으면 처리기 준비가 실패합니다(`prompt 파일 없음` / `prompt 파일이 비어 있음`). 요청에 `table_text_desc: 0`을 보내도 실패합니다.

#### `rag.*` — 표 설명의 분량

| 키 | 모니모 값 | 기본값 | 뜻 |
| --- | --- | --- | --- |
| `retrieval_context_max_chars` | `200` | `350` | `[표 검색 설명]` 아래 첫 줄(설명 본문)의 최대 글자 수 |
| `key_fact_limit` | `2` | `3` | `핵심 사실:` 줄에 넣는 사실의 최대 개수 |
| `key_fact_max_chars` | `120` | `160` | 핵심 사실 1개의 최대 글자 수 |
| `search_terms` | 적지 않음 | 적지 않음 | `검색어:` 줄에 넣는 검색어의 최대 개수 |

- 값을 줄이면 청크의 설명 블록이 짧아집니다. 표가 길어 여러 청크로 나뉘면 같은 설명이 청크마다 반복되므로, 큰 표가 많은 문서에서는 이 길이만큼 청크가 늘어납니다.
- 호출 1회에 담는 표 개수가 이 값들로 정해집니다(아래). 값을 늘리면 표가 많은 문서의 호출 수가 늘어납니다. 표가 몇 개 없는 문서는 이미 호출 1회에 다 들어가므로 호출 수가 바뀌지 않습니다.
- `search_terms`: `0`이면 검색어를 요구하지도 싣지도 않습니다. `1` 이상이면 그 개수까지 요구하고 `검색어:` 줄로 청크에 싣습니다. 키를 적지 않으면 LLM 에 최대 8개를 요구하지만 청크에는 싣지 않으므로, 응답 시간과 호출 수만 늘어납니다. 검색어를 청크에 싣지 않을 거라면 `search_terms: 0`을 적습니다.

예: `retrieval_context_max_chars: 80`, `key_fact_limit: 1`, `search_terms: 3`으로 바꾼 경우(고객센터(화재) 레코드)

```text
[표 검색 설명]
보상 가능한 소지품의 정의와 면책 범위를 구분·내용으로 비교한 표
핵심 사실: 소지품은 휴대품을 제외하고 장착되지 않으며 쉽게 분리되지 않는 물품이고, 상품 판매 목적의 훼손된 소지품은 면책이다.
검색어: 소지품 보상, 휴대품 제외, 소지품 면책
```

- 키 이름 오타(예: `retrieval_context_max_char`)는 경고 `모르는 키 'rag.retrieval_context_max_char' 무시 (혹시 'retrieval_context_max_chars'?)`를 남기고 기본값으로 동작합니다. `search_terms`에 음수나 글자를 적으면 경고 후 무시됩니다.
- 요청 `params`로 바꿀 수 없습니다. 문서 유형별로는 규칙 파일의 `table_text_description.rag`에서 바꿀 수 있습니다(키 단위로 합쳐짐).

#### 호출 1회에 담는 표 개수

응답이 `max_tokens`에서 잘리지 않도록 표 1개의 응답 크기를 넉넉히 추정해 나눕니다.

```text
표 1개 추정(token) = (retrieval_context_max_chars + key_fact_limit x key_fact_max_chars
                      + 검색어 몫(search_terms 개수 x 20) + 120) x 1.5
호출 1회 최대 표 수 = max_tokens / 표 1개 추정   (소수점 버림, 최소 1)
```

| 설정 | 표 1개 추정 | 1회 최대 표 수(`max_tokens: 4000`) |
| --- | --- | --- |
| 모니모 값(`search_terms` 적지 않음 = 8개 몫) | 1,080 | 3 |
| 모니모 값 + `search_terms: 0` | 840 | 4 |
| 모니모 값 + `search_terms: 5` | 990 | 4 |
| 키를 모두 지운 기본값 + `search_terms: 0` | 1,425 | 2 |

표가 이보다 많으면 여러 번 나눠 호출하고, `concurrency`(기본 8)만큼 동시에 보냅니다. 레코드 단위 문서는 한 파일 안 모든 레코드의 표를 모아 나눕니다. 예를 들어 상품설명(생명) 샘플(LLM 에 보내는 표 3개)을 `max_tokens: 2000`으로 실행하면, `search_terms`를 적지 않았을 때는 1회 최대 1개라 3번, `search_terms: 0`이면 1회 최대 2개라 2번 호출합니다.

#### 주석으로만 있는 표 설명 옵션

config.yaml 에 주석으로만 있어 기본값으로 동작합니다. 바꿀 때는 주석을 풉니다.

| 키 | 기본값 | 뜻 |
| --- | --- | --- |
| `concurrency` | `8` | 동시에 보내는 호출 수. 늘리면 표가 많은 문서가 빨라지지만 LLM 서버 부하가 늘어납니다 |
| `temperature` | `0.0` | 생성 무작위성. 올리면 같은 표라도 실행마다 설명 문장이 달라질 수 있습니다 |
| `timeout` | `300`(초) | 호출 1회 제한 시간. 넘기면 실패로 보아 `llm_call_failure: fail`에 따라 문서가 실패합니다 |
| `before_items` · `after_items` | `3` · `2` | 표 앞·뒤에서 LLM 에 함께 보내는 본문 항목 수 |
| `max_context_chars` | `1500` | 앞·뒤 문맥 각각의 최대 글자 수 |
| `skip` | 아래 | LLM 에 보내지 않을 표 종류 |

`skip`의 기본값은 `single_value_table: true`, `nested_table: true`, `duplicate_table: false`, `self_describing_table: false`, `long_text_table: 0`입니다(각 키의 뜻은 [부록 A.2](#table_text_description--이-문서-유형의-표-설명-설정)). 모니모의 product\_slf·product\_ssf 규칙 파일은 `duplicate_table: true`, `long_text_table: 100`으로 덮어씁니다. 예를 들어 상품설명(생명) 표 6개 샘플은 3개만 LLM 에 보내고, 제외한 표에는 설명이 붙지 않습니다. `skip`은 config.yaml 보다 문서 유형별 규칙 파일에서 정하는 편이 안전합니다.

### D.4 파싱 결과 형식 (`output`)

#### `output.format`

파싱 결과의 형식입니다. 모니모 값 `docling`, 기본값 `json`입니다. 청킹 단계가 `docling` 형식을 입력으로 받으므로 바꾸지 않습니다. 다른 값으로 바꾸면 product\_slf·product\_ssf 규칙 파일의 `header_from`이 `output.format: docling`에서만 쓸 수 있어 처리기 준비가 실패합니다. 모르는 값(예: `docx`)은 경고 후 `json`으로 바뀌어 같은 이유로 실패합니다.

#### `output.table_format`

레코드 단위 청크를 만드는 문서(cs\_ssf, event\_ifp, product\_hpp 등)에서 표를 글로 쓰는 형식입니다. 문서 단위 문서의 표 모양은 청킹 config.yaml 의 `output.table_format`이 정합니다([부록 E.4](#e4-표-형식-output)). 모니모 값 `markdown`, 기본값 `html`이며, `auto`는 병합 셀·여러 줄 헤더가 있는 표만 html, 나머지는 markdown 입니다.

- 표가 든 레코드의 청크 본문 모양이 바뀝니다. markdown 은 병합 셀을 표현하지 못해 헤더의 상하 관계가 사라지고, html 은 셀 안의 굵게(`**`) 표시가 빠지고 표 제목이 `<caption>`으로 남습니다.
- cs\_ssf 는 `BIZ_ID`를 본문(`CONTENT`)으로 만든 hash 로 정하므로 표가 든 레코드의 `BIZ_ID`가 바뀝니다. 표가 없는 레코드와 다른 문서 유형(event\_ifp 등)의 `BIZ_ID`는 바뀌지 않습니다.

예: 고객센터(화재) 샘플

| 레코드 | `markdown`(모니모 값) | `html` | `auto` |
| --- | --- | --- | --- |
| 휴대품과 소지품 보상(표 있음) | `SSF_CS_a6acdd4d68eec5a6` | `SSF_CS_6a7063fd2d749c78` | `SSF_CS_a6acdd4d68eec5a6` |
| 누수 사고 보상 범위(표 있음) | `SSF_CS_1f90836ac2493a0a` | `SSF_CS_5f2f105ab885e6bc` | `SSF_CS_1f90836ac2493a0a` |
| 중도 해지 시 환급금(표 없음) | `SSF_CS_fa409814fcd78a44` | 같음 | 같음 |

`auto`는 이 샘플의 표에 병합 셀이 없어 markdown 과 같은 결과입니다.

- 바꾸지 않는 것을 권장합니다. 바꿔야 하면 청킹 config.yaml 의 `output.table_format`도 같은 값으로 바꾸고, cs\_ssf 는 전체를 다시 적재합니다. 이전 `BIZ_ID`의 행을 정리하는 방법은 담당자에게 확인합니다.
- 모르는 값(예: `xml`)은 경고 `Unknown table_format 'xml', falling back to 'html'`을 남기고 `html`로 동작합니다. 경고만 보고 넘어가면 cs\_ssf 의 `BIZ_ID`가 바뀐 채 적재됩니다.
- 요청 `params`의 `table_format`은 청킹 단계에만 적용됩니다.

### D.5 페이지 구조 인식 (`layout`)

PDF 와 PDF 로 바꿔 파싱하는 형식(HWP·DOC·DOCX·PPT·이미지)에만 쓰입니다. 현재 모니모 원천(JSON·마크다운·HTML·엑셀·구분자 텍스트)은 layout 서버를 부르지 않으므로 이 값을 바꿔도 결과가 바뀌지 않습니다.

| 키 | 모니모 값 | 기본값 | 뜻 |
| --- | --- | --- | --- |
| `layout_model_type` | `genos_layout` | `genos_layout` | 구조 인식 모델. `docling_layout`은 서버 없이 내장 모델을 씁니다 |
| `genos_layout.model_preset` | `layout` | — | layout 서버 접속 정보 이름 |
| `genos_layout.page_batch_size` | `128` | `32` | 한 번에 보내는 페이지 수. 늘리면 빨라지지만 서버 부하가 커집니다 |
| `genos_layout.max_completion_tokens` | `16384` | `16384` | 페이지당 응답 길이 상한. 넘은 페이지는 구조만 받고 글자는 따로 채웁니다 |
| `genos_layout.model` | `dots-mocr` | `dots-mocr` | layout 서빙의 모델 이름 |
| `genos_layout.timeout` | `3600` | `1200` | 페이지당 제한 시간(초). 넘은 페이지는 구조만 받고 글자는 따로 채웁니다 |
| `genos_layout.repetition_penalty` | `1.15` | `1.15` | 같은 말 반복 억제 강도. `1.0`은 억제 없음 |

layout 호출 실패는 `llm_call_failure` 대상이 아닙니다. 요청 `params`로 바꿀 수 없습니다.

### D.6 주석으로만 있거나 파일에 없는 옵션

#### `formats.xlsx.processing_mode` · `formats.xlsx.tabular.header_row`

엑셀·csv 를 행 단위(`tabular`)로 읽을지 표가 든 문서(`docling`)로 읽을지와, 행 단위일 때의 헤더 행 번호입니다. 기본값은 `tabular` · `0`(제목·여러 줄 헤더 자동 판정)입니다.

- `processing_mode`: 규칙 파일이 있는 행 단위 문서 유형(term_ifp·menu_ifp)은 규칙 파일이 먼저 처리하므로 `docling`으로 바꿔도 결과가 같습니다. doc_type 이 없거나 규칙 파일이 없는 엑셀에만 영향이 있습니다.
- `header_row: N`: N번 행(0부터)을 헤더로 고정하고 위 행을 버립니다. term_ifp·menu_ifp 에도 적용되므로, 실제 헤더 행과 다르게 적으면 `필수 Excel 컬럼 매핑 실패`(`PARSE_D001`)로 실패합니다. 자동 판정이 헤더를 잘못 찾는 원본이 들어올 때만 지정합니다.

#### `formats.ppt.page_description`

PPT 페이지 이미지를 VLM 에 보내 받은 페이지 설명을 본문에 넣습니다. 켜면 그림·도표 내용도 검색 대상이 되지만 페이지마다 VLM 호출이 생겨 느려집니다. 모니모 원천에는 PPT 가 없으므로 켤 필요가 없습니다.

#### `ocr`

이미지 속 글자를 OCR 로 읽을지 정합니다. `genos_layout`이 이미 이미지 속 글자를 읽으므로 대부분 필요 없습니다. `ocr_mode`의 기본값은 `disable`이고, `force`는 항상 OCR, `auto`는 판정 LLM 이 필요하다고 답하거나 깨진 글자·글자 없는 페이지가 있으면 OCR 로 다시 변환합니다. PDF·이미지 계열에만 영향이 있으며, 요청 `params`의 `ocr_mode: "auto"`나 `processor.py`의 `CONFIG_BY_DOC_TYPE`에 `"ocr.ocr_mode": "auto"`로 문서·문서 유형별로 켤 수 있습니다.

#### 파일에 없는 옵션

모니모 config.yaml 에는 다음 항목이 주석으로도 없으며 모두 코드 기본값으로 동작합니다. 추가하기 전에 담당자에게 확인합니다.

- `pdf_output`(변환한 PDF 보관): 기본은 요청이 끝나면 삭제합니다.
- `pdf_pipeline`(PDF 파싱 방식), `formats.html`, `formats.md`, `model_presets`(이 activity 만의 preset 조정, [부록 A.6](#a6-모델-서빙-연결-설정)), `guardrail`, `whisper`.
- `enrichment`의 `toc`·`metadata`·`doc_summary`·`image_description`·`table_description`. 항목이 없으면 꺼진 것과 같으며, 요청 `params`의 `toc`·`doc_summary`·`img_desc`·`table_desc`로 켜려 해도 설정 항목이 없으면 켜지지 않습니다.

---

## 부록 E. 청킹 옵션 상세 (config.yaml)

[2.4](#24-청킹-옵션-configyaml) 표에 있는 청킹 config.yaml 옵션의 상세 설명입니다. 예시는 모니모 파싱 설정으로 표 설명을 끄고(`table_text_desc: 0`) 파싱한 실제 샘플에 청킹 옵션만 바꿔 실행한 결과이며, 아래 이름으로 부릅니다.

| 이름 | doc\_type | 특징 |
| --- | --- | --- |
| 상품(소) | product\_slf | 2쪽 분량, 짧은 섹션 4개와 작은 표 2개 |
| 상품(대) | product\_slf | 병합 셀이 많은 큰 표가 있는 상품요약서 |
| 관심소식 | news\_ifp | 섹션 제목이 없는 HTML 기사 |
| 고객센터 | cs\_slf | 문의 4건 |
| 고객센터(표) | cs\_ssf | 답변 안에 표가 있는 문의 5건 |
| FAQ | faq_ifp | 질문 2건 |

### E.1 청크 크기 (`chunk_size`·`min_chunk_size`·`tokenizer_type`)

#### `chunking.chunk_size`

청크 하나의 최대 크기입니다. 기본 단위는 글자 수이고, `HEADER:` 줄도 이 크기 안에 포함해 셉니다. 모니모 값은 `1500`이며 `0`은 크기로 나누거나 합치지 않는다는 뜻입니다.

- 문서 단위 유형: 섹션 경계를 지키면서 `chunk_size`를 넘는 섹션만 다시 나눕니다. 값이 `min_chunk_size`(기본 1024)보다 작으면 경고를 남기고 1024 로 올려서 씁니다.
- 행·레코드 단위 유형: 레코드 하나가 `chunk_size`를 넘을 때만 나눕니다. 1024 하한은 적용되지 않고, 나뉜 조각마다 `body.repeat` 필드(예: `문의유형:`·`제목:` 줄)와 레코드의 필드 값이 그대로 다시 붙습니다. 나누는 대상은 규칙 파일이 `body.split: true`인 유형(cs\_\*·faq·menu·term·event\_ifp·music\_ifp·chartview\_sss)과 product\_hpp 입니다.
- 표 하나의 헤더 행과 반복 필드만으로 `chunk_size`를 넘으면 그 표 청크는 더 나누지 못하고 `chunk_size`를 넘긴 채 남습니다(경고 `표 chunk 가 chunk_size(…) 초과로 남음`).

예: 상품(대)

| 설정 | 청크 수 | 청크 길이(글자) |
| --- | --- | --- |
| `chunk_size: 1500` (모니모 값) | 8 | 247, 1467, 255, 1362, 1286, 1181, 1485, 1188 |
| `chunk_size: 3000` | 3 | 1855, 1362, 2097 |
| `chunk_size: 0` | 3 | 1855, 1362, 2097 (섹션마다 1개) |
| `chunk_size: 800` | 21 | 247 \~ 1005 (경고: `chunk_size=800 가 하한 chunking.min_chunk_size(1024) 미만: 1024 으로 올림`) |
| `chunk_size: 800`, `min_chunk_size: 0` | 25 | 161 \~ 863, 단 표 청크 1개는 1485 (헤더 행이 길어 더 나눌 수 없음) |

`chunk_size: 800`만 바꾸면 실제로는 1024 로 동작합니다. 800 으로 쓰려면 `min_chunk_size`도 함께 낮춥니다.

예: 고객센터. 레코드 길이가 131\~220자라 `chunk_size: 1500`·`300`에서는 모두 4건 그대로입니다. `chunk_size: 120`으로 내리면 긴 레코드가 여러 조각으로 나뉘고 조각마다 반복 필드가 붙습니다. 조각끼리는 `recursive.chunk_overlap`(기본 100자)만큼 겹쳐 청크가 29건이 되었고, `recursive.chunk_overlap: 0`이면 10건입니다([E.7](#e7-그-밖의-옵션)).

```text
[chunk_size: 120, 조각 하나]
문의유형: 보험
제목: 보험금 청구는 어떻게 하나요?
2) 진단서와 영수증을 첨부합니다. 3) 접수 후 3영업일 내에 ...
```

#### `chunking.min_chunk_size`

문서 단위 유형에서 `chunk_size`의 하한입니다. 모니모 config.yaml 에 없어 기본값 `1024`로 동작하며, `0` 이하이면 하한을 두지 않습니다. embedding 모델 입력이 짧아 1024자보다 작은 청크가 필요할 때만 낮춥니다. 행·레코드 단위 유형에는 적용되지 않습니다. 요청 `params`로 바꿀 수 없고, 정수가 아닌 값은 경고 후 1024 를 씁니다.

#### `chunking.tokenizer_type` · `tokenizer_path` · `tokenizer_id`

문서 단위 유형에서 `chunk_size`를 무엇으로 셀지 정합니다. `char`(기본)=글자 수, `huggingface`=embedding 모델 tokenizer 의 토큰 수입니다. 그 밖의 값은 경고 후 `char`로 처리합니다. 행·레코드 단위 유형은 항상 글자 수로 셉니다.

- `huggingface`일 때 `tokenizer_path` 폴더가 없으면 `tokenizer_id`(기본 `sentence-transformers/all-MiniLM-L6-v2`)를 인터넷에서 내려받습니다. 외부망이 막힌 환경에서는 청킹이 실패하므로 `tokenizer_path`에 tokenizer 폴더를 지정합니다.
- 같은 `chunk_size`라도 단위가 바뀌므로 청크 길이와 개수가 크게 달라집니다. 예: 상품(대)를 기본 tokenizer 의 `huggingface`로 바꾸면 청크가 8개에서 17개(255\~1125자)가 되었습니다. 실제 사용할 embedding 모델의 tokenizer 로 다시 확인합니다.

### E.2 나누는 방식 (`chunk_mode`·`character.chunk_overlap`·`short_chunk_size`)

#### `chunking.chunk_mode`

문서 단위 유형의 청크 경계를 정하는 방식입니다. 행·레코드 단위 유형에는 영향이 없습니다(고객센터에서 `character`로 바꿔도 4건 그대로).

| 값 | 동작 | 쓰는 경우 |
| --- | --- | --- |
| `section` (모니모 값, 기본) | 섹션 하나가 청크 하나입니다. `chunk_size`를 넘는 섹션만 나누고, 제목만 있는 청크는 이웃과 합칩니다 | 섹션 단위 검색이 맞는 상품요약서 |
| `section_merge` | 이어지는 섹션들을 `chunk_size`까지 한 청크로 합칩니다. 큰 섹션은 나눕니다 | 짧은 섹션이 많아 청크가 지나치게 잘게 나올 때 |
| `character` | 섹션을 무시하고 본문을 `chunk_size` 글자씩 채워 자릅니다. `HEADER:` 줄을 붙이지 않고 `table_as_chunk`·짧은 청크 합치기도 쓰지 않습니다 | 섹션 구조가 없거나 의미가 없는 문서 |

- 이웃 청크가 이미 `chunk_size`에 가까우면 제목만 있는 청크를 합치지 못하고 남깁니다.
- 옛 이름 `split_only`(=`section`)·`resize_all`(=`section_merge`)와 `0`/`1`도 받습니다. 그 밖의 값은 기동 실패가 아니라 경고 후 `section`으로 처리합니다(`chunking.chunk_mode='sectoin' 미지원: section 으로 처리함`).

예: 상품(소). 섹션 4개(`원문 1쪽`\~`원문 4쪽`)가 짧은 문서입니다.

| 설정 | 청크 수 | 첫 청크 앞부분 |
| --- | --- | --- |
| `section` | 2 | `HEADER: 삼성 s교통상해보험(2501)(무배당) 상품요약서 > (원문 1쪽 - 상품요약서 \| 원문 2쪽 - 상품의 특이사항)` |
| `section_merge` | 1 | `HEADER: … > (원문 1쪽 - 상품요약서 \| 원문 2쪽 - … \| 원문 3쪽 - … \| 원문 4쪽 - 보험금 지급사유)` |
| `character` | 1 | `출시일: 20260112` (`HEADER:` 줄 없음) |

`section`인데 섹션 2개가 한 청크로 합쳐진 것은 product\_slf 의 짧은 청크 합치기(`body.merge_short: 200`) 때문입니다(아래 `short_chunk_size`). 섹션이 큰 상품(대)에서는 `section`과 `section_merge`의 결과가 같고(둘 다 8개), `character`는 4개(1486, 1484, 1485, 597자)이며 섹션 중간에서도 잘립니다. 섹션 제목이 없는 관심소식은 세 방식 모두 2개이며, 이 유형에서는 `chunk_size`가 결과를 정합니다(`chunk_size: 1024`이면 4개).

#### `chunking.character.chunk_overlap`

`chunk_mode: character`일 때 이웃 청크가 겹치는 글자 수입니다. 다른 방식에서는 쓰지 않습니다. 기본값은 `0`입니다.

- 예: 상품(대), `character`에서 `0`이면 4개(1486, 1484, 1485, 597자), `200`이면 4개(1486, 1482, 1482, 1200자). 경계 앞뒤 문맥이 이어지는 대신 겹친 만큼 중복 본문이 늘어납니다.

#### `chunking.short_chunk_size`

본문(`HEADER:` 줄 제외)이 이 글자 수보다 짧은 청크를 이웃 청크에 합칩니다. 문서 단위 유형에만 적용되고 `character`에서는 쓰지 않습니다. 모니모 config.yaml 에는 없어 `0`(제목만 있는 청크만 합침)으로 동작합니다.

- product\_slf·product\_ssf 는 규칙 파일의 `body.merge_short: 200`([부록 A.2](#body--청크-본문-구성))이 적용됩니다. 우선순위는 요청 `params.short_chunk_size` > 규칙 파일의 `body.merge_short` > 이 값이므로, 이 값을 적어도 두 유형에는 반영되지 않습니다. `body.merge_short`는 파싱 결과에 실려 오므로 청킹 호출에 doc\_type 이 없어도 적용됩니다.
- 합칠 때 `chunk_size`를 넘기지 않습니다. 양쪽 이웃이 모두 가득 차 있고 본문을 옮겨 올 수도 없으면(예: 표) 짧은 채로 남습니다. 표만 담은 청크는 합치는 대상이 아닙니다.
- 음수·실수·`true`/`false`를 적으면 기동 실패입니다.

예: 상품(소)는 기본(`merge_short: 200` 적용) 2개(384, 307자)이고, 요청 `short_chunk_size: 0`이면 섹션마다 1개씩 4개(234, 183, 166, 174자)입니다. 상품(대)는 짧은 청크(247·255자)의 이웃이 모두 1400자 이상이라 `short_chunk_size: 500`으로 올려도 8개 그대로입니다.

### E.3 청크 모양 (`include_chunk_header`·`table_as_chunk`)

#### `chunking.include_chunk_header`

문서 단위 유형의 청크 첫 줄에 `HEADER: <문서 제목> > <섹션 경로>`를 붙일지 정합니다. 모니모 config.yaml 에는 주석으로만 있어 기본값 `true`로 동작합니다.

- 행·레코드 단위 유형에는 이 줄이 붙지 않습니다(나뉜 조각마다 붙는 식별 줄은 규칙 파일의 `body.repeat`가 정합니다). 섹션 제목이 없는 문서(관심소식)와 `chunk_mode: character`에서도 붙지 않습니다.
- `HEADER:` 줄은 `chunk_size` 안에 포함해 세므로, 끄면 본문을 담을 자리가 늘어 청크 경계가 바뀝니다.
- 끄면 청크 안에서 어느 상품의 어느 섹션인지가 사라져 검색 품질이 떨어질 수 있습니다. 특히 둘째 청크부터는 문서 제목이 본문에 없을 수 있습니다.

예: 상품(대)

| 설정 | 청크 수 | 첫 청크 앞부분 |
| --- | --- | --- |
| `true` (기본) | 8 | `HEADER: 인터넷치아보험 span 표 재현 상품요약서 > 원문 5쪽 - 2. 보험금 지급사유` ⏎ `출시일: 20261018` … |
| `false` | 7 | `출시일: 20261018` ⏎ `인터넷치아보험 span 표 재현 상품요약서` … |

`false`에서는 섹션 제목 한 줄만 담긴 63자 청크가 생겼습니다. 앞 청크와 뒤 표 청크가 모두 가득 차 합치지 못한 경우입니다.

#### `chunking.table_as_chunk`

표를 앞뒤 본문과 같은 청크에 둘지, 표만 담은 청크로 뗄지 정합니다. 모니모 값 `false`(표를 본문과 같은 청크에 넣음), 기본값 `true`입니다. `chunk_mode: character`에서는 쓰지 않습니다.

- `true`면 표 청크에도 `HEADER:` 줄(문서 단위)이나 반복 필드(행·레코드 단위)가 붙습니다. 대신 표 앞의 설명 문장과 표가 다른 청크로 갈라지고 청크 수가 늘어납니다.
- 행·레코드 단위 유형에도 적용되어, 레코드 본문 안의 표를 경계로 나눕니다. 레코드 하나가 청크 여러 개가 되고 그 청크들은 같은 필드 값(`BIZ_ID` 등)을 가집니다. 적재 쪽이 레코드당 청크 1개를 가정한다면 켜지 않습니다.
- `chunk_size`를 넘는 큰 표는 이 값과 관계없이 행 단위로 나뉘고, 나뉜 조각마다 표의 헤더 행이 반복됩니다.

예: 상품(대)는 `false` 8개 → `true` 9개입니다. 표 2개가 붙어 있던 255자 청크가 표마다 1개(167자, 173자)로 나뉘고 각각 `HEADER:` 줄이 붙었습니다. 고객센터(표)는 `false` 5개 → `true` 7개입니다.

```text
[false]  문의유형: 자동차 ⏎ 제목: [보상콜] 휴대품과 소지품 보상 여부 … ⏎ 내용: ⏎ 휴대품 ⏎ **소지품(보상가능)** ⏎ | **구 분** | **내 용** | …
[true]   문의유형: 자동차 ⏎ 제목: … ⏎ 내용: ⏎ 휴대품                       (55자)
         문의유형: 자동차 ⏎ 제목: … ⏎ **소지품(보상가능)** ⏎ | **구 분** | … (196자)
```

### E.4 표 형식 (`output`)

이 절의 네 옵션은 문서 단위 유형의 표에만 적용됩니다. 행·레코드 단위 유형은 파싱 단계가 청크 본문을 완성하므로 파싱 config.yaml 의 `output.table_format`이 표 모양을 정합니다([부록 D.4](#d4-파싱-결과-형식-output)). 고객센터(표)에서 청킹 쪽을 `table_format: html`·`table_row_serialization: false`로 바꿔도 결과가 같습니다. 두 파일의 `table_format`은 같은 값으로 둡니다.

#### `output.table_format`

청크 본문에 표를 쓰는 형식입니다.

| 값 | 결과 | 비고 |
| --- | --- | --- |
| `markdown` (모니모 값) | `\| 구분 \| 지급금액㈜ \| 보장한도 \|` 형태 | 짧습니다. 병합 셀은 각 칸에 값이 복사되고 헤더의 상하 관계가 사라집니다 |
| `html` (기본) | `<table><tbody><tr><th>구분</th>…<td rowspan="2">…` | 병합 셀을 유지하지만 태그만큼 길어집니다 |
| `auto` | 병합 셀이나 여러 줄 헤더가 있는 표만 `html`, 나머지는 `markdown` | |

- 그 밖의 값은 기동 실패가 아니라 경고(`Unknown table_format 'md', falling back to 'html'`) 후 `html`로 처리합니다. 오타를 내면 표가 html 로 바뀌므로 경고를 확인합니다.
- 예: 상품(대)는 `markdown` 8개 → `html` 11개, `auto` 10개입니다. 상품(소)의 표 청크는 `markdown` 166자 → `html` 263자가 되었습니다.

#### `output.compact_tables`

markdown 표의 칸 맞춤 공백을 없앨지 정합니다. html 표에는 영향이 없습니다. 모니모 config.yaml 에 없어 기본값 `true`(공백 없음)로 동작합니다. 공백은 검색에 도움이 되지 않고 청크 크기만 차지하므로 `true`를 유지합니다.

예: 상품(대)의 표 2개짜리 청크가 `true` 255자 → `false` 430자가 되었습니다.

```text
[true]   | 구분 | 지급금액 |
         | - | - |
         | 인레이, 온레이 | 15만원 |
[false]  | 구분                   | 지급금액   |
         |------------------------|------------|
         | 인레이, 온레이         | 15만원     |
```

#### `output.table_row_serialization`

병합 셀이 있는 표가 `chunk_size`를 넘어 행 단위로 나뉠 때, 조각마다 표 뒤에 `[표 행 요약]` 블록을 덧붙일지 정합니다. 모니모 값 `true`, 기본값 `false`입니다.

- 블록의 각 줄은 표의 한 행을 `컬럼=값 | 컬럼=값`으로 풀어 쓴 문장입니다. 값이 어느 헤더에 속하는지 드러나 검색에 유리하지만 청크가 커집니다. 헤더 행을 인식하지 못한 표는 컬럼 이름 없이 값만 `|`로 이어 씁니다.
- 병합 셀이 없는 단순한 표와, 병합 셀이 있어도 `chunk_size` 안에 들어가 나뉘지 않는 표에는 붙지 않습니다.

예: 상품(대)는 `true` 8개 → `false` 7개입니다. `true`에서는 큰 표의 조각 4개 끝에 아래 블록이 붙었습니다(이 표는 헤더 행을 인식하지 못해 값만 나열됨).

```text
[표 행 요약]
특약명 | 지급사유 | 1년이내 | 1년초과
소액질병보장특약VII D(무배당, 무해지환 급금형) | □ 소액질병진단보험금 - 피보험자가 … | 150만원 | 300만원
```

#### `output.table_text_formats`

같은 청크 본문을 표만 다른 형식으로 바꾼 텍스트를 별도 필드로 함께 싣습니다. 모니모 config.yaml 에 없어 기본값 `[]`(싣지 않음)입니다. `"html"`을 넣으면 `text_table_html`, `"markdown"`을 넣으면 `text_table_md` 필드가 생기며 `text` 본문은 바뀌지 않습니다. 예: 상품(대)에 `["html"]`을 넣으면 청크 수와 `text`는 그대로이고 `text_table_html` 필드에 `<table><tbody>…`로 바뀐 본문이 실립니다. 형식 수만큼 응답이 커지므로 적재 쪽이 그 필드를 쓸 때만 켭니다.

### E.5 글자 정리 (`text_cleanup`)

#### `chunking.text_cleanup.mode`

검색에 방해되는 글자를 정리할지 정합니다. 문장 내용은 바꾸지 않습니다. 모니모 값 `safe`, 기본값 `off`이며 요청 `params.text_cleanup`(`safe`/`off`)이 우선합니다.

- `safe` 정리 대상: 분리된 한글 자모 복원, BOM·폭 없는 문자·제어 문자 제거, NBSP 등 특수 공백을 일반 공백으로, 전각 영숫자를 반각으로, 따옴표·대시 모양 통일, 줄 끝 공백 제거, 연속 빈 줄 1개로, 내용 없는 청크 제거. 표·코드 블록 구조는 유지합니다.
- 문서 단위와 행·레코드 단위 유형 모두에 적용되며, 행·레코드 단위에서는 청크로 실리는 필드 값도 함께 정리합니다.
- `off`로 바꾸면 아래 `rules`도 적용되지 않습니다. 요청 `params.text_cleanup: off` 하나로 사이트 규칙까지 꺼집니다. 예: 상품(대)에서 `off`로 두면 표 셀 안의 `◇ 계약일로 부터 …`의 글머리표가 그대로 남아 그 청크가 4자 길어졌습니다(1467자 → 1471자).
- `safe`·`off`가 아닌 값(오타)은 기동 실패 없이 무시되어, `rules`가 있으면 `safe`, 없으면 `off`로 동작합니다.

#### `chunking.text_cleanup.rules`

그 사이트 원천에만 있는 노이즈를 정규식으로 지우는 규칙입니다. `mode: safe`일 때만, 적은 순서대로 적용합니다. 규칙마다 이름(영문·숫자·밑줄)을 붙이고, 그 아래에 동작 키 하나를 적습니다. 모니모는 줄 맨 앞의 장식용 글머리표(•, ■○◇▣▶ 등)를 지우는 규칙 `bullet_marks` 1건을 씁니다.

```yaml
chunking:
  text_cleanup:
    mode: safe
    rules:
      bullet_marks:            # 규칙 이름
        find: '(?m)^([ \t]*)…' # 찾을 정규식(모니모 실제 값은 config.yaml 참고)
        replace: '\1'          # 바꿀 값. \1=줄 앞 들여쓰기
      toc_line:                # 추가 예: "목차" 한 줄 삭제
        line: '^\s*목차\s*$'
```

| 동작 키 | 동작 | 적용 범위 |
| --- | --- | --- |
| `line: '정규식'` | 정규식에 맞는 줄을 지웁니다. markdown 표 행(`\|`로 시작)은 건너뜁니다 | 청크로 나누기 전 본문(문서·행·레코드 단위) |
| `find: '정규식'`, `replace: '바꿀 말'` | 맞는 부분을 바꿉니다. `replace`를 생략하면 지웁니다. 표 안에도 적용됩니다 | 청크로 나누기 전 본문(문서·행·레코드 단위) |
| `chunk: '정규식'` | 맞는 청크를 통째로 버립니다. `HEADER:`를 붙이기 전 본문으로 판단합니다 | 문서 단위만(행·레코드 단위 청크에는 적용되지 않음) |

- 정규식은 작은따옴표로 감싸고 역슬래시는 한 번만 씁니다(`'\s'`). 큰따옴표로 감싸면 역슬래시를 두 번 써야 합니다(`"\\s"`).
- 규칙 이름은 오류 메시지에서 어느 규칙인지 가리키는 데 쓰입니다. 점·공백·한글이 든 이름은 기동 실패입니다.
- 예전 목록 형식(`- {find: …, replace: …}`)은 기동 실패입니다. 오류 메시지 `chunking.text_cleanup.rules: 목록 형식은 지원하지 않음, 규칙마다 이름을 붙인 형식으로 변경 필요`가 나오면 항목마다 이름을 붙여 위 형식으로 바꿉니다.
- `line`·`find`는 나누기 전에 적용되므로 청크 경계와 글자 수에 반영됩니다. 코드 블록과 인라인 코드에는 적용되지 않습니다.
- `find`로 `|`를 지우면 표가 깨지고, `[` `]`를 지우면 표 설명 앞의 `[표 검색 설명]` 라벨이 깨집니다.
- 정규식이 잘못되었거나 규칙에 `line`·`find`·`chunk`·`replace`가 아닌 키가 있으면 기동이 실패합니다(예: `chunking.text_cleanup.rules.toc_line: 미지원 키 ['lines']`, `정규식 오류: unterminated character set`).
- 규칙이 본문을 모두 지워 청크가 0건이 되면 그 문서는 실패합니다(`chunk 0건: chunking.text_cleanup 이 chunk N건을 모두 지움`).
- 요청 `params`로 바꿀 수 없습니다.

예: 고객센터에 꼬리 문구 제거 규칙 `call_hours: {find: ' ?※ 삼성생명 콜센터 운영시간[^\n]*', replace: ''}`을 추가한 경우

```text
[전] … 삼성생명 콜센터(1588-3114)를 통해 확인해 주시기 바랍니다. ※ 삼성생명 콜센터 운영시간 : 오전 09:00 ~ 오후 06:00   (220자)
[후] … 삼성생명 콜센터(1588-3114)를 통해 확인해 주시기 바랍니다.   (182자)
```

예: 상품(소)

| 추가한 규칙 | 결과 |
| --- | --- |
| `no_dividend: {find: '\(무배당\)', replace: ''}` | 2개 그대로. `HEADER:` 줄과 본문에서 `(무배당)`이 빠짐: `HEADER: 삼성 s교통상해보험(2501) 상품요약서 > …` |
| `age_table: {chunk: '가입나이'}` | 2개 → 1개. 가입나이 표가 든 청크가 통째로 빠짐 |
| `page_line: {line: '^원문 \d+쪽'}` | 2개 → 1개. `원문 1쪽 - 상품요약서` 같은 섹션 제목 줄까지 지워져 섹션 구분이 사라지고, `HEADER:` 줄이 `HEADER: 삼성 s교통상해보험(2501)(무배당) 상품요약서`만 남음 |

마지막 예처럼 `line` 규칙이 섹션 제목과 같은 글자에 맞으면 섹션 구조와 `HEADER:` 줄까지 바뀝니다. 규칙을 추가할 때는 대표 문서로 전후 청크를 비교합니다.

### E.6 이상 청크 검증 (`validation`)

모니모 설정과 `checks`·`drop_whole_document`·`limits`의 뜻은 [2.2](#22-문서-유형별-검증-설정)에 있습니다. 이 절은 처리 방식별 결과와 주의할 점입니다. 결과는 로그(`[chunk_validation]`)와 성공 응답의 `chunk_validation`에 기록됩니다. `validation`은 `chunking` 아래가 아니라 최상위(`chunking`과 같은 들여쓰기)에 적습니다.

#### `checks`

검사 이름별 처리입니다. 적은 검사만 동작하고, 적지 않은 검사는 `disabled`입니다. 모니모는 기본 검사 5개(`blank` 공백뿐, `no_content` 글자·숫자 0자, `broken_chars` 깨진 문자, `repetition` 같은 말 반복, `min_chars` 너무 짧음)를 `drop`으로 둡니다.

| 값 | 동작 | 결과 |
| --- | --- | --- |
| `disabled` | 검사하지 않습니다 | 적지 않은 것과 같습니다 |
| `report` | 기록만 합니다 | 모든 청크가 적재됩니다 |
| `drop` (기본 검사의 모니모 값) | 걸린 청크만 적재에서 뺍니다(warning 로그). `drop_whole_document` 유형은 문서 전체를 실패로 처리합니다 | 남은 청크의 순번은 다시 매깁니다. 모든 청크가 빠지면 문서 실패(`CHUNK_ALL_REJECTED`) |
| `fail` | 걸린 청크가 하나라도 있으면 문서 전체를 실패로 처리합니다 | `CHUNK_REJECTED: 불량 chunk 있어 문서 실패 처리: <파일> #<순번> (<사유>)` |

예: FAQ(질문 2건)에 일부러 `limits.min_chars.row: 200`을 주어 두 청크 모두 "너무 짧음"이 되게 한 경우

| `checks.min_chars` | 결과 |
| --- | --- |
| `report` | 2건 모두 적재(기록만) |
| `drop` | 실패: `CHUNK_ALL_REJECTED: 모든 chunk 가 검증 기준에 걸려 제외됨 (입력 2건, 사유별 {'min_chars': 2})` |
| `fail` | 실패: `CHUNK_REJECTED: 불량 chunk 있어 문서 실패 처리: … #0 (min_chars: 내용 문자 99자 < 하한 200자)` |

- 기본 검사를 `checks`에서 지우면 그 검사는 꺼집니다. 예전 설정처럼 "적지 않은 검사는 `action` 값을 따름"으로 동작하지 않습니다.
- `foreign_script`는 일본어·중국어가 정상적으로 들어가는 원천이 생기면 잘못 걸릴 수 있으므로, `fail`로 바꾸기 전에 `report`로 기록을 확인합니다.
- 값은 모든 문서 유형에 같이 적용됩니다. 문서 유형별로 다르게 둘 수 없습니다.

#### `drop_whole_document`

`drop` 검사에 걸린 청크가 있을 때 그 청크만 빼지 않고 문서 전체를 실패로 처리할 doc\_type 목록입니다. 모니모 값은 `[product_slf, product_ssf, product_hpp, news_ifp]`이고 기본값은 빈 목록입니다. `fail`·`report` 검사는 이 목록과 관계없이 각자의 값대로 처리됩니다.

청킹 호출의 `params.doc_type`으로만 유형을 판단합니다. 파싱 결과의 doc\_type 은 쓰지 않으므로, 청킹 호출에 doc\_type 이 없으면 걸린 청크만 제외됩니다.

예: 상품(소)를 섹션마다 1청크(요청 `short_chunk_size: 0`)로 나누고 `limits.min_chars.text: 150`을 준 경우

| 청킹 호출의 doc\_type | 결과 |
| --- | --- |
| `product_slf` | 문서 실패: `CHUNK_REJECTED: 불량 chunk 있어 문서 전체 보류(drop_whole_document 문서유형): … #0 (min_chars: 내용 문자 125자 < 하한 150자)` |
| 없음 | 4개 중 본문 청크 2개가 빠지고 표 청크 2개만 적재됨. 로그: `chunk 2건 제외 후 적재 진행: 사유별={'min_chars': 2}` |

doc\_type 이 빠지면 상품요약서가 일부만 적재될 수 있으므로, 적재 workflow 가 청킹 호출에도 doc\_type 을 넘기는지 확인합니다.

#### `limits`

- `min_chars`는 청크 전체 길이가 아니라 내용 문자(글자·숫자. 공백·기호·`HEADER:` 줄 제외) 수로 셉니다. 위 예의 125자 청크는 전체 길이가 234자입니다.
- 행·레코드 단위 청크는 `min_chars.row`가 기본 0 이라 "너무 짧음" 검사를 하지 않습니다. 짧은 FAQ·메뉴가 빠지지 않게 하기 위해서입니다. 표가 든 청크와 코드·수식 청크도 기본적으로 길이 검사를 하지 않습니다.
- 기준 숫자만 적고 그 검사를 `checks`에 적지 않으면 검사하지 않습니다.

#### `max_chars`

청크 최대 글자 수(`HEADER:` 줄 포함) 검사입니다. 넘은 청크는 버리지 않고 기록만 하므로 값은 `disabled`·`report`만 씁니다. 켜려면 `checks.max_chars: report`와 `limits.max_chars.count`(상한 글자 수)를 함께 적습니다. `count`를 빠뜨리면 기동이 실패합니다. 상한은 embedding 모델 입력 한도(token)를 글자 수로 환산한 값보다 조금 낮게 둡니다.

```yaml
validation:
  checks:
    max_chars: report
  limits:
    max_chars:
      count: 1200
```

예: 상품(대)에 위처럼 `1200`을 주면 청크 8개 모두 적재되고 로그에 `글자 수 상한(1200) 초과 chunk=4건 최대=1485자`가 남습니다.

### E.7 그 밖의 옵션

#### `chunking.recursive.chunk_overlap`

행·레코드 단위 유형에서 `chunk_size`를 넘는 레코드를 나눌 때 조각끼리 겹치는 글자 수입니다. 그 밖의 `elements` 형식 입력을 글자 수로 나눌 때도 씁니다. 모니모 config.yaml 에는 주석으로만 있어 기본값 `100`으로 동작하며, 음수나 정수가 아닌 값은 100 으로 처리합니다. 요청 `params.chunk_overlap`(또는 `recursive_chunk_overlap`)이 우선합니다.

`chunk_size: 1500`에서는 대부분의 레코드가 나뉘지 않아 영향이 없고, `chunk_size`를 작게 줄이면 영향이 커집니다. 예: 고객센터에 `chunk_size: 120`이면 `100`에서 29건, `0`에서 10건이 되었습니다(조각 길이는 둘 다 120자 이하).

#### `table_image.enable`

파싱 단계가 표 이미지를 저장한 문서에서, 그 이미지를 청크 결과의 `media_files`에 `type='table_image'`로 실을지 정합니다. 모니모 config.yaml 에 없어 `false`입니다. 청킹 단계가 이미지를 새로 만들지는 않습니다.

#### `guardrail.masking_enabled`

파싱 단계가 찾은 민감정보를 청크 본문에서 가림 문자열로 바꿀지 정합니다. 모니모 config.yaml 에 없어 `false`입니다. 분류 라벨(`guardrail_categories`)은 이 값과 관계없이 붙습니다.

#### `common.log_level`

로그 상세도입니다. `5`=DEBUG, `4`=INFO(모니모 값·기본), `3`=WARNING, `2`=ERROR, `1`=CRITICAL, `0`=끄기. 요청 `params`의 `log_level`은 반영되지 않습니다. 디버깅할 때만 `5`로 올립니다.

### E.8 잘못 적었을 때의 동작

| 잘못 적은 곳 | 동작 |
| --- | --- |
| `validation` 아래 값·키 오타(`checks.min_chars: skip`, `checks.char_stuter`), `checks.max_chars: report`인데 `limits.max_chars.count` 없음 | 기동 실패 |
| 예전 형식(`chunking.validation`, `enable`·`action`·`by_doc_type`·`validation.max_chars`) | 기동 실패. 오류 메시지에 옮길 위치가 나옴 |
| `text_cleanup.rules`의 정규식 오류·모르는 키·이름 없는 목록 형식 | 기동 실패 |
| `character.chunk_overlap`·`short_chunk_size`의 음수·실수·`true`/`false` | 기동 실패 |
| `chunk_mode` 오타 | 경고 후 `section` |
| `output.table_format` 오타 | 경고 후 `html` |
| `tokenizer_type` 오타 | 경고 후 `char` |
| `chunk_size`·`min_chunk_size`가 정수가 아님 | 경고 후 미지정으로 처리(`chunk_size`는 나누지 않음, `min_chunk_size`는 1024) |
| `text_cleanup.mode` 오타, `text_cleanup` 블록의 키 오타 | 경고 없이 무시. `mode`는 `rules`가 있으면 `safe`, 없으면 `off` |
| `chunking` 아래 모르는 키(예: `chunk_szie`) | 경고 없이 무시. 그 값은 적용되지 않음 |

경고만 남는 항목은 기동은 되지만 의도와 다르게 동작하므로, 설정을 바꾼 뒤에는 단건 실행 로그의 경고와 `chunk 설정:` 줄을 확인합니다.
