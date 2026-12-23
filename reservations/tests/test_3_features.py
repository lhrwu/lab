"""문제 3 회귀 테스트: 고치기 전후에 픽업 예약의 결과가 그대로인지 확인한다.

기대값은 업무 규칙(docs/rules-3.md)으로 정한 값이다.
지금 = 2026-12-01(화) 14:00 서울 시각. 픽업 날짜는 휴무 요일 판단과 무관한 화~토요일이다.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import frozen_now, make_pickup_store, product, reserve, saved_counts

NOW = "2026-12-01 14:00"
SLUG = "walnut-campagne"
OK = "예약 완료"
BAD_TIME = "픽업 시각은 08:00~19:30 사이여야 합니다."
TOO_SOON = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."
TOO_FAR = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
BAD_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
ONLY_TWO_LEFT = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."
SAVED_ONE = {"reservations": 1, "notifications": 1}
SAVED_NONE = {"reservations": 0, "notifications": 0}


class PickupRuleTest(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        make_product("호두 깜빠뉴", make_category(), slug=SLUG)

    def submit(self, quantity, date, time):
        """화면에 보인 결과: 받으면 「예약 완료」, 거절하면 안내 문구 그대로."""
        result = reserve(self.client, self.store, SLUG, quantity, date, time)
        return OK if result["ok"] else result["message"]

    def check_rows(self, rows):
        """(수량, 날짜, 시각, 결과) 한 줄 = subTest 한 행. 행마다 예약이 없는 상태에서 시작한다."""
        for quantity, date, time, expected in rows:
            with self.subTest(quantity=quantity, date=date, time=time):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    seen = self.submit(quantity, date, time)  # When
                self.assertEqual(seen, expected)  # Then
                self.assertEqual(saved_counts(), SAVED_ONE if expected == OK else SAVED_NONE)

    # 기능: 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다 (OK) · F-PICKUP-001 · T-PICKUP-001-FUNC-001
    # 경우: 수요일 11:00, 2개 → 「예약 완료」 · 예약 1건 · 알림 1건
    def test_ok_saves_reservation_and_notification(self):
        self.check_rows([(2, "2026-12-02", "11:00", OK)])

    # 기능: 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다 (RP2) · F-PICKUP-002 · T-PICKUP-002-FUNC-001
    # 경우: 19:30 · 19:31 · 08:00 · 07:59 → 예약 완료 · 영업시간 안내 · 예약 완료 · 영업시간 안내
    def test_rp2_pickup_time_window(self):
        self.check_rows([
            (2, "2026-12-02", "19:30", OK),
            (2, "2026-12-02", "19:31", BAD_TIME),
            (2, "2026-12-02", "08:00", OK),
            (2, "2026-12-02", "07:59", BAD_TIME),
        ])

    # 기능: 픽업은 지금부터 2시간 뒤부터 받는다 (RP3) · F-PICKUP-003 · T-PICKUP-003-FUNC-001
    # 경우: 지금 14:00, 당일 16:00 · 15:59 → 예약 완료 · 2시간 안내
    def test_rp3_lead_time(self):
        self.check_rows([
            (2, "2026-12-01", "16:00", OK),
            (2, "2026-12-01", "15:59", TOO_SOON),
        ])

    # 기능: 픽업 날짜는 오늘부터 7일 이내만 받는다 (RP4) · F-PICKUP-004 · T-PICKUP-004-FUNC-001
    # 경우: 7일째 · 8일째 → 예약 완료 · 7일 이내 안내
    def test_rp4_max_days(self):
        self.check_rows([
            (2, "2026-12-08", "11:00", OK),
            (2, "2026-12-09", "11:00", TOO_FAR),
        ])

    # 기능: 한 번에 1~10개만 받는다 (RP5) · F-PICKUP-005 · T-PICKUP-005-FUNC-001
    # 경우: 1개 · 10개 · 0개 · 11개 → 예약 완료 · 예약 완료 · 수량 안내 · 수량 안내
    def test_rp5_quantity_range(self):
        self.check_rows([
            (1, "2026-12-02", "11:00", OK),
            (10, "2026-12-02", "11:00", OK),
            (0, "2026-12-02", "11:00", BAD_QUANTITY),
            (11, "2026-12-02", "11:00", BAD_QUANTITY),
        ])

    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-001
    # 경우: 한도 12개, 같은 시각에 10개가 있을 때 2개 · 3개 → 예약 완료 · 「남은 수량 2개」 안내
    def test_rp6_same_time_capacity(self):
        DailyCapacity.objects.create(store=self.store, product=product(SLUG), daily_limit=12)
        for quantity, expected, saved in [(2, OK, 2), (3, ONLY_TWO_LEFT, 1)]:
            with self.subTest(quantity=quantity):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    self.assertEqual(self.submit(10, "2026-12-02", "11:00"), OK)
                    seen = self.submit(quantity, "2026-12-02", "11:00")  # When
                self.assertEqual(seen, expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})

    # 기능: 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다 (PRIO) · F-PICKUP-007 · T-PICKUP-007-FUNC-001
    # 경우: 수량 11개 + 8일째 + 07:59 → 수량 안내 하나만
    def test_prio_highest_priority_only(self):
        self.check_rows([(11, "2026-12-09", "07:59", BAD_QUANTITY)])
