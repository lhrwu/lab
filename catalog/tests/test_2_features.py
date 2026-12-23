"""문제 2 회귀 테스트: 고치기 전후에 화면에 보이는 금액과 기능이 그대로인지 확인한다.

기대값은 업무 규칙(docs/rules-2.md)으로 계산한 값이다.
"""

from django.test import TestCase, override_settings

from catalog.models import Order
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pricing_flow import screen_prices, set_tier


@override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
class MemberPriceTest(TestCase):
    # 기능: 일반 등급에는 모든 화면에서 정가가 보인다 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001
    # 경우: 정가 4,350원 일반 · 같은 상품 골드 · 일반 정가 2,995원 3개 → 4,350원 · 3,910원 · 단가 2,995원, 줄 금액 8,985원, 배너 없음
    def test_p1_basic_sees_list_price(self):
        walnut = make_product("호두 깜빠뉴", make_category(), price=4350).slug  # Given
        plain = make_product("소금빵", make_category(), price=2995).slug
        screens = ("list", "detail", "cart_unit", "order_unit")
        for slug, tier, quantity, expected in [  # 데이터셋 한 줄 = 한 행
            (walnut, "basic", 2, dict.fromkeys(screens, "4,350원")),
            (walnut, "gold", 2, dict.fromkeys(("list", "detail", "order_unit"), "3,910원")),  # 장바구니는 C1
            (plain, "basic", 3, {**dict.fromkeys(screens, "2,995원"), "cart_line": "8,985원",
                                 "cart_total": "8,985원", "order_total": "8,985원", "banner": ""}),
        ]:
            with self.subTest(slug=slug, tier=tier):
                seen = screen_prices(self.client, slug, quantity=quantity, tier=tier)  # When
                self.assertEqual({key: seen[key] for key in expected}, expected, f"{tier} 등급의 금액")  # Then

    # 기능: 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2) · F-PRICING-002 · T-PRICING-002-FUNC-001
    # 경우: 골드, 정가 4,350원 · 5,000원 → 3,910원 · 4,500원
    def test_p2_gold_member_price(self):
        for price, screens, expected in [  # 데이터셋 한 줄 = 한 행
            (4350, ("list", "detail", "order_unit"), "3,910원"),  # 장바구니는 C1
            (5000, ("list", "detail", "cart_unit", "order_unit"), "4,500원"),
        ]:
            with self.subTest(price=price):
                slug = make_product("빵", make_category(), price=price).slug  # Given
                seen = screen_prices(self.client, slug, tier="gold")  # When
                self.assertEqual({key: seen[key] for key in screens}, dict.fromkeys(screens, expected))  # Then

    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-001
    # 경우: 골드, 회원가 3,910원 2개 · 3,910원 2개 + 4,500원 1개 → 줄 금액 7,820원 · 주문 금액 12,320원
    def test_p3_line_amount_and_total(self):
        first = make_product("호두빵", make_category(), price=4345).slug  # Given: 회원가 3,910원
        second = make_product("밤식빵", make_category(), price=5000).slug  # 회원가 4,500원
        set_tier(self.client, "gold")
        for items, total in [([(first, 2)], "7,820원"), ([(first, 2), (second, 1)], "12,320원")]:  # 데이터셋 한 줄 = 한 행
            with self.subTest(total=total):
                self.client.post("/cart/clear/")
                for slug, quantity in items:
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                cart = self.client.get("/cart/")  # When
                order = self.client.post("/order/", follow=True)
                for page, total_id in [(cart, "cart-total"), (order, "order-total")]:  # Then
                    self.assertContains(page, '<td data-col="line_total" class="num">7,820원</td>', html=True)
                    self.assertContains(page, f'<strong id="{total_id}">{total}</strong>', html=True)

    # 기능: 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4) · F-PRICING-004 · T-PRICING-004-FUNC-001
    # 경우: 할인율 10%인 골드 등급 → 「골드 회원 10% 할인」
    def test_p4_banner_shows_applied_rate(self):
        for tier, banner in [("gold", "골드 회원 10% 할인")]:  # 데이터셋 한 줄 = 한 행
            with self.subTest(tier=tier):
                slug = make_product("빵", make_category()).slug  # Given
                set_tier(self.client, tier)
                self.client.post(f"/cart/add/{slug}/", {"quantity": 1})
                pages = [self.client.get(url)  # When: 머리글이 있는 화면마다
                         for url in ["/", "/products/", f"/products/{slug}/", "/cart/", "/reservations/new/"]]
                pages.append(self.client.post("/order/", follow=True))
                for page in pages:  # Then
                    self.assertContains(page, f'<span class="banner" id="member-banner">{banner}</span>', html=True)


