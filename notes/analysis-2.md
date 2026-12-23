# 문제 2 원인 분석 — 골드 회원 금액이 화면마다 다르다

코드는 고치지 않았다. 2단계(원인 · 범위) 기록이다.

## 1. 요청 주소에서 코드까지

| 화면 | 주소 → 뷰 | 템플릿 → 계산 |
|---|---|---|
| 목록 | `catalog/urls.py:9` → `views.product_list` | `templates/catalog/product_list.html:22` → `catalog/templatetags/member.py:14-18` |
| 상세 | `catalog/urls.py:10` → `shop_views.product_detail` | 계산 `catalog/shop_views.py:17-19` → `product_detail.html:9` |
| 장바구니 | `catalog/urls.py:12` → `shop_views.cart_view` | 계산 `catalog/shop_views.py:68-73` → `cart.html:13-20` |
| 주문 | `catalog/urls.py:15` → `shop_views.order_create` | 계산 `catalog/shop_views.py:91-99`, `OrderLine` · `Order`에 저장 |
| 주문 완료 | `catalog/urls.py:16` → `shop_views.order_complete` | 저장된 값을 `order_complete.html:12-19`가 표시 |
| 헤더 배너 | 모든 화면 (`templates/base.html:57`) | `templates/partials/header_extra.html:11` 고정 문구 |

## 2. 원인: 회원가 계산이 네 곳에 따로 있고 장바구니만 반올림한다

정가 4,350원, 골드 10%(`bakery/settings.py:69`).

| 곳 | 코드 | 계산 | 결과 |
|---|---|---|---|
| 상세 | `shop_views.py:18-19` | 4350 × 90 // 100 = 3915, 3915 − (3915 % 10 = 5) | 3,910원 |
| 목록 | `member.py:17-18` | 상세와 같은 식 | 3,910원 |
| 장바구니 | `shop_views.py:70` | 4350 × 0.9 = 3915.0, `quantize(1E1, ROUND_HALF_UP)`: 391.5 → 392 → 3920 | 3,920원 (2개 7,840원) |
| 주문 | `shop_views.py:92` | int(4350 × 0.9) // 10 × 10 = 3910 | 3,910원 (2개 7,820원) |

본 두 금액(3,910원 · 3,920원)이 이 계산으로 그대로 나온다. 차이 10원 × 2개 = 20원이 장바구니 합계(7,840원)와 주문 금액(7,820원)의 차이와 같다.

### 걸러 낸 후보

| 후보 | 아닌 이유 |
|---|---|
| 설정값이 잘못됨 | 10%로 계산한 상세 값이 규칙과 같다 |
| 표시 형식 필터 `won` | `bakery_format.py:9-12`는 정수에 쉼표만 찍고 두 화면이 함께 쓴다 |
| 장바구니에 옛 가격이 남음 | 세션에는 slug와 수량만 있고(`shop_views.py:47-49`) 가격은 화면을 열 때 읽는다(`:62`) |
| 컨텍스트 프로세서 | `context_processors.py:6-13`은 가격을 계산하지 않는다 |
| 부동소수점 오차 | 4350 × 0.9는 3915.0이 된다(손 계산, 잰 값 3,920원과 일치). 차이는 반올림 방식에서 나온다 |

## 3. 할인율을 15%로 바꿀 때 지금 고쳐야 하는 곳: 4곳

| 구분 | 파일:줄 | 내용 |
|---|---|---|
| 설정 | `bakery/settings.py:69` | `"gold": 10` |
| 계산 | `catalog/shop_views.py:70` | `product.price * 0.9` (장바구니) |
| 계산 | `catalog/shop_views.py:92` | `product.price * 0.9` (주문) |
| 문구 | `templates/partials/header_extra.html:11` | 「골드 회원 10% 할인」 |

- 설정을 따라가는 곳: `shop_views.py:17`(상세), `member.py:16`(목록).
- 주석 `shop_views.py:69` · `:92`의 「10%」는 동작에 영향이 없지만 낡은 설명이 된다(4곳에 세지 않음).
- 측정(`harness/results/2/measure-repro.json`): 15%로 덮어쓰면 설정 반영 화면 2/5, 설정 참조 2곳, 하드코딩 3곳, 「15%로 바꿀 곳」 4.
- 끝자리 처리 규칙의 사본도 4곳이다(`shop_views.py:19` · `:70` · `:92`, `member.py:18`).

