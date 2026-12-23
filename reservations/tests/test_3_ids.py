"""reservations 테스트의 ID 검사: ID 형식 · 중복 · 매핑과 테스트 주석의 어긋남."""

from django.test import SimpleTestCase

from catalog.tests import ids


class ReservationIdTest(SimpleTestCase):
    def test_ids_match_feature_map(self):
        errors = ids.check("reservations")
        self.assertEqual(errors, [], "\n".join(errors))
