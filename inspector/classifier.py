# -*- coding: utf-8 -*-
"""
분류와 판정 모듈  [MEAS 4] [CNT 3]
  - classify : 추적 중 모은 측정값의 중간값으로 종류(DISC/WASHER/BLOCK/ROD), 치수, OK/NG, 불량 종류를 정한다.
"""

import math

import numpy as np

from .config import Config


def classify(samples, mm_per_px, cfg: Config):
    """
    추적하는 동안 모은 측정값들의 '중간값'으로 종류·치수·판정을 정한다.
    (한 프레임 값이 아니라 여러 프레임의 대표값을 쓰면 번짐·깜빡임 한 프레임에 흔들리지 않는다 —
     Contour 교안 6 '흔들려도 안정된 개수', 트리거 교안 3 '제품당 한 프레임 고르기'의 생각)

    판정 순서 (지표와 기준값은 README 에 표로 정리):
      1) 가로세로비 > 2.0                          → ROD,    길이 > 42mm 면 OVERSIZE
      2) 구멍(면적 필터 통과)이 있음                → WASHER, OK
      3) 볼록껍질/회전사각형 ≥ 0.89 (네모)          → BLOCK,  깨짐 조건이면 BROKEN
      4) 나머지는 둥근 부품: 외접원 지름 > 27.5mm   → WASHER (구멍 없음 → NO_HOLE)
                              외접원 지름 ≤ 27.5mm  → DISC,   깨짐 조건이면 BROKEN
      깨짐 조건 = 꽉 찬 정도(solidity) < 0.95  그리고  가장 깊이 파인 곳 ≥ 2.5mm
    """
    good = [s for s in samples if not s.clipped and not s.merged]
    if len(good) < 3:                                  # 잘리지 않고 홀로 찍힌 프레임이 적으면 붙은 상태 측정도 사용
        good = [s for s in samples if not s.clipped] or samples
    med = lambda key: float(np.median([getattr(s, key) for s in good]))
    L = med("length_px") * mm_per_px
    W = med("width_px") * mm_per_px
    hole = med("hole_area_px") * mm_per_px ** 2
    solidity = med("solidity")
    hull_extent = med("hull_extent")
    diam_area = math.sqrt(4.0 * med("area_px") / math.pi) * mm_per_px   # 원형 부품 지름 = 면적과 같은 원의 지름
    outer_d = med("enc_d") * mm_per_px                                  # 최소 외접원 지름 (깨져도 원래 지름)
    rect_l, rect_w = med("rect_l") * mm_per_px, med("rect_w") * mm_per_px
    defect_mm = med("defect_px") * mm_per_px                            # 가장 깊이 파인 곳의 깊이(mm)
    aspect = L / W if W > 0 else 99.0

    # 깨짐 판정: '꽉 찬 정도'가 낮고(파인 면적이 크고) + '가장 깊이 파인 곳'이 충분히 깊어야 BROKEN.
    # 둘 다 보면, 부품 모서리에 부스러기가 붙어 꽉 찬 정도가 조금 떨어진 경우를 BROKEN 으로 오판하지 않는다.
    broken = solidity < cfg.broken_solidity and defect_mm >= cfg.broken_depth_mm

    if aspect > cfg.rod_aspect:
        ptype = "ROD"
        defect = "OVERSIZE" if L > cfg.rod_oversize_mm else "NONE"
    elif hole >= cfg.min_hole_area_mm2:
        ptype, defect = "WASHER", "NONE"
    elif hull_extent >= cfg.square_hull_extent:
        ptype = "BLOCK"
        defect = "BROKEN" if broken else "NONE"
    else:
        if outer_d > cfg.washer_diam_mm:               # 바깥 지름(외접원)으로 크기 비교 → 깨진 원판도 원래 지름으로 비교
            ptype, defect = "WASHER", "NO_HOLE"
        else:
            ptype = "DISC"
            defect = "BROKEN" if broken else "NONE"

    # 치수 정하기
    if ptype in ("DISC", "WASHER"):                    # 원형 부품은 길이 = 폭 = 지름 (CSV 규칙)
        L = W = outer_d if defect == "BROKEN" else diam_area
    elif defect == "BROKEN":                           # 깨진 BLOCK 은 모멘트가 왜곡되므로 최소 회전사각형 변으로
        L, W = rect_l, rect_w
    return {
        "type": ptype, "length_mm": L, "width_mm": W,
        "result": "OK" if defect == "NONE" else "NG", "defect": defect,
        "metrics": dict(aspect=aspect, hole=hole, solidity=solidity, hull_extent=hull_extent,
                        depth=defect_mm, n=len(good)),
    }
