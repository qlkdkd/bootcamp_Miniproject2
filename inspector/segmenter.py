# -*- coding: utf-8 -*-
"""
부품 분리·측정 모듈  [ROI 3] [FILT 2,4] [THR 1,2] [MORPH 2,3,4] [CNT 1-4] [MEAS 1,2,4]
  - PartSegmenter : 한 프레임에서 벨트 위 부품을 이진화로 찾고, 붙은 부품을 나누고,
                    부품마다 치수와 모양 지표를 재서 Detection 목록으로 돌려준다.
"""

import cv2
import numpy as np

from .config import Config
from .geometry import moment_size
from .models import Detection


class PartSegmenter:
    """
    한 프레임에서 벨트 위 부품들을 찾아 Detection 목록으로 돌려준다.
    처리 순서(각 단계 옆에 교안 태그):
      a) 벨트 ROI 마스크로 벨트 밖 물체 제외                       [ROI 3]
      b) 미디언 필터로 반사점·부스러기 같은 튀는 점 제거             [FILT 2, 4]
      c) 마커 밝기로 정규화한 기준값으로 이진화 (조명 변화 대응)      [THR 1, 2]
      d) 열기 → 닫기 순서로 잡점 제거·틈 메우기                     [MORPH 2, 3, 4-1]
      e) RETR_CCOMP 로 바깥 윤곽 + 구멍 윤곽 찾기, 면적 필터          [CNT 1, 2, 3]
      f) 붙은 덩어리는 거리 변환 씨앗 + watershed 로 분리             [CNT 4] [MORPH 1]
      g) 부품마다 ROI 오츠로 경계를 다시 잡고 치수·모양 지표 측정     [THR 2-5] [MEAS 1, 2, 4]
    """

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (cfg.open_ksize, cfg.open_ksize))
        self.k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (cfg.close_ksize, cfg.close_ksize))
        self.k_measure_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        self.last_binary = None      # 화면 패널에 보여 줄 이진화 결과
        self.last_thresh = 0.0       # 화면 표시용 기준값

    # -- c) 이진화 --------------------------------------------------------
    def binarize(self, gray, belt, white_level):
        """벨트 ROI 안에서 '벨트보다 충분히 밝은' 픽셀을 255 로 만든다."""
        y0, y1 = belt
        smooth = cv2.medianBlur(gray, self.cfg.median_ksize)
        belt_level = float(np.median(smooth[y0:y1, :]))              # 벨트(배경) 밝기: 벨트가 대부분이므로 중간값
        if white_level is None:                                       # 마커를 아직 못 찾았으면 오츠로 대신
            t, _ = cv2.threshold(smooth[y0:y1, :], 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        else:
            t = belt_level + self.cfg.detect_ratio * (white_level - belt_level)
        binary = np.zeros_like(gray)
        _, band = cv2.threshold(smooth[y0:y1, :], t, 255, cv2.THRESH_BINARY)
        binary[y0:y1, :] = band                                       # 벨트 밖은 0 = 마스크 효과
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, self.k_open)    # 열기 먼저 (잡점 제거)
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, self.k_close)  # 닫기 나중 (틈 메우기)
        self.last_binary, self.last_thresh = binary, t
        return binary, smooth, belt_level

    # -- 전체 --------------------------------------------------------------
    def detect(self, gray, belt, white_level, mm_per_px):
        """프레임 하나에서 부품 Detection 목록을 만든다."""
        # mm/px 없으면 빈 리스트 반환
        if mm_per_px is None: 
            return []
        px2 = 1.0 / (mm_per_px ** 2)                                   # mm² → px² 변환 계수
        binary, smooth, belt_level = self.binarize(gray, belt, white_level)
        cs, hier = cv2.findContours(binary, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        if hier is None:
            return []
        hier = hier[0]
        dets = []
        for i, c in enumerate(cs):
            if hier[i][3] != -1:                                       # 부모가 있으면 구멍 윤곽 → 건너뜀
                continue
            if cv2.contourArea(c) < self.cfg.min_part_area_mm2 * px2:  # 면적 필터: 부스러기·반사점 제거
                continue
            x, y, w, h = cv2.boundingRect(c)
            pad = 6
            x0, y0 = max(x - pad, 0), max(y - pad, belt[0])
            x1, y1 = min(x + w + pad, gray.shape[1]), min(y + h + pad, belt[1])
            blob = np.zeros((y1 - y0, x1 - x0), np.uint8)              # 이 덩어리만 그린 작은 마스크(구멍 메움)
            cv2.drawContours(blob, [c], -1, 255, -1, offset=(-x0, -y0))
            filled_area = cv2.countNonZero(blob)
            hull_area = cv2.contourArea(cv2.convexHull(c))
            solidity = cv2.contourArea(c) / hull_area if hull_area > 0 else 1.0
            # f) 붙은 부품 후보면 나누기
            pieces = [blob]
            if filled_area > self.cfg.merge_area_mm2 * px2 or solidity < self.cfg.merge_solidity:
                pieces = self.split_touching(blob)
            merged = len(pieces) > 1
            for piece in pieces:
                d = self.measure(smooth, piece, (x0, y0), belt_level, px2, merged)
                if d is not None:
                    dets.append(d)
        return dets

    # -- f) 맞닿은 부품 나누기 ----------------------------------------------
    def split_touching(self, blob):
        """
        거리 변환: 흰 픽셀마다 '테두리까지 거리'를 구하면 부품 한가운데가 가장 크다.
        붙은 두 부품도 가운데는 서로 떨어져 있으므로, 최댓값의 일정 비율 이상만 남기면
        씨앗(seed)이 부품 수만큼 생긴다 (Contour 교안 4-1, 4-4).
        크기가 다른 부품(원판 + 막대)이 붙으면 한 기준으로는 작은 쪽 씨앗이 사라지므로
        (Contour 교안 4-6 현장 이야기) 기준을 높은 값부터 낮춰 가며 씨앗이 2개 이상 나오는 첫 값을 쓴다.
        씨앗에서 watershed 로 영역을 키워 각 부품의 전체 모양을 되찾는다.
        """
        dist = cv2.distanceTransform(blob, cv2.DIST_L2, 5)
        dmax = float(dist.max())
        seeds_n, seeds = 0, None
        for ratio in (0.7, 0.6, self.cfg.split_seed_ratio, 0.35, 0.25):
            s = np.uint8(dist > ratio * dmax) * 255
            n, lab, stats, _ = cv2.connectedComponentsWithStats(s)
            big = [k for k in range(1, n) if stats[k, cv2.CC_STAT_AREA] >= 15]
            if len(big) >= 2:
                seeds_n = len(big)
                seeds = np.zeros(blob.shape, np.int32)
                for j, k in enumerate(big):
                    seeds[lab == k] = j + 1
                break
        if seeds_n < 2:
            return [blob]
        markers = seeds.copy()
        markers[blob == 0] = seeds_n + 1                               # 배경 표식
        markers[(blob > 0) & (seeds == 0)] = 0                         # 아직 모르는 영역 → watershed 가 채움
        color = cv2.cvtColor(blob, cv2.COLOR_GRAY2BGR)
        cv2.watershed(color, markers)
        pieces = []
        for j in range(1, seeds_n + 1):
            p = np.uint8((markers == j) & (blob > 0)) * 255
            if cv2.countNonZero(p) > 0:
                pieces.append(p)
        return pieces if len(pieces) >= 2 else [blob]

    # -- g) 부품 하나 측정 ---------------------------------------------------
    def measure(self, smooth, piece, offset, belt_level, px2, merged):
        """
        부품 하나의 치수와 모양 지표를 잰다.
        - 부품 근처 ROI 안에서 '벨트 밝기'와 '부품 안쪽 밝기'의 가운데를 기준으로 다시 이진화한다.
          (움직임 번짐은 가장자리를 양쪽으로 똑같이 퍼뜨리므로, 가운데 밝기 기준선은 실제 가장자리에 남는다.
           → 빠를 때 번져도 길이가 늘어나지 않는다. 마커도 같은 '가운데 기준'으로 재므로 비율이 맞는다.)
        - 구멍은 RETR_CCOMP 계층으로 찾고 면적 필터를 거친다 (Contour 교안 3).
        - 치수는 2차 모멘트(moment_size, 회전·계단 오차에 강함), 방향·표시는 minAreaRect (크기·위치·방향 측정 교안 1, 2).
        """
        ox, oy = offset
        h, w = piece.shape
        roi = smooth[oy:oy + h, ox:ox + w]
        inner = cv2.erode(piece, np.ones((7, 7), np.uint8))
        if cv2.countNonZero(inner) < 20:
            inner = piece
        part_level = float(np.percentile(roi[inner > 0], 60))          # 부품 안쪽 밝기 (구멍 영향 적게)
        local_t = (part_level + belt_level) / 2.0                     # 가운데 기준 (오츠가 찾는 기준과 같은 생각)
        region = cv2.dilate(piece, np.ones((7, 7), np.uint8))           # 부품 둘레만 보도록 제한
        m = np.uint8((roi > local_t) & (region > 0)) * 255
        if merged:                                                     # 붙은 부품은 watershed 경계로 다시 자름
            m = cv2.bitwise_and(m, cv2.dilate(piece, np.ones((3, 3), np.uint8)))
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, self.k_measure_open)   # 부품에 달라붙은 작은 부스러기 떼기 (MORPH 2)
        cs, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        if hier is None:
            return None
        hier = hier[0]
        outer = [i for i in range(len(cs)) if hier[i][3] == -1]
        if not outer:
            return None
        oi = max(outer, key=lambda i: cv2.contourArea(cs[i]))
        c = cs[oi]
        area = cv2.contourArea(c)
        if area < self.cfg.min_part_area_mm2 * px2:
            return None
        filled = np.zeros_like(m)                                      # 구멍까지 메운 부품 모양
        cv2.drawContours(filled, [c], -1, 255, -1)
        hole_mask = np.zeros_like(m)                                   # 면적 필터를 통과한 '진짜 구멍'만
        for i in range(len(cs)):
            if hier[i][3] == oi and cv2.contourArea(cs[i]) >= self.cfg.min_hole_area_mm2 * px2:
                cv2.drawContours(hole_mask, cs, i, 255, -1)
        holes = float(cv2.countNonZero(cv2.bitwise_and(hole_mask, cv2.bitwise_not(m))))
        filled_px = float(cv2.countNonZero(filled))
        L, W = moment_size(filled)                                     # 치수: 2차 모멘트 (회전에 강함)
        hull_area = cv2.contourArea(cv2.convexHull(c))
        # 가장 깊게 파인 곳의 깊이(px): 볼록껍질과 윤곽선 사이 거리의 최댓값 (깨짐의 '깊이')
        defect_depth = 0.0
        hull_idx = cv2.convexHull(c, returnPoints=False)
        if hull_idx is not None and len(hull_idx) > 3:
            try:
                dfs = cv2.convexityDefects(c, hull_idx)
                if dfs is not None:
                    defect_depth = float(dfs.reshape(-1, 4)[:, 3].max()) / 256.0   # 깊이는 256배 정수로 나옴
            except cv2.error:
                pass
        (_, _), enc_r = cv2.minEnclosingCircle(c)
        rect = cv2.minAreaRect(c)                                      # 방향·표시·모양 지표용
        rw, rh = rect[1]
        M = cv2.moments(filled, binaryImage=True)                      # 중심: 무게중심 (MEAS 1)
        if M["m00"] == 0:
            return None
        cx, cy = M["m10"] / M["m00"] + ox, M["m01"] / M["m00"] + oy
        c_full = c + np.array([[ox, oy]], dtype=c.dtype)
        box = cv2.boxPoints(((rect[0][0] + ox, rect[0][1] + oy), rect[1], rect[2]))
        x, _, bw, _ = cv2.boundingRect(c_full)
        clipped = x <= self.cfg.edge_margin_px or x + bw >= smooth.shape[1] - self.cfg.edge_margin_px
        return Detection(cx=cx, cy=cy, contour=c_full, box=np.int32(box),
                         length_px=L, width_px=W, area_px=filled_px, hole_area_px=holes,
                         solidity=area / hull_area if hull_area > 0 else 1.0,
                         hull_extent=hull_area / (rw * rh) if rw * rh > 0 else 0.0,
                         defect_px=defect_depth, rect_l=max(rw, rh) + 1, rect_w=min(rw, rh) + 1,
                         enc_d=2 * enc_r + 1, merged=merged, clipped=clipped)
