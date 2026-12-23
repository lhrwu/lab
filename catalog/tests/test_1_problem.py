"""문제 1 재현 테스트: 고치기 전에는 실패가 정상, 고친 뒤 통과."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_category, make_products, make_store
from catalog.tests.pages import read_rows

LIMIT = 8


class QueryCountTest(TestCase):
    def count_queries(self, expected_rows):
        with CaptureQueriesContext(connection) as captured:
            response = self.client.get("/products/")
        self.assertEqual(len(read_rows(response.content)), expected_rows, f"목록은 {expected_rows}줄이어야 한다")
        return len(captured)

    # 기능: 목록을 여는 쿼리 수가 상품 수와 무관하다 (G1) · F-CATALOG-009 · T-CATALOG-009-REG-001
    # 경우: 상품 5개와 25개로 /products/ 열기 → 쿼리 수가 같고 8개 이하
    def test_g1_query_count_independent_of_products(self):
        category = make_category("대량", "bulk", display_order=1)
        stores = [make_store(), make_store(), make_store(is_open=False)]
        make_products(5, category=category, stores=stores)
        few = self.count_queries(5)
        make_products(20, category=category, stores=stores)
        many = self.count_queries(25)
        message = f"상품 5개 → 쿼리 {few}개, 상품 25개 → 쿼리 {many}개({many - few}개 증가)"
        self.assertEqual(many, few, message)
        self.assertLessEqual(many, LIMIT, f"쿼리 {many}개 → {LIMIT}개 이하여야 한다")
