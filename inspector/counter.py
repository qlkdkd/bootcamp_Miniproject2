# -*- coding: utf-8 -*-
"""
추적과 기준선 통과 계수 모듈  [TRIG 1, 2, 3] [CNT 6]
  - CrossingCounter : 프레임 사이 같은 부품을 이어 붙이고, 중심이 기준선을 왼쪽→오른쪽으로
                      넘는 순간에만 한 번 기록 대상으로 돌려준다 (중복 금지).
"""

from .config import Config
from .models import Track


class CrossingCounter:
    """
    부품을 프레임 사이에 이어 붙이고(추적), 중심이 기준선을 '왼쪽 → 오른쪽'으로 넘는
    그 순간(상승 엣지)에만 한 번 기록한다 — 트리거 교안 1 "상태가 아니라 변화를 센다".

    중복 금지(요구사항 4):
      - Track.counted 플래그: 한 번 기록한 부품은 벨트가 멈춰 기준선 위에서 떨려도 다시 기록하지 않는다.
      - 기준선 근처에서 중심이 조금 뒤로 갔다가 다시 넘어도, 이미 counted 라 무시 (히스테리시스와 같은 효과).
      - 처음 나타난 위치가 이미 기준선 오른쪽이면 기록하지 않는다 (넘는 순간을 본 적 없음).
    놓침 금지(요구사항 7):
      - 조명이 깜빡여 몇 프레임 못 찾아도 max_missed 프레임 동안 추적을 살려 두고 예측 위치로 다시 잇는다.
    """

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.tracks = []
        self.next_id = 1

    def update(self, dets):
        """이번 프레임 검출 목록으로 추적을 갱신하고, 기준선을 넘은 Track 목록을 돌려준다."""
        cfg = self.cfg
        # 가능한 (track, det) 짝과 비용을 모두 만든 뒤 비용이 작은 것부터 짝짓기 (탐욕적 매칭)
        pairs = []
        for ti, t in enumerate(self.tracks):
            px = t.cx + t.vx * (t.missed + 1)                         # 예측 위치
            gate = cfg.match_fwd_px * (t.missed + 1)
            for di, d in enumerate(dets):
                dx, dy = d.cx - px, d.cy - t.cy
                if abs(dy) > cfg.match_dy_px or dx < -cfg.match_back_px - abs(t.vx) or dx > gate:
                    continue
                pairs.append((abs(dx) + 2.0 * abs(dy), ti, di))
        pairs.sort()
        used_t, used_d = set(), set()
        crossed = []
        for _, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            t, d = self.tracks[ti], dets[di]
            prev_x = t.cx
            step = (d.cx - t.cx) / (t.missed + 1)
            t.vx = 0.6 * t.vx + 0.4 * max(step, 0.0)                   # 속도는 부드럽게 (벨트는 뒤로 안 감)
            t.cx, t.cy, t.missed, t.hits = d.cx, d.cy, 0, t.hits + 1
            t.samples.append(d)
            t.last_det = d
            # 상승 엣지: 직전에는 기준선 왼쪽, 지금은 기준선 위/오른쪽
            if not t.counted and prev_x < cfg.line_x <= d.cx:
                t.counted = True
                crossed.append(t)
        # 짝 없는 추적 → missed 증가, 오래되면 삭제
        for ti, t in enumerate(self.tracks):
            if ti not in used_t:
                t.missed += 1
        self.tracks = [t for t in self.tracks if t.missed <= cfg.max_missed]
        # 짝 없는 검출 → 새 추적
        for di, d in enumerate(dets):
            if di not in used_d:
                t = Track(tid=self.next_id, cx=d.cx, cy=d.cy, hits=1, samples=[d], last_det=d)
                t.counted = d.cx >= cfg.line_x                         # 처음부터 오른쪽이면 기록 대상 아님
                self.next_id += 1
                self.tracks.append(t)
        return crossed
