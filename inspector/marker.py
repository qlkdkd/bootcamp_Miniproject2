# -*- coding: utf-8 -*-
"""
기준 마커로 px→mm 비율 구하기 모듈  [CAL 3] [MEAS 3] [THR 2]
  - MarkerCalibrator : 지름 20mm 흰 원을 찾아 mm_per_px 와 '흰색 밝기'를 매 프레임 잰다.
"""

import math
from collections import deque

import cv2
import numpy as np

from .config import Config
from .geometry import fit_circle_diameter


class MarkerCalibrator:
    """
    화면 오른쪽 위, 벨트 바깥에 있는 지름 20mm 흰 원을 찾아 mm_per_px 를 구한다.
      mm_per_px = 기준물 실제 길이(mm) / 기준물 픽셀 길이   (크기·위치·방향 측정 교안 3-1)
    - 찾는 범위를 '벨트 위쪽 & 화면 오른쪽 절반' ROI 로 좁히고 그 안에서 오츠 이진화
      (오츠는 물체가 화면의 작은 부분일 때 불안정하므로 ROI를 좁혀서 쓴다 — 임계값 교안 2-5)
    - 원형도(4πA/P²)가 가장 높은 덩어리를 마커로 본다.
    - 지름은 윤곽점에 원을 최소제곱으로 맞춰서 구한다(fit_circle_diameter).
      연습 영상의 마커는 화면 맨 위에 1px 정도 잘려 있어서, 면적이나 외접 사각형으로 재면 지름이 작게 나온다.
      잘린 부분(화면 끝에 닿은 점)을 빼고 원을 맞추면 잘림과 상관없이 지름을 구할 수 있다.
    - 마커의 평균 밝기는 '현재 조명에서 흰색이 얼마나 밝은가'로 이진화 기준에도 쓴다.
    """

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.diams = deque(maxlen=cfg.marker_hist)
        self.white_level = None      # 지금 프레임에서 마커(흰색) 밝기
        self.circle = None           # 화면 표시용 (cx, cy, r)

    def update(self, gray, belt_top): # gray: 분석할 영상, belt_top: 벨트 부분
        h, w = gray.shape # 영상 크기
        y1 = max(belt_top - self.cfg.belt_margin_px - 2, 10) # roi 세로
        x0 = w // 2 # roi 가로
        roi = cv2.GaussianBlur(gray[0:y1, x0:w], (3, 3), 0) # 관심 영역
        _, b = cv2.threshold(roi, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU) # 오츠 이진화
        cs, _ = cv2.findContours(b, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE) # 관심 물체 테두리 가져오기
        best, best_circ = None, 0.0
        for c in cs:
            a = cv2.contourArea(c) # 관심 물체 테두리
            p = cv2.arcLength(c, True) # 길이 구하기
            if a < 200 or p == 0: # 테두리 너무 작으면 생략
                continue
            circ = 4 * math.pi * a / (p * p)
            if circ > best_circ:
                best, best_circ = c, circ
        if best is None or best_circ < 0.75:
            return
        d = fit_circle_diameter(best, roi.shape)
        if d is None:
            return
        mask = np.zeros_like(roi)
        cv2.drawContours(mask, [best], -1, 255, -1)
        mask = cv2.erode(mask, np.ones((5, 5), np.uint8))          # 가장자리 번짐을 빼고 안쪽 밝기만
        self.white_level = float(cv2.mean(gray[0:y1, x0:w], mask=mask)[0])
        (mx, my), r = cv2.minEnclosingCircle(best)
        self.circle = (int(mx + x0), int(my), int(r))
        self.diams.append(d)

    @property
    def mm_per_px(self):
        """최근 프레임들의 마커 지름 중간값으로 구한 1px 당 mm. 아직 없으면 None."""
        if not self.diams:
            return None
        return self.cfg.marker_mm / float(np.median(self.diams))