class ProductDetailTest(TestCase):
    # 기능: 상세의 재료 · 매장 재고 · 리뷰 (P5) · F-CATALOG-010 · T-CATALOG-010-FUNC-001
    # 경우: 재료 4개, 영업 3개 + 휴업 10개, 리뷰 4점 + 숨김 1점 · 재료 없음, 휴업 매장에만 재고, 리뷰 없음 → 「달걀, 밀가루, 버터, 설탕」, 「본점: 3개」, 「★4」 · 「등록된 재료 없음」, 「품절」, 「리뷰 없음」
    def test_p5_detail_ingredients_stock_reviews(self):
        main, closed = make_store("본점"), make_store("수원점", is_open=False)  # Given
        full = make_product("가득 빵", make_category(), ingredients=["설탕", "밀가루", "버터", "달걀"],
                            stocks=[(main, 3), (closed, 10)], reviews=[4, (1, True)])
        bare = make_product("빈 빵", make_category(), stocks=[(closed, 5)])
        for product, shown, hidden in [
            (full, ["<p>재료: 달걀, 밀가루, 버터, 설탕</p>", "<p>본점: 3개</p>", "<p>★4 </p>"], ["수원점", "★1"]),
            (bare, ['<span class="muted">등록된 재료 없음</span>', '<p class="soldout">품절</p>',
                    '<p class="muted">리뷰 없음</p>'], ["수원점"]),
        ]:
            with self.subTest(product=product.name):
                page = self.client.get(f"/products/{product.slug}/")  # When
                for text in shown:  # Then
                    self.assertContains(page, text, html=True)
                for text in hidden:
                    self.assertNotContains(page, text)


class CartAndOrderTest(TestCase):
    # 기능: 머리글의 회원 등급 선택과 장바구니 개수 (P6) · F-COMMON-002 · T-COMMON-002-FUNC-001
    # 경우: 일반, 담지 않음 · 골드, 2개와 1개 담음 → 「일반」 선택, 「장바구니 (0)」 · 「골드」 선택, 「장바구니 (3)」
    def test_p6_header_tier_and_cart_count(self):
        first = make_product("호두빵", make_category()).slug  # Given
        second = make_product("밤식빵", make_category()).slug
        for tier, label, items, count in [("basic", "일반", [], 0), ("gold", "골드", [(first, 2), (second, 1)], 3)]:
            with self.subTest(tier=tier):
                set_tier(self.client, tier)
                for slug, quantity in items:
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                page = self.client.get("/")  # When
                self.assertContains(page, f'<option value="{tier}" selected>{label}</option>', html=True)  # Then
                self.assertContains(page, f'<a href="/cart/" id="nav-cart">장바구니 ({count})</a>', html=True)

    # 기능: 장바구니 화면의 회원 등급 이름 (P7) · F-COMMON-003 · T-COMMON-003-FUNC-001
    # 경우: 일반 · 골드로 장바구니 열기 → 「(일반 회원)」 · 「(골드 회원)」
    def test_p7_cart_tier_name(self):
        for tier, label in [("basic", "(일반 회원)"), ("gold", "(골드 회원)")]:
            with self.subTest(tier=tier):
                set_tier(self.client, tier)  # Given
                page = self.client.get("/cart/")  # When
                self.assertContains(page, f'<span class="muted">{label}</span>', html=True)  # Then

    # 기능: 빈 장바구니는 주문하지 않고, 주문 뒤에는 장바구니를 비운다 (P8) · F-COMMON-004 · T-COMMON-004-FUNC-001
    # 경우: 빈 장바구니로 주문 · 2개 담고 주문 → 주문 0건 · 1건, 장바구니는 비어 있음
    def test_p8_empty_cart_and_clear_after_order(self):
        slug = make_product("빵", make_category()).slug  # Given
        for quantity, orders in [(0, 0), (2, 1)]:
            with self.subTest(quantity=quantity):
                if quantity:
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                before = Order.objects.count()
                self.client.post("/order/", follow=True)  # When
                page = self.client.get("/cart/")
                self.assertEqual(Order.objects.count() - before, orders, "저장된 주문 수")  # Then
                self.assertContains(page, "장바구니가 비어 있습니다.")
                self.assertContains(page, '<a href="/cart/" id="nav-cart">장바구니 (0)</a>', html=True)
