# -*- coding: utf-8 -*-
"""
화면 표시 모듈  [VIDEO 4] — 요구사항 10, 추가 지시(교안 태그 표시)
  - 색 상수, put()  : 테두리 있는 글자 쓰기
  - Renderer        : 영상 위 그리기 + 오른쪽 패널(처리 단계·교안 태그·누적 개수) + 아래 띠(범례·최근 기록)
"""

import cv2
import numpy as np

from .classifier import classify
from .config import LECTURES, Config


GREEN, RED, YELLOW, CYAN, WHITE, GRAY, ORANGE = (0, 220, 0), (0, 0, 255), (0, 230, 230), (255, 200, 0), \
    (255, 255, 255), (150, 150, 150), (0, 140, 255)
FONT = cv2.FONT_HERSHEY_SIMPLEX


def put(img, text, org, color=WHITE, scale=0.42, thick=1):
    """글자에 검은 테두리를 둘러 어떤 배경에서도 읽히게 쓴다 (판정은 원본, 그리기는 복사본 — VIDEO 4-5)."""
    cv2.putText(img, text, org, FONT, scale, (0, 0, 0), thick + 2, cv2.LINE_AA)
    cv2.putText(img, text, org, FONT, scale, color, thick, cv2.LINE_AA)


class Renderer:
    """
    결과 화면을 만든다 (판정은 원본 프레임, 그리기는 복사본에 — 동영상 입출력 교안 4-5).
      +---------------------------+--------------------------+
      | 영상 + 윤곽/박스/종류/치수   | 처리 단계별 [교안 태그]와 값 |
      | 기준선, 벨트 ROI, 기준 마커  | 이진화 결과, 누적 개수        |
      +---------------------------+--------------------------+
      | 교안 태그 범례 (태그 -> 교안 이름)  |  최근 CSV 기록             |
      +------------------------------------------------------+
    """

    PANEL_W = 430      # 오른쪽 패널 폭
    BOTTOM_H = 170     # 아래 띠 높이
    FLASH_FRAMES = 20  # 기록 순간 강조 표시를 몇 프레임 동안 보여 줄지

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.flash = []    # (기록한 프레임 번호, x, y, 번호)

    # -- 영상 위 그리기 ------------------------------------------------------
    def draw_view(self, frame, belt, marker, counter, frame_idx, fps):
        """영상 복사본 위에 ROI, 마커, 기준선, 부품 윤곽·박스·종류·치수를 그린다."""
        cfg = self.cfg
        view = frame.copy() if frame.ndim == 3 else cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        h, w = view.shape[:2]
        mpp = marker.mm_per_px or 0.0
        # (1) 벨트 ROI  [ROI 3]
        cv2.rectangle(view, (0, belt[0]), (w - 1, belt[1]), CYAN, 1)
        put(view, "[ROI 3] belt ROI (outside = ignored)", (4, belt[0] + 14), CYAN, 0.4)
        # (2) 기준 마커  [CAL 3][MEAS 3]
        if marker.circle is not None:
            mx, my, r = marker.circle
            cv2.circle(view, (mx, my), r, ORANGE, 2)
            put(view, "[MEAS 3/CAL 3] ref marker 20mm", (mx - r - 245, my - 4), ORANGE, 0.42)
            if mpp:
                put(view, f"d={20 / mpp:.1f}px -> {1 / mpp:.3f} px/mm", (mx - r - 245, my + 14), ORANGE, 0.42)
        # (3) 검사 기준선  [TRIG 1, 3]
        cv2.line(view, (cfg.line_x, belt[0]), (cfg.line_x, belt[1]), YELLOW, 2)
        put(view, "[TRIG 1,3] line x=320", (cfg.line_x + 4, belt[1] - 6), YELLOW, 0.4)
        # (4) 부품들
        for t in counter.tracks:
            d = t.last_det
            if d is None or t.missed > 0:
                continue
            if t.result is not None:                                    # 이미 기록된 부품: 판정 색
                res = t.result
                col = GREEN if res["result"] == "OK" else RED
                label = f"#{res['id']} {res['type']} {res['length_mm']:.1f}x{res['width_mm']:.1f}mm"
                sub = "OK" if res["defect"] == "NONE" else f"NG {res['defect']}"
            else:                                                        # 아직 기준선 전: 임시 판정(흰색)
                col = WHITE
                label, sub = f"T{t.tid} ...", "tracking"
                if mpp and t.hits >= 3:
                    pre = classify(t.samples, mpp, cfg)
                    label = f"T{t.tid} {pre['type']} {pre['length_mm']:.1f}x{pre['width_mm']:.1f}mm"
                    sub = "tracking (pre-judge)"
            cv2.drawContours(view, [d.contour], -1, col, 2)              # 윤곽선  [CNT 1]
            cv2.drawContours(view, [d.box], -1, col, 1)                  # 최소 회전사각형  [MEAS 2]
            cv2.circle(view, (int(d.cx), int(d.cy)), 3, col, -1)         # 중심  [MEAS 1]
            tx = int(min(max(d.cx - 60, 2), w - 175))
            ty = int(min(max(d.cy - 10, belt[0] + 30), belt[1] - 40))
            put(view, label, (tx, ty), col, 0.42)
            put(view, sub, (tx, ty + 15), col, 0.4)
            if d.merged:
                put(view, "[CNT 4] split touching", (tx, ty + 30), ORANGE, 0.38)
        # (5) 방금 기록한 순간 강조
        self.flash = [f for f in self.flash if frame_idx - f[0] < self.FLASH_FRAMES]
        for f0, x, y, oid in self.flash:
            cv2.circle(view, (int(x), int(y)), 10 + (frame_idx - f0), YELLOW, 2)
            put(view, f"COUNT #{oid}", (int(x) + 8, int(y) - 14), YELLOW, 0.5, 1)
        put(view, f"[VIDEO 1] frame {frame_idx}  t={frame_idx / fps:.2f}s", (4, h - 8), WHITE, 0.45)
        return view

    # -- 오른쪽 패널 ----------------------------------------------------------
    def draw_panel(self, h, belt, marker, seg, stats, proc_ms):
        """처리 단계와 사용한 교안 태그, 현재 기준값, 이진화 결과, 누적 개수를 보여 준다."""
        cfg = self.cfg
        panel = np.full((h, self.PANEL_W, 3), 30, np.uint8)
        y = 18
        put(panel, "PIPELINE   [tag = lecture section]", (8, y), YELLOW, 0.45)
        y += 18
        steps = [
            ("[VIDEO 1,3]", "read video frame by frame (real-time)"),
            ("[IMG3 COLOR4]", "BGR -> 1ch gray (mono video, shape)"),
            ("[ROI 3]", f"belt ROI auto  y={belt[0]}..{belt[1]}"),
            ("[CAL3 MEAS3]", f"marker -> {marker.mm_per_px or 0:.4f} mm/px"),
            ("[FILT 2,4]", f"median blur k={cfg.median_ksize} (specks)"),
            ("[THR 1,2]", f"thr={seg.last_thresh:.0f}=belt+{cfg.detect_ratio}(white-belt)"),
            ("[MORPH 4]", f"open {cfg.open_ksize} -> close {cfg.close_ksize}"),
            ("[CNT 2,3]", f"RETR_CCOMP, area>{cfg.min_part_area_mm2:.0f}mm2"),
            ("[CNT 4]", "distance transform + watershed"),
            ("[THR2 CAM2]", "per-part mid-level edge (blur-safe)"),
            ("[MEAS 1,2]", "centroid, 2nd moments, minAreaRect"),
            ("[MEAS 4]", "aspect, hole, hull-extent, solidity"),
            ("[TRIG 1-3]", "track, count once when crossing"),
        ]
        for tag, txt in steps:
            put(panel, tag, (8, y), CYAN, 0.38)
            put(panel, txt, (112, y), WHITE, 0.38)
            y += 15
        if seg.last_binary is not None:                                # 이진화 결과 미리보기
            small = cv2.resize(seg.last_binary[belt[0]:belt[1]], (self.PANEL_W - 16, 64))
            panel[y:y + 64, 8:8 + small.shape[1]] = cv2.cvtColor(small, cv2.COLOR_GRAY2BGR)
            mid = 8 + (self.PANEL_W - 16) // 2
            cv2.line(panel, (mid, y), (mid, y + 63), YELLOW, 1)
            put(panel, "[THR+MORPH] binary mask", (12, y + 13), ORANGE, 0.38)
            y += 72
        put(panel, "COUNTS", (8, y + 4), YELLOW, 0.45)
        put(panel, f"TOTAL {stats['TOTAL']}", (90, y + 4), WHITE, 0.5)
        put(panel, f"OK {stats['OK']}", (210, y + 4), GREEN, 0.5)
        put(panel, f"NG {stats['NG']}", (300, y + 4), RED, 0.5)
        y += 22
        for i, ty in enumerate(("DISC", "WASHER", "BLOCK", "ROD")):
            xx = 8 + (i % 2) * 210
            yy = y + (i // 2) * 17
            put(panel, f"{ty:<6} {stats[ty]:>3}", (xx, yy), WHITE, 0.45)
            put(panel, f"NG {stats['NG_' + ty]}", (xx + 110, yy), RED if stats['NG_' + ty] else GRAY, 0.42)
        put(panel, f"[VIDEO 2] proc {proc_ms:.1f} ms/frame", (8, h - 8), GRAY, 0.38)
        return panel

    # -- 아래 띠 --------------------------------------------------------------
    def draw_bottom(self, width, recent):
        """교안 태그 범례(태그 -> 교안 이름)와 최근 CSV 기록을 보여 준다."""
        strip = np.full((self.BOTTOM_H, width, 3), 20, np.uint8)
        put(strip, "LECTURE TAGS (Korean titles in README)", (8, 16), YELLOW, 0.42)
        for i, (tag, name) in enumerate(LECTURES.items()):
            col_x = 8 + (i // 6) * 300
            yy = 34 + (i % 6) * 15
            english = name.split("(")[0].strip()
            put(strip, tag, (col_x, yy), CYAN, 0.38)
            put(strip, english, (col_x + 58, yy), WHITE, 0.38)
        put(strip, "OK = green   NG = red   white = tracking   q = quit", (8, self.BOTTOM_H - 10), GRAY, 0.4)
        x0 = 620
        put(strip, "LAST CSV RECORDS  id,frame,time_s,type,L,W,result,defect", (x0, 16), YELLOW, 0.42)
        for i, r in enumerate(list(recent)[-8:]):
            col = GREEN if r["result"] == "OK" else RED
            put(strip, f"{r['id']},{r['frame']},{r['frame'] / r['fps']:.2f},{r['type']},{r['length_mm']:.1f},"
                       f"{r['width_mm']:.1f},{r['result']},{r['defect']}", (x0, 34 + i * 16), col, 0.4)
        return strip

    def draw(self, frame, belt, marker, seg, counter, stats, frame_idx, fps, proc_ms, recent):
        """화면 전체(영상 + 오른쪽 패널 + 아래 띠)를 만들어 돌려준다."""
        view = self.draw_view(frame, belt, marker, counter, frame_idx, fps)
        panel = self.draw_panel(view.shape[0], belt, marker, seg, stats, proc_ms)
        top = np.hstack([view, panel])
        return np.vstack([top, self.draw_bottom(top.shape[1], recent)])
