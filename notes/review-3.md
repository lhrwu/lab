# 문제 3 코드 리뷰 (review-diff, 2026-12-23)

**필수 수정: 없음.** 회귀 테스트 7개와 재현 테스트 2개가 통과했다. `[범위]`는 커밋하지 않은 문제 2의 파일 때문에 **실패**다.

## 확인한 결과

| 확인할 것 | 결과 | 근거(파일:줄 또는 명령 출력) |
|---|---|---|
| 회귀 테스트 | 통과 | `[회귀 테스트] 7개 중 7개 통과` |
| 재현 테스트 | 통과 | `[재현 테스트] 2개 중 2개 통과` |
| ID 검사 | 통과 | `test_3_ids.py — 1개 중 1개 통과` |
| 범위(검사 도구 출력) | **실패** | `[범위] 실패 — baseline-3 뒤 수정 파일 1개 중 1개 바뀜 · 범위 밖 5개(catalog/context_processors.py · catalog/pricing.py · catalog/shop_views.py · catalog/templatetags/member.py · templates/partials/header_extra.html) · 테스트와 검증 도구 그대로` |
| 문제 3 자체의 수정 범위 | 지킴 | 범위 밖 5개는 `harness/CONTRACT-2.md:40`의 수정 파일과 같다. 파일 수정 시각도 `reservations/views.py`보다 앞선다(보조 근거) |
| 테스트 · 검증 도구 · 문서 | 그대로 | `git diff --stat baseline-3 -- harness docs catalog/tests reservations/tests` 출력 없음 |
| 바뀐 코드 | 원인 두 줄만 | `reservations/views.py:51` `weekday()`, `:66` `pickup_at__date=pickup_date` |
| 완료 조건 1 (월요일 · 일요일 · 한도 초과) | 충족 | `규칙과 같은 경우` 2 → 5 (5개 중) |
| 완료 조건 2 (RP2~RP5 · 문구 · 우선순위 · 저장과 알림) | 충족 | 회귀 7/7. 두 조건식 말고는 바뀌지 않음 |
| 매핑 · 수정 허용 | 이상 없음 | 픽업 행에 `views.py`가 이미 있고, `Edit` 허용 규칙은 남아 있지 않음 |
| 전체 테스트 · 문제 1 · 2 기능 | 리뷰 밖에서 확인 | `check.py all`: 문제 1 회귀 9/9 · 재현 1/1, 문제 2 회귀 8/8 · 재현 3/3, 문제 3 회귀 7/7 · 재현 2/2 |

## 지적

| 구분 | 파일:줄 | 문제 | 고칠 방법 |
|---|---|---|---|
| 참고 1 | 문제 2의 파일 5개 | 문제 2가 커밋되지 않아 문제 3의 `[범위]`가 실패한다 | 문제 2의 파일만 커밋(`catalog/pricing.py`는 `git add`, `reservations/views.py`는 제외)하고 `fixed-2` 태그를 단 뒤 `check.py 3 --label after --base fixed-2` |
| 참고 2 | `reservations/views.py:66` | 서울 08:00~08:59 예약(UTC로는 전날)이 그날 합계에 들어가는지 실행하는 테스트가 없다. 서울 날짜로 비교될 것으로 본다(추측) | 화면에서 같은 날 08:00에 10개, 12:00에 3개를 넣어 「남은 수량 2개」를 확인 |
