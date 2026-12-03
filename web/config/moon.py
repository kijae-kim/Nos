"""오늘 밤 달의 모양. 여정 테마와 배 다크 모드의 홈 카드에 그린다.

달의 위상은 지구 어디서나 같고, 날짜만 서울 기준(settings.TIME_ZONE)으로 본다.
북반구(서울)에서 보는 대로 차오를 때는 오른쪽, 기울 때는 왼쪽이 밝다.
"""

import math
from datetime import datetime, timezone as dt_timezone

# 기준 삭(새 달): 2000-01-06 18:14 UTC. 삭망월 평균 길이
NEW_MOON = datetime(2000, 1, 6, 18, 14, tzinfo=dt_timezone.utc)
SYNODIC_DAYS = 29.530588853


def phase(now):
    """0 = 삭(안 보임), 0.25 = 상현, 0.5 = 보름, 0.75 = 하현. 0 이상 1 미만."""
    days = (now - NEW_MOON).total_seconds() / 86400
    return (days % SYNODIC_DAYS) / SYNODIC_DAYS


def lit_path(p, r=15):
    """지름 2r 정사각형(viewBox 0 0 2r 2r) 안에서 달의 밝은 부분 SVG path.

    바깥 반원(밝은 쪽) + 명암 경계(세로 반지름 r, 가로 반지름 r·|cos 2πp| 인 반타원)."""
    rx = round(r * abs(math.cos(2 * math.pi * p)), 2)
    top, bottom = f"{r} 0", f"{r} {2 * r}"
    if p < 0.5:  # 차오르는 달: 오른쪽이 밝다. 초승달은 경계가 오른쪽으로 볼록
        return f"M{top}A{r} {r} 0 0 1 {bottom}A{rx} {r} 0 0 {0 if p < 0.25 else 1} {top}Z"
    # 기우는 달: 왼쪽이 밝다. 그믐달은 경계가 왼쪽으로 볼록
    return f"M{top}A{r} {r} 0 0 0 {bottom}A{rx} {r} 0 0 {1 if p > 0.75 else 0} {top}Z"


NAMES = ((0.03, "삭"), (0.2, "초승달"), (0.3, "상현달"), (0.47, "차오르는 달"), (0.53, "보름달"),
         (0.7, "기우는 달"), (0.8, "하현달"), (0.97, "그믐달"), (1.0, "삭"))


def tonight(now):
    p = phase(now)
    name = next(n for limit, n in NAMES if p < limit)
    return {"phase": round(p, 3), "path": lit_path(p), "name": name}
