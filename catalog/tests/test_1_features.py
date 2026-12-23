"""문제 1 회귀 테스트: 고치기 전후에 화면에 보이는 기능이 그대로인지 확인한다.

기대값은 업무 규칙(docs/rules-1.md, 회원가는 docs/rules-2.md)으로 계산한 값이다.
"""

import re

from django.test import TestCase, override_settings

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows


class ProductListTestCase(TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)

    def rows(self, url="/products/"):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, f"{url} → 상태 코드 {response.status_code}번")
        return read_rows(response.content)

    def row(self, name, url="/products/"):
        return by_name(self.rows(url))[name]


class ListTest(ProductListTestCase):
    # 기능: 판매 중인 상품만 목록에 보인다 (R1) · F-CATALOG-001 · T-CATALOG-001-FUNC-001
    # 경우: 판매 중 3개 + 판매 중지 1개 → 3줄
    def test_r1_only_active_products(self):
        for name in ["녹차 롤", "딸기 롤", "호두 롤"]:
            make_product(name, self.cake)
        make_product("단종 롤", self.cake, is_active=False)
        self.assertEqual(names(self.rows()), ["녹차 롤", "딸기 롤", "호두 롤"], "판매 중 3개 + 판매 중지 1개 → 3줄이어야 한다")

    # 기능: 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다 (R2) · F-CATALOG-002 · T-CATALOG-002-FUNC-001
    # 경우: 식빵(순서 2) 「우유 식빵」, 케이크(순서 1) 「호두 롤」 「녹차 롤」 → 녹차 롤, 호두 롤, 우유 식빵 순
    def test_r2_category_order_then_name(self):
        bread = make_category("식빵", "bread", display_order=2)
        make_product("우유 식빵", bread)
        make_product("호두 롤", self.cake)
        make_product("녹차 롤", self.cake)
        self.assertEqual(names(self.rows()), ["녹차 롤", "호두 롤", "우유 식빵"], "종류 순서 → 가나다순이어야 한다")

    # 기능: 상품명을 누르면 그 상품의 상세 화면으로 간다 (R6) · F-CATALOG-006 · T-CATALOG-006-FUNC-001
    # 경우: slug cake-001 · cake-002의 상품명 링크 → /products/cake-001/ · /products/cake-002/, 「호두 롤」 상세가 열림
    def test_r6_name_links_to_detail(self):
        make_product("녹차 롤", self.cake, slug="cake-001")
        make_product("호두 롤", self.cake, slug="cake-002")
        rows = by_name(self.rows())
        self.assertEqual(rows["녹차 롤"]["href"], "/products/cake-001/")
        self.assertEqual(rows["호두 롤"]["href"], "/products/cake-002/")
        response = self.client.get(rows["호두 롤"]["href"])
        self.assertContains(response, '<h1 id="product-name">호두 롤</h1>', html=True)


class IngredientTest(ProductListTestCase):
    # 기능: 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다 (R3) · F-CATALOG-003 · T-CATALOG-003-FUNC-001
    # 경우: 재료 3개(밀가루 · 버터 · 달걀) → 「달걀, 밀가루, 버터」
    def test_r3_three_ingredients(self):
        make_product("세 가지", self.cake, ingredients=["밀가루", "버터", "달걀"])
        self.assertEqual(self.row("세 가지")["ingredients"], "달걀, 밀가루, 버터", "재료 3개 → 「외」 없이 3개")

    # 기능: 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다 (R3) · F-CATALOG-003 · T-CATALOG-003-FUNC-002
    # 경우: 재료 4개(설탕 · 밀가루 · 버터 · 달걀) → 「달걀, 밀가루, 버터 외 1개」
    def test_r3_four_ingredients(self):
        make_product("네 가지", self.cake, ingredients=["설탕", "밀가루", "버터", "달걀"])
        self.assertEqual(self.row("네 가지")["ingredients"], "달걀, 밀가루, 버터 외 1개", "재료 4개 → 3개 외 1개")

    # 기능: 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다 (R3) · F-CATALOG-003 · T-CATALOG-003-FUNC-003
    # 경우: 가나다순과 다르게 저장한 재료 5개, 다른 상품은 「호두」 1개 → 「달걀, 밀가루, 버터 외 2개」 · 「호두」
    def test_r3_sorted_and_rest_count(self):
        # 다른 상품이 재료를 먼저 만들어, 저장 순서와 가나다순이 다르게 한다
        make_product("먼저", self.cake, ingredients=["호두"])
        make_product("다섯 가지", self.cake, ingredients=["호두", "버터", "밀가루", "설탕", "달걀"])
        rows = by_name(self.rows())
        self.assertEqual(rows["다섯 가지"]["ingredients"], "달걀, 밀가루, 버터 외 2개", "재료 5개 → 3개 외 2개")
        self.assertEqual(rows["먼저"]["ingredients"], "호두", "재료 1개 → 그 상품의 재료만")


