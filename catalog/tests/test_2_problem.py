"""문제 2 재현 테스트: 고치기 전에는 실패가 정상, 고친 뒤 통과."""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import describe_follow, follow_report, source_report


class CartPriceTest(TestCase):
    # 기능: 장바구니 단가도 상세 화면의 회원가와 같다 (C1) · F-PRICING-005 · T-PRICING-005-REG-001
    # 경우: 골드, 정가 4,350원 2개 → 장바구니 단가 = 상세 회원가 3,910원, 장바구니 합계 = 주문 금액 7,820원
    @override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
    def test_c1_cart_price_equals_detail_price(self):
        make_product("호두 깜빠뉴", make_category(), price=4350, slug="walnut-campagne")  # Given
        seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")  # When
        message = f"장바구니 단가 {seen['cart_unit']} · 상세 회원가 {seen['detail']}, 합계 {seen['cart_total']} · 주문 {seen['order_total']}"
        self.assertEqual((seen["cart_unit"], seen["detail"]), ("3,910원", "3,910원"), message)  # Then
        self.assertEqual((seen["cart_total"], seen["order_total"]), ("7,820원", "7,820원"), message)


class RateSettingTest(TestCase):
    # 기능: 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다 (G1) · F-PRICING-006 · T-PRICING-006-REG-001
    # 경우: 할인율 15%, 골드, 정가 4,350원 2개 → 목록, 상세, 장바구니, 주문은 3,690원, 배너는 「골드 회원 15% 할인」
    @override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15})
    def test_g1_all_screens_follow_rate(self):
        make_product("호두 깜빠뉴", make_category(), price=4350, slug="walnut-campagne")  # Given
        report = follow_report(screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold"))  # When
        self.assertEqual([name for name, (ok, _) in report.items() if not ok], [], describe_follow(report))  # Then

    # 기능: 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다 (G2) · F-PRICING-007 · T-PRICING-007-REG-001
    # 경우: catalog의 .py와 templates의 .html → 설정 참조 1곳, 하드코딩 0곳
    def test_g2_rate_read_in_one_place(self):
        found = source_report()  # Given · When: 앱 코드를 읽는다
        reads, literals = found["setting_reads"], found["literals"]
        message = f"설정 참조 {len(reads)}곳 · 하드코딩 {len(literals)}곳"
        self.assertEqual((len(reads), len(literals)), (1, 0), message)  # Then
