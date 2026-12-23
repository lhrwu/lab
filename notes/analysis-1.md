# 문제 1 원인 분석 — 상품 목록이 점점 느려진다

코드는 고치지 않았다. 2단계(원인 · 범위) 기록이다.

## 1. 요청 주소에서 코드까지

| 순서 | 위치 | 하는 일 |
|---|---|---|
| 주소 | `catalog/urls.py:9` | `products/` → `views.product_list` |
| 뷰 | `catalog/views.py:27-40` | 판매 중 상품 목록을 만들어 템플릿에 넘긴다. 연관 데이터를 미리 읽지 않는다(`views.py:29`) |
| 템플릿 | `templates/catalog/product_list.html:17-28` | 상품 한 줄마다 종류 · 재료 · 재고 · 별점을 읽는다 |
| 모델 | `catalog/models.py:52-72` | 재료 · 재고 · 별점 속성이 부를 때마다 새 쿼리를 보낸다 |

`context_processors.member`와 머리글 템플릿은 세션만 읽으므로 쿼리를 보내지 않는다.

## 2. 원인: 상품 한 줄마다 쿼리 5번 (N+1)

| 상품 1개마다 | 코드 | 횟수 |
|---|---|---|
| 종류 이름 | `product_list.html:20` `product.category.name` (뷰에 `select_related` 없음) | 1 |
| 주요 재료 | `product_list.html:23` → `models.py:54` `self.ingredients.order_by("name")` | 1 |
| 재고 | `product_list.html:24` → `models.py:62` `self.stocks...aggregate` | 1 |
| 평균 별점 | `product_list.html:27` 의 `class` 조건과 칸 내용에서 `rating_summary`를 **두 번** 부른다 → `models.py:68` | 2 |

화면당 고정 쿼리: 상품 목록 1(`views.py:29`) + 종류 필터 1(`views.py:11`) + 종류를 고르면 종류 조회 1(`views.py:33`).

### 계산과 측정의 대조

| 화면 | 계산 | 측정 |
|---|---|---|
| 케이크 | 5×20 + 3 = 103 | 103 |
| 식빵·하드빵 | 5×120 + 3 = 603 | 603 |
| 전체 | 5×600 + 2 = 3,002 | 3,002 |

케이크 화면의 디버그 바(`?sql=1`)에서 패턴별 횟수도 확인했다: 리뷰 합계 40 · 종류 20 · 재료 20 · 재고 20 · 고정 1+1+1 = 103.

## 3. 고치는 방법 비교

| | 방법 A (추천): 미리 읽기 | 방법 B: DB에서 합계 계산 |
|---|---|---|
| 내용 | 뷰에서 `select_related("category")`와 `prefetch_related`로 재료 · 영업 매장 재고 · 보이는 리뷰를 한꺼번에 읽는다. 모델 속성은 미리 읽은 값이 있으면 쓰고, 없으면 지금처럼 조회한다 | 뷰에서 재고 합계 · 별점 합계 · 리뷰 수를 서브쿼리로 붙이고(annotate), 템플릿이 그 값을 표시한다 |
| 바꾸는 파일 | `catalog/views.py` · `catalog/models.py` (2개) | `catalog/views.py` · `templates/catalog/product_list.html` · `catalog/models.py`(반올림 · 「리뷰 없음」 계산 공유) (3개) |
| 예상 쿼리 수 | 종류 선택 6, 전체 5 | 3~4 |
| 화면 값 | 계산 코드를 그대로 쓴다 | 표시 계산을 다시 연결해야 한다. JOIN 합계를 잘못 쓰면 재고가 부풀려진다 |
| 단점 | 보이는 리뷰를 모두 메모리에 올린다 | 템플릿까지 바뀌고, 상세 화면과 계산 경로가 갈라진다 |

예상 쿼리 수는 코드를 고치지 않았으므로 **추측**이다. 고친 뒤 시간도 재지 않았다.

### 방법 A에서 지킬 점

- 미리 읽는 조건(`store__is_open=True`, `is_hidden=False`, 재료 이름순)은 `catalog/models.py`에 함수로 둔다. 뷰에 쓰면 뮤테이션 `closed-store-stock`(`catalog/models.py`만 바꾼다)이 목록에 닿지 않아 놓친다.
- 재료 정렬을 빠뜨리면 R3이 깨진다.
- 화면 결과를 캐시하지 않는다(제약 2). 미리 읽은 값은 요청 하나 안에서만 쓴다.
- 페이지를 나누지 않는다(제약 1).

## 4. 건드리지 않을 파일

`templates/**`, `catalog/shop_views.py`, `catalog/urls.py`, `catalog/context_processors.py`, `catalog/templatetags/**`, `catalog/migrations/**`, `catalog/seeding.py`, `bakery/**`, `reservations/**`, `harness/**/*.py`, 제공 테스트 도구.

## 5. 함께 영향받는 화면

| 화면 | 이유 |
|---|---|
| 상품 목록 전체 · 종류 선택 | 뷰와 모델 속성을 모두 쓴다 |
| 골드 회원의 상품 목록 | 같은 상품 목록으로 회원가 칸을 그린다(`product_list.html:22`) |
| 상품 상세 `/products/<slug>/` | `rating_summary`를 함께 쓴다(`product_detail.html:21`) |

`stock_total`과 `ingredient_names`는 목록 템플릿에서만 쓴다. 상세의 재료 · 매장별 재고는 `shop_views.py:24-25`에서 따로 조회한다. 홈의 `category_nav`는 바꾸지 않는다.

## 6. 지킬 기능 후보

- 지킬 기능 표의 R1~R7
- 표에 없는 새 기능: 종류 필터(선택한 종류만 보임 · 건수 · 없는 종류는 404), 골드 회원의 회원가 칸

`notes/keep-1.md`에는 지금 「품절」 한 줄만 있다.