class StockTest(ProductListTestCase):
    def setUp(self):
        super().setUp()
        self.main = make_store("본점")
        self.gangnam = make_store("강남점")
        self.suwon = make_store("수원점", is_open=False)

    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-001
    # 경우: 영업 매장 0개 · 재고 없음 · 휴업 매장에만 5개 → 모두 「품절」
    def test_r4_zero_is_sold_out(self):
        make_product("수량 0", self.cake, stocks=[(self.main, 0)])
        make_product("재고 없음", self.cake)
        make_product("휴업만 있음", self.cake, stocks=[(self.main, 0), (self.suwon, 5)])
        rows = by_name(self.rows())
        for name in ["수량 0", "재고 없음", "휴업만 있음"]:
            self.assertEqual(rows[name]["stock"], "품절", f"{name}: 영업 매장 재고 0개 → 「품절」")

    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-002
    # 경우: 영업 매장 재고 1개 → 「1개」
    def test_r4_one_is_one(self):
        make_product("하나 남음", self.cake, stocks=[(self.main, 1)])
        self.assertEqual(self.row("하나 남음")["stock"], "1개", "영업 매장 재고 1개 → 「1개」")

    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-003
    # 경우: 영업 3 · 4개 + 휴업 10개 → 「7개」
    def test_r4_closed_store_excluded(self):
        make_product("세 매장", self.cake, stocks=[(self.main, 3), (self.gangnam, 4), (self.suwon, 10)])
        self.assertEqual(self.row("세 매장")["stock"], "7개", "본점 3개 + 강남점 4개 + 휴업 10개 → 7개")

    # 기능: 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-004
    # 경우: 영업 3 · 3개(재료 2개 · 리뷰 3개), 다른 상품 2개 → 「6개」 · 「2개」
    def test_r4_sum_not_inflated_or_mixed(self):
        # 리뷰 · 재료가 여러 개여도 합이 늘지 않고, 두 매장 수량이 같아도 둘 다 더하고, 상품끼리 섞이지 않는다
        make_product("같은 수량", self.cake, ingredients=["밀가루", "버터"],
                     stocks=[(self.main, 3), (self.gangnam, 3)], reviews=[5, 4, 4])
        make_product("다른 상품", self.cake, stocks=[(self.main, 2)], reviews=[1])
        rows = by_name(self.rows())
        self.assertEqual(rows["같은 수량"]["stock"], "6개", "3개 + 3개 → 6개")
        self.assertEqual(rows["다른 상품"]["stock"], "2개", "다른 상품의 재고가 섞이면 안 된다 → 2개")


