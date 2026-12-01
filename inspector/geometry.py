# -*- coding: utf-8 -*-
"""
측정 보조 함수 모듈  [MEAS 1, 2]
  - fit_circle_diameter : 윤곽점에 원을 맞춰 지름(px) 구하기 (기준 마커용)
  - moment_size         : 2차 모멘트로 긴 쪽·짧은 쪽 길이(px) 구하기 (부품 치수용)
"""

import math

import cv2
import numpy as np


def fit_circle_diameter(contour, roi_shape):
    """
    윤곽점들에 원을 최소제곱으로 맞춰 지름(px)을 돌려준다 (Kasa 방식: x²+y² = 2ax + 2by + c).
    ROI 테두리에 닿은 점(잘린 부분)은 빼고 맞춘다.
    윤곽점은 '가장자리 픽셀의 중심'이라 실제 경계보다 0.5px 안쪽에 있으므로 지름에 1px 을 더한다
    (부품 치수를 픽셀 개수 기준으로 재는 것과 기준을 맞추기 위함).
    """
    p = contour.reshape(-1, 2).astype(np.float64) # 윤곽선 float64로 변환
    h, w = roi_shape[:2]
    # 가로, 세로가 가질 수 있는 값만 가져오기
    keep = (p[:, 0] > 0) & (p[:, 0] < w - 1) & (p[:, 1] > 0) & (p[:, 1] < h - 1) 
    p = p[keep]
    if len(p) < 10:
        return None
    x, y = p[:, 0], p[:, 1]
    A = np.c_[2 * x, 2 * y, np.ones(len(x))] # 
    a, b, c = np.linalg.lstsq(A, x * x + y * y, rcond=None)[0] # A의 n2 norm
    r = math.sqrt(max(c + a * a + b * b, 0.0))
    return 2.0 * r + 1.0


def moment_size(mask):
    """
    채운 마스크의 2차 모멘트(공분산)로 '긴 쪽 길이·짧은 쪽 길이'를 구한다.
    균일한 직사각형 L×W 를 돌려 놓아도 공분산 행렬의 고유값은 L²/12, W²/12 이다.
    → L = √(12·λ1), W = √(12·λ2). (픽셀 한 칸 자체의 분산 1/12 를 더해 계단 오차를 보정)
    minAreaRect 는 기울어진 물체의 계단 모양 테두리 때문에 1~2px 크게 재는 경향이 있어서,
    치수는 이 방법으로, 방향·화면 표시는 minAreaRect 로 쓴다 (크기·위치·방향 측정 교안 1, 2).
    """
    M = cv2.moments(mask, binaryImage=True)
    if M["m00"] == 0:
        return 0.0, 0.0
    a, b, c = M["mu20"] / M["m00"], M["mu02"] / M["m00"], M["mu11"] / M["m00"]
    common = math.sqrt(max(((a - b) / 2) ** 2 + c * c, 0.0))
    l1, l2 = (a + b) / 2 + common, (a + b) / 2 - common
    return math.sqrt(12 * l1 + 1), math.sqrt(max(12 * l2 + 1, 0.0))