## 4. 고치는 방법 비교

| | 방법 A (추천): 계산을 한 곳으로 | 방법 B: 틀린 곳만 각각 고치기 |
|---|---|---|
| 내용 | 새 `catalog/pricing.py`에 `discount_rate(tier)` · `member_price(price, tier)`. 네 곳이 호출하고, 배너 할인율은 컨텍스트 프로세서가 받아 넘긴다 | 장바구니 · 주문 줄에서 설정을 읽어 버림 계산을 하고, 배너에 설정값을 넘긴다 |
| 파일 | 5개 | 3개(`shop_views.py` · `context_processors.py` · `header_extra.html`) |
| 결과(추측) | 장바구니 3,910 / 7,820원, 15% 반영 5/5, 설정 참조 1곳, 하드코딩 0곳 | 금액과 15% 반영은 맞아도 설정 참조 3곳 이상, 계산 사본 4개 |
| 제약 | 제약 1~4 지킴 | 제약 2 위반(화면 코드에 끝자리 규칙), G2 실패 |
| 깨지기 쉬운 곳 | 일반 등급은 정가를 그대로 돌려줘야 한다 | 사본끼리 다시 어긋날 수 있다 |

### 방법 A에서 지킬 점

- 일반 등급(할인율 0)에도 10원 미만 버림을 적용하면 끝자리가 있는 정가에서 P1이 깨진다. 지금 장바구니 · 주문은 일반이면 정가를 그대로 쓴다(`shop_views.py:71-72` · `:93-94`).
- 설정에 접근하는 줄은 `pricing.py` 한 곳만 둔다(G2).
- 설정값(`bakery/settings.py`)과 금액 표시 형식은 바꾸지 않는다(제약 3 · 4).

### 뮤테이션

`round-not-floor` · `basic-gets-discount` · `cart-ignores-quantity` · `banner-wrong-rate`는 「고치기 전에만」이고, 방법 A는 이들이 겨누는 줄을 옮긴다. 그래서 수정 전(3단계)에 돌려야 한다. `extra-literal` · `second-setting-read`는 파일 끝에 덧붙이는 방식이라 수정 뒤에도 적용된다.

## 5. 수정 범위

- 수정 파일: `catalog/pricing.py`(새) · `catalog/shop_views.py` · `catalog/templatetags/member.py` · `catalog/context_processors.py` · `templates/partials/header_extra.html`
- 건드리지 않을 파일: `bakery/**` · `catalog/models.py` · `catalog/views.py` · `catalog/urls.py` · `catalog/templatetags/bakery_format.py` · `templates/base.html` · `templates/catalog/**` · `catalog/migrations/**` · seed · `reservations/**` · `templates/reservations/**` · 검증 도구 · 제공 테스트 도구

## 6. 함께 영향받는 화면

목록 · 상세 · 장바구니 · 주문 완료(금액). 배너와 컨텍스트 프로세서는 홈과 픽업 예약 화면을 포함한 모든 화면에서 실행된다.

## 7. 지킬 기능 후보

- 지킬 기능 표의 P1~P4
- 표에 없는 새 기능: 상세의 재료 · 매장 재고 · 리뷰, 머리글의 회원 등급 선택 · 장바구니 개수, 장바구니의 등급 이름, 빈 장바구니는 주문하지 않음, 주문 뒤 장바구니 비움

## 남은 어긋남 · 빈틈

- 검사 도구의 하드코딩 검사(`harness/problems/p2_member_price.py:42`)는 `0.9`와 `10%`만 찾는다. 끝자리 처리 사본이나 `90 // 100` 같은 표기는 못 잡으므로, G2가 통과해도 제약 2를 다 지켰다는 뜻은 아니다.
- `notes/problems.md` 「요청 2」는 첫 문장뿐이고 숫자 · 측정 지표 · 유지 조건 · 제외 범위가 없다.