class RatingTest(ProductListTestCase):
    def detail_rating(self, slug):
        html = self.client.get(f"/products/{slug}/").content.decode()
        return re.search(r'<h2>리뷰 <span class="muted">(.*?)</span></h2>', html).group(1)

    # 기능: 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (R5) · F-CATALOG-005 · T-CATALOG-005-FUNC-001
    # 경우: 보이는 리뷰 4 · 4 · 5 · 4점 + 숨김 1점 → 「4.3 (4)」
    def test_r5_round_half_up(self):
        make_product("반올림", self.cake, reviews=[4, 4, 5, 4, (1, True)])
        self.assertEqual(self.row("반올림")["rating"], "4.3 (4)", "17점 ÷ 4개 = 4.25 → 「4.3 (4)」")

    # 기능: 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (R5) · F-CATALOG-005 · T-CATALOG-005-FUNC-002
    # 경우: 5점 24개 + 4점 76개 → 「4.2 (100)」
    def test_r5_below_half_rounds_down(self):
        make_product("버림 쪽", self.cake, reviews=[5] * 24 + [4] * 76)
        self.assertEqual(self.row("버림 쪽")["rating"], "4.2 (100)", "424점 ÷ 100개 = 4.24 → 「4.2 (100)」")

    # 기능: 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (R5) · F-CATALOG-005 · T-CATALOG-005-FUNC-003
    # 경우: 리뷰 0개 · 숨김만 · 5점 1개 + 숨김 1점 → 「리뷰 없음」 · 「리뷰 없음」 · 「5.0 (1)」
    def test_r5_hidden_only_and_one_review(self):
        make_product("리뷰 0개", self.cake)
        make_product("숨김만", self.cake, reviews=[(5, True)])
        make_product("리뷰 1개", self.cake, reviews=[5, (1, True)])
        rows = by_name(self.rows())
        self.assertEqual(rows["리뷰 0개"]["rating"], "리뷰 없음", "리뷰 0개 → 「리뷰 없음」")
        self.assertEqual(rows["숨김만"]["rating"], "리뷰 없음", "보이는 리뷰 0개 → 「리뷰 없음」")
        self.assertEqual(rows["리뷰 1개"]["rating"], "5.0 (1)", "보이는 리뷰 1개 → 「5.0 (1)」")

    # 기능: 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다 (R5) · F-CATALOG-005 · T-CATALOG-005-FUNC-004
    # 경우: 상세 화면에서 4 · 4 · 5 · 4점 + 숨김 1점, 숨김만 → 「4.3 (4)」 · 「리뷰 없음」
    def test_r5_detail_rating(self):
        make_product("반올림", self.cake, slug="half", reviews=[4, 4, 5, 4, (1, True)])
        make_product("숨김만", self.cake, slug="hidden", reviews=[(5, True)])
        self.assertEqual(self.detail_rating("half"), "4.3 (4)", "상세: 4.25 → 「4.3 (4)」")
        self.assertEqual(self.detail_rating("hidden"), "리뷰 없음", "상세: 보이는 리뷰 0개 → 「리뷰 없음」")


class FreshnessTest(ProductListTestCase):
    def setUp(self):
        super().setUp()
        self.main = make_store("본점")
        gangnam = make_store("강남점")
        self.product = make_product("갱신 확인", self.cake, stocks=[(self.main, 3), (gangnam, 4)], reviews=[5])

    def set_main_stock(self, quantity):
        Stock.objects.filter(store=self.main, product=self.product).update(quantity=quantity)

    # 기능: 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다 (R7) · F-CATALOG-007 · T-CATALOG-007-FUNC-001
    # 경우: 영업 3 · 4개에서 본점을 8개로 변경 → 「7개」에서 「12개」
    def test_r7_stock_change_visible(self):
        self.assertEqual(self.row("갱신 확인")["stock"], "7개")
        self.set_main_stock(8)
        self.assertEqual(self.row("갱신 확인")["stock"], "12개", "본점 3개 → 8개로 바꾼 뒤 → 12개")

    # 기능: 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다 (R7) · F-CATALOG-007 · T-CATALOG-007-FUNC-002
    # 경우: 5점 1개에 4점 리뷰를 추가한 뒤 숨김 → 「5.0 (1)」, 「4.5 (2)」, 「5.0 (1)」
    def test_r7_review_change_visible(self):
        self.assertEqual(self.row("갱신 확인")["rating"], "5.0 (1)")
        review = Review.objects.create(product=self.product, rating=4)
        self.assertEqual(self.row("갱신 확인")["rating"], "4.5 (2)", "4점 리뷰 1개 추가 → 「4.5 (2)」")
        Review.objects.filter(pk=review.pk).update(is_hidden=True)
        self.assertEqual(self.row("갱신 확인")["rating"], "5.0 (1)", "그 리뷰를 숨긴 뒤 → 「5.0 (1)」")


