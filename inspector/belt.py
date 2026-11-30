# -*- coding: utf-8 -*-
"""
벨트 영역 찾기 모듈  [ROI 3] [THR 2]
  - BeltLocator : 어두운 가로 띠(벨트)의 위·아래 y 좌표를 영상에서 자동으로 찾는다.
"""

from collections import deque

import cv2
import numpy as np

from .config import Config


class BeltLocator:
    """
    벨트(어두운 가로 띠)의 위·아래 y 좌표를 영상에서 자동으로 찾는다.
    - 각 행(row)의 25% 백분위 밝기를 구하면 부품이 있어도 벨트 행은 어둡게 나온다.
    - 그 1차원 밝기 프로파일을 오츠로 '어두운 행 / 밝은 행' 두 무리로 나누고,
      가장 긴 어두운 구간을 벨트로 본다.
    - 최근 여러 프레임 결과의 중간값을 써서 조명 깜빡임에 흔들리지 않게 한다.
    """

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.tops = deque(maxlen=cfg.belt_hist)
        self.bots = deque(maxlen=cfg.belt_hist)

    def update(self, gray):
        prof = np.percentile(gray, 25, axis=1).astype(np.uint8).reshape(-1, 1)
        t, _ = cv2.threshold(prof, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        dark = prof.ravel() <= t
        best, start = (0, 0), None
        for y, d in enumerate(np.append(dark, False)):      # 가장 긴 어두운 구간 찾기
            if d and start is None:
                start = y
            elif not d and start is not None:
                if y - start > best[1] - best[0]:
                    best = (start, y)
                start = None
        if best[1] - best[0] > gray.shape[0] * 0.25:         # 너무 짧으면 잘못 찾은 것으로 보고 버림
            self.tops.append(best[0])
            self.bots.append(best[1])

    def band(self, h):
        """(y_top, y_bottom) 반환. 아직 못 찾았으면 화면 전체."""
        if not self.tops:
            return 0, h
        m = self.cfg.belt_margin_px
        return int(np.median(self.tops)) + m, int(np.median(self.bots)) - m
