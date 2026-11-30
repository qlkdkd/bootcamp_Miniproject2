# -*- coding: utf-8 -*-
"""
막대그래프 모듈 — 추가 요구사항(출력 4)
  - StackedBarChart : 종류(type)마다 막대 하나, 막대 하나는 결함(defect)별로 세로로 쌓은 누적 막대그래프.
                      조건(종류·결함)을 바꾸면 show() 로 다시 그린다.

[그리는 규칙]
  - y 축은 개수 하나뿐. 눈금은 1·2·5 단위의 깔끔한 숫자로, 눈금선은 흐리게.
  - 쌓인 조각 사이에는 바탕색 2px 틈을 둬서 조각끼리 구분한다(테두리선 대신).
  - 막대 맨 위에 합계, 조각 안에는 글자가 들어갈 만큼 높을 때만 조각 개수를 쓴다.
  - 범례는 항상 위에 표시하고, 마우스를 조각에 올리면 '종류 · 결함: 개수' 설명이 뜬다.
  - 종류를 하나만 골랐으면 그 종류의 막대만, '전체'면 네 종류를 모두 그린다(0 개도 자리 유지).
"""

import tkinter as tk

from .theme import DEFECT_COLORS, DEFECT_INK, DEFECT_ORDER, GRID, SURFACE, TEXT, TEXT_2


def nice_step(max_value, target_ticks=5):
    """최댓값을 보고 1·2·5·10… 중 눈금 간격을 고른다."""
    if max_value <= 0:
        return 1
    raw = max_value / target_ticks
    mag = 1
    while mag * 10 <= raw:
        mag *= 10
    for m in (1, 2, 5, 10):
        if m * mag >= raw:
            return m * mag
    return 10 * mag


class StackedBarChart(tk.Canvas):
    """종류별 결함 누적 막대그래프를 그리는 Canvas."""

    PAD_L, PAD_R, PAD_T, PAD_B = 46, 16, 96, 40    # 그림 영역 바깥 여백 (위에는 제목·범례 자리)
    GAP = 2                                        # 쌓인 조각 사이 틈(px)

    def __init__(self, master, fonts, width=520, height=440):
        super().__init__(master, width=width, height=height, bg=SURFACE, highlightthickness=0)
        self.f = fonts
        self.tip = None
        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Leave>", lambda e: self._hide_tip())
        self._matrix, self._types, self._title = {}, [], ""

    def show(self, matrix, types, title):
        """matrix={종류:{결함:개수}}, types=그릴 종류 목록, title=제목 으로 다시 그린다."""
        self._matrix, self._types, self._title = matrix, types, title
        self._redraw()

    # -- 그리기 ---------------------------------------------------------------
    def _redraw(self):
        self.delete("all")
        self._hide_tip()
        W, H = self.winfo_width(), self.winfo_height()
        if W < 50 or H < 50:
            W, H = int(self["width"]), int(self["height"])
        self.create_text(12, 16, text=self._title, anchor="w", font=self.f["h2"], fill=TEXT)
        self._draw_legend(12, 46, W - 12)

        x0, x1 = self.PAD_L, W - self.PAD_R
        y0, y1 = self.PAD_T, H - self.PAD_B                       # y1 = 0 개 기준선
        totals = [sum(self._matrix.get(t, {}).values()) for t in self._types]
        step = nice_step(max(totals) if totals else 0)
        top = max(step, ((max(totals) if totals else 0) + step - 1) // step * step)
        scale = (y1 - y0) / top

        for v in range(0, top + 1, step):                          # 눈금선과 y 축 숫자
            y = y1 - v * scale
            self.create_line(x0, y, x1, y, fill=GRID)
            self.create_text(x0 - 8, y, text=str(v), anchor="e", font=self.f["small"], fill=TEXT_2)
        self.create_text(8, y0 - 22, text="개수", anchor="w", font=self.f["small"], fill=TEXT_2)

        n = max(len(self._types), 1)
        slot = (x1 - x0) / n
        bar_w = min(72, slot * 0.55)
        for i, t in enumerate(self._types):
            cx = x0 + slot * (i + 0.5)
            bx0, bx1 = cx - bar_w / 2, cx + bar_w / 2
            y = y1
            for d in DEFECT_ORDER:
                c = self._matrix.get(t, {}).get(d, 0)
                if c == 0:
                    continue
                hgt = c * scale
                top_y = y - hgt
                # 아래 조각과 사이에 GAP 만큼 바탕색 틈 (맨 아래 조각은 기준선에 붙임)
                seg_bottom = y if y == y1 else y - self.GAP
                item = self.create_rectangle(bx0, top_y, bx1, seg_bottom, fill=DEFECT_COLORS[d], width=0)
                self.tag_bind(item, "<Motion>", lambda e, t=t, d=d, c=c: self._show_tip(e, f"{t} · {d}: {c}개"))
                self.tag_bind(item, "<Leave>", lambda e: self._hide_tip())
                if seg_bottom - top_y >= 18:                           # 글자가 들어갈 때만 조각 안에 숫자
                    self.create_text(cx, (top_y + seg_bottom) / 2, text=str(c), font=self.f["bold"],
                                     fill=DEFECT_INK[d], state="disabled")
                y = top_y
            total = totals[i]
            self.create_text(cx, y - 10, text=str(total), font=self.f["bold"], fill=TEXT)   # 막대 위 합계
            self.create_text(cx, y1 + 16, text=t, font=self.f["small"], fill=TEXT)         # x 축 이름
        self.create_line(x0, y1, x1, y1, fill=TEXT_2)

    def _draw_legend(self, x, y, right):
        """결함 색 범례 (색 네모 + 글자. 글자는 막대 색이 아닌 본문 색). 폭이 모자라면 다음 줄로."""
        x_start = x
        for d in DEFECT_ORDER:
            tid = self.create_text(x + 17, y, text=d, anchor="w", font=self.f["small"], fill=TEXT)
            bx = self.bbox(tid)
            if bx[2] > right and x > x_start:                      # 넘치면 다음 줄로 옮김
                x, y = x_start, y + 22
                self.coords(tid, x + 17, y)
                bx = self.bbox(tid)
            self.create_rectangle(x, y - 6, x + 12, y + 6, fill=DEFECT_COLORS[d], width=0)
            x = bx[2] + 16

    # -- 마우스 올림 설명 -------------------------------------------------------
    def _show_tip(self, event, text):
        self._hide_tip()
        x, y = event.x + 12, event.y - 10
        tid = self.create_text(x + 6, y, text=text, anchor="w", font=self.f["body"], fill="#ffffff", tags="tip")
        bx = self.bbox(tid)
        if bx[2] > self.winfo_width() - 4:                         # 오른쪽 끝을 넘으면 왼쪽으로
            self.move("tip", -(bx[2] - bx[0]) - 30, 0)
            bx = self.bbox(tid)
        bg = self.create_rectangle(bx[0] - 6, bx[1] - 4, bx[2] + 6, bx[3] + 4, fill="#1a1a19", width=0, tags="tip")
        self.tag_lower(bg, tid)
        self.tip = True

    def _hide_tip(self):
        if self.tip:
            self.delete("tip")
            self.tip = None