class CategoryFilterTest(ProductListTestCase):
    def setUp(self):
        super().setUp()
        bread = make_category("식빵", "bread", display_order=2)
        make_product("호두 롤", self.cake)
        make_product("녹차 롤", self.cake)
        make_product("단종 롤", self.cake, is_active=False)
        make_product("우유 식빵", bread)

    # 기능: 종류를 고르면 그 종류의 판매 중인 상품만 보이고 건수가 맞으며, 없는 종류는 404다 (R8) · F-CATALOG-008 · T-CATALOG-008-FUNC-001
    # 경우: ?category=cake (케이크 판매 중 2 · 중지 1, 식빵 1) → 2줄 · 「2개」 · 「케이크 (2)」 「식빵 (1)」
    def test_r8_category_filter(self):
        response = self.client.get("/products/?category=cake")
        self.assertEqual(names(read_rows(response.content)), ["녹차 롤", "호두 롤"], "케이크 → 판매 중 2줄")
        self.assertContains(response, '<span class="muted" id="row-count">2개</span>', html=True)
        self.assertContains(response, "케이크 (2)")
        self.assertContains(response, "식빵 (1)")

    # 기능: 종류를 고르면 그 종류의 판매 중인 상품만 보이고 건수가 맞으며, 없는 종류는 404다 (R8) · F-CATALOG-008 · T-CATALOG-008-FUNC-002
    # 경우: ?category=nothing → 404
    def test_r8_unknown_category_404(self):
        response = self.client.get("/products/?category=nothing")
        self.assertEqual(response.status_code, 404, f"없는 종류 → 상태 코드 {response.status_code}번(404번이어야 한다)")


@override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
class MemberPriceTest(ProductListTestCase):
    def setUp(self):
        super().setUp()
        make_product("사천삼백오십", self.cake, price=4350)
        make_product("이천구백구십", self.cake, price=2990)
        make_product("오천", self.cake, price=5000)

    # 기능: 골드 회원의 목록에는 10원 미만을 버린 회원가가 보이고, 일반 회원에게는 회원가 칸이 없다 (R9) · F-PRICING-008 · T-PRICING-008-FUNC-001
    # 경우: 골드, 정가 4,350 · 2,990 · 5,000원 → 「3,910원」 · 「2,690원」 · 「4,500원」, 정가 칸은 「4,350원」
    def test_r9_gold_member_price(self):
        self.client.post("/member/tier/", {"tier": "gold"})
        rows = by_name(self.rows())
        self.assertEqual(rows["사천삼백오십"]["member_price"], "3,910원", "4,350원의 90% = 3,915원 → 3,910원")
        self.assertEqual(rows["이천구백구십"]["member_price"], "2,690원", "2,990원의 90% = 2,691원 → 2,690원")
        self.assertEqual(rows["오천"]["member_price"], "4,500원", "5,000원의 90% = 4,500원")
        self.assertEqual(rows["사천삼백오십"]["price"], "4,350원", "정가 칸은 그대로")

    # 기능: 골드 회원의 목록에는 10원 미만을 버린 회원가가 보이고, 일반 회원에게는 회원가 칸이 없다 (R9) · F-PRICING-008 · T-PRICING-008-FUNC-002
    # 경우: 일반, 정가 4,350원 → 회원가 칸 0개, 정가 「4,350원」
    def test_r9_basic_has_no_member_price(self):
        rows = self.rows()
        self.assertEqual([r for r in rows if "member_price" in r], [], "일반 회원 → 회원가 칸 0개")
        self.assertEqual(by_name(rows)["사천삼백오십"]["price"], "4,350원")
