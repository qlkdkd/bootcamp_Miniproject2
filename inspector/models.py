# -*- coding: utf-8 -*-
"""
데이터 구조 모듈
  - Detection : 한 프레임에서 찾은 부품 하나의 측정값 묶음
  - Track     : 여러 프레임에 걸쳐 같은 부품을 이어 붙인 추적 기록
"""

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Detection:
    """한 프레임에서 찾은 부품 하나(분리 후)의 측정값 묶음."""
    cx: float                       # 중심 x (모멘트로 구한 무게중심, 크기·위치·방향 측정 교안 1)
    cy: float                       # 중심 y
    contour: np.ndarray             # 바깥 윤곽선 (화면 그리기용)
    box: np.ndarray                 # minAreaRect 꼭짓점 4개 (화면 그리기용)
    length_px: float                # 긴 쪽 길이 (2차 모멘트, moment_size)
    width_px: float                 # 짧은 쪽 길이 (2차 모멘트)
    area_px: float                  # 구멍을 메운 면적(픽셀 개수)
    hole_area_px: float             # 구멍 면적 합 (면적 필터 통과한 구멍만)
    solidity: float                 # 면적 / 볼록껍질 면적
    hull_extent: float              # 볼록껍질 면적 / 회전사각형 면적
    defect_px: float = 0.0          # 가장 깊게 파인 곳의 깊이 (convexityDefects)
    rect_l: float = 0.0             # minAreaRect 긴 변 (깨진 부품 치수용)
    rect_w: float = 0.0             # minAreaRect 짧은 변
    enc_d: float = 0.0              # 최소 외접원 지름 (깨진 원판 치수용)
    merged: bool = False            # 붙은 덩어리를 나눠서 얻은 부품인가
    clipped: bool = False           # 화면 좌우 끝에 잘려 있는가


@dataclass
class Track:
    """여러 프레임에 걸쳐 같은 부품을 이어 붙인 기록(추적 정보)."""
    tid: int
    cx: float
    cy: float
    vx: float = 0.0                 # 최근 x 속도(px/프레임) — 다음 위치 예측용
    missed: int = 0                 # 연속으로 못 찾은 프레임 수
    counted: bool = False           # 이미 기준선 통과로 기록했는가 (중복 금지 요구사항 4)
    hits: int = 0                   # 찾은 프레임 수
    samples: list = field(default_factory=list)   # 치수·모양 측정값 기록 (중간값 판정용)
    last_det: Detection = None
    result: dict = None             # 기록 후 판정 결과 (화면 표시용)
