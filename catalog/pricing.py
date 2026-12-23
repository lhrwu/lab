"""회원 할인율과 회원가. 할인율 설정 읽기와 끝자리 처리 규칙은 여기에만 둔다."""

from django.conf import settings


def discount_rate(tier):
    """회원 등급의 할인율(%)."""
    return settings.MEMBER_DISCOUNT_RATES[tier]


def member_price(price, tier):
    """정가와 회원 등급으로 적용할 단가(원)를 계산한다. 일반은 정가, 그 밖은 할인 후 10원 미만 버림."""
    if tier == "basic":
        return price
    discounted = price * (100 - discount_rate(tier)) // 100
    return discounted - discounted % 10
