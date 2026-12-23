"""문제 3 재현 테스트: 휴무 요일과 하루 한도. 고치기 전에는 실패하고 고친 뒤에 통과해야 한다.

기대값은 업무 규칙(docs/rules-3.md)의 RP1 · RP6으로 정한 값이다.
지금 = 2026-12-01(화) 14:00 서울 시각.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import frozen_now, make_pickup_store, product, reserve, saved_counts

NOW = "2026-12-01 14:00"
SLUG = "walnut-campagne"
OK = "예약 완료"
CLOSED_MONDAY = "선택한 날(월요일)은 본점 휴무일입니다."
ONLY_TWO_LEFT = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupProblemTest(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        make_product("호두 깜빠뉴", make_category(), slug=SLUG)

    def submit(self, quantity, date, time):
        """화면에 보인 결과: 받으면 「예약 완료」, 거절하면 안내 문구 그대로."""
        result = reserve(self.client, self.store, SLUG, quantity, date, time)
        return OK if result["ok"] else result["message"]

    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-001
    # 경우: 월요일 12-07 · 일요일 12-06, 11:00, 2개 → 「선택한 날(월요일)은 본점 휴무일입니다.」 · 예약 완료
    def test_c1_closed_weekday(self):
        for date, expected, saved in [("2026-12-07", CLOSED_MONDAY, 0), ("2026-12-06", OK, 1)]:
            with self.subTest(date=date):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    seen = self.submit(2, date, "11:00")  # When
                self.assertEqual(seen, expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})

    # 기능: 하루 한도는 시각이 달라도 그날 합계로 센다 (C2) · F-PICKUP-009 · T-PICKUP-009-REG-001
    # 경우: 한도 12개, 11:00에 10개가 있을 때 12:00에 3개 · 2개 → 「남은 수량 2개」 안내 · 예약 완료
    def test_c2_daily_total(self):
        DailyCapacity.objects.create(store=self.store, product=product(SLUG), daily_limit=12)
        for quantity, expected, saved in [(3, ONLY_TWO_LEFT, 1), (2, OK, 2)]:
            with self.subTest(quantity=quantity):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    self.assertEqual(self.submit(10, "2026-12-02", "11:00"), OK)
                    seen = self.submit(quantity, "2026-12-02", "12:00")  # When
                self.assertEqual(seen, expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})
