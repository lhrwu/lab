"""catalog 테스트의 ID 검사와, 검사 로직(ids.py)이 잡는 경우 · 통과하는 경우."""

from django.test import SimpleTestCase

from catalog.tests import ids


class CatalogIdTest(SimpleTestCase):
    def test_ids_match_feature_map(self):
        errors = ids.check("catalog")
        self.assertEqual(errors, [], "\n".join(errors))


MAP = """| 기능 ID | 기능 | 코드 | 테스트(ID → 이름) | 검증 기준 번호 |
|---|---|---|---|---|
| F-CATALOG-004 | 재고 합계 | `catalog/models.py`:`Product.stock_total` | T-CATALOG-004-FUNC-001 → test_r4_sum (영업 3 · 4개 → 「7개」) | 문제 1 R4 |
"""
KEEP = "- ★ F-CATALOG-004 재고를 더한다\n    - 영업 3 · 4개 → 「7개」\n- F-CATALOG-004 같은 기능의 다른 줄\n"
KEEP_PATH = "notes/keep-1.md"
NUMBERS = {"1": {"R4", "R5", "OK"}}
SOURCE = """class StockTest:
    # 기능: 재고 합계 (R4) · F-CATALOG-004 · T-CATALOG-004-FUNC-001
    # 경우: 영업 3 · 4개 → 「7개」
    def test_r4_sum(self):
        pass
"""
PATH = "catalog/tests/test_1_features.py"


class IdCheckTest(SimpleTestCase):
    def errors(self, map_text=MAP, source=SOURCE, keep=KEEP):
        return ids.check("catalog", map_text, {PATH: source}, {KEEP_PATH: keep}, NUMBERS)

    def assert_caught(self, expected, **changed):
        errors = self.errors(**changed)
        self.assertTrue(any(expected in error for error in errors), f"「{expected}」를 잡지 못함: {errors}")

    def test_passes_when_aligned(self):
        self.assertEqual(self.errors(), [])

    def test_catches_empty_test_cell(self):
        row = "| F-PICKUP-001 | 테스트 없음 | `catalog/models.py` |  | 문제 1 R5 |\n"
        self.assert_caught("「테스트」 칸이 비어 있음", map_text=MAP + row)

    def test_catches_broken_code_references(self):
        cases = {
            "없는 파일": ("catalog/models.py", "catalog/gone.py"),
            "없는 이름": ("Product.stock_total", "Product.gone"),
            "파일이 없음": ("`catalog/models.py`:`Product.stock_total`", ""),
        }
        for expected, (old, new) in cases.items():
            with self.subTest(expected):
                self.assert_caught(expected, map_text=MAP.replace(old, new))

    def test_catches_checklist_problems(self):
        cases = {
            "체크리스트의 기능 ID 형식": "- F-CATALOG-4 재고\n",
            "매핑에 없는 기능 ID": "- ★ F-CATALOG-099 없는 기능\n",
            "다른 문제의 기능 ID": None,
        }
        for expected, keep in cases.items():
            with self.subTest(expected):
                if keep:
                    self.assert_caught(expected, keep=keep)
                else:
                    errors = ids.check("catalog", MAP, {PATH: SOURCE}, {"notes/keep-2.md": KEEP}, NUMBERS)
                    self.assertTrue(any(expected in error for error in errors), errors)

    def test_catches_number_missing_from_criteria(self):
        map_text = MAP.replace("| 문제 1 R4 |", "| 문제 1 R44 |")
        self.assert_caught("검증 기준에 없는 번호", map_text=map_text)

    def test_passes_criteria_number_without_digits(self):
        source = SOURCE.replace("test_r4_sum", "test_ok_sum").replace("(R4)", "(OK)")
        map_text = MAP.replace("test_r4_sum", "test_ok_sum").replace("| 문제 1 R4 |", "| 문제 1 OK |")
        self.assertEqual(self.errors(map_text, source), [])

    def test_catches_map_problems(self):
        cases = {
            "기능 ID 형식": ("| F-CATALOG-004 |", "| F-CATALOG-4 |"),
            "기능 ID 중복": (MAP, MAP + MAP.splitlines()[-1] + "\n"),
            "테스트 ID 형식": ("T-CATALOG-004-FUNC-001", "T-CATALOG-004-UNIT-001"),
            "다른 기능의 것": ("T-CATALOG-004-FUNC-001", "T-CATALOG-005-FUNC-001"),
            "꼴이 아님": (" (영업 3 · 4개 → 「7개」)", ""),
            "함수 이름의 번호": ("| 문제 1 R4 |", "| 문제 1 R5 |"),
            "매핑에만 있는 테스트": ("test_r4_sum", "test_r4_gone"),
        }
        for expected, (old, new) in cases.items():
            with self.subTest(expected):
                self.assert_caught(expected, map_text=MAP.replace(old, new))

    def test_catches_comment_problems(self):
        cases = {
            "줄이 없음": ("    # 기능:", "    # 설명:"),
            "「# 경우: 입력 → 정답」 줄이 없음": ("    # 경우: 영업 3 · 4개 → 「7개」\n", ""),
            "주석의 기능 이름": ("재고 합계 (R4)", "재고 (R4)"),
            "주석의 번호": ("(R4)", "(R5)"),
            "주석의 기능 ID": ("F-CATALOG-004 ·", "F-CATALOG-005 ·"),
            "주석의 테스트 ID": ("FUNC-001\n", "FUNC-002\n"),
            "「경우」 줄": ("→ 「7개」", "→ 「8개」"),
            "매핑에 없는 테스트": ("def test_r4_sum", "def test_r4_other"),
        }
        for expected, (old, new) in cases.items():
            with self.subTest(expected):
                self.assert_caught(expected, source=SOURCE.replace(old, new))
