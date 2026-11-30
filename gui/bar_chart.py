# -*- coding: utf-8 -*-
"""
막대그래프 모듈 — 추가 요구사항(출력 4)
  - StackedBarChart : 종류(type)마다 막대 하나, 막대 하나는 결함(defect)별로 세로로 쌓은 누적 막대그래프.
                      조건(종류·결함)을 바꾸면 show() 로 다시 그린다. QPainter 로 직접 그린다.

[그리는 규칙] (tkinter 판과 같음)
  - y 축은 개수 하나뿐. 눈금은 1·2·5 단위의 깔끔한 숫자로, 눈금선은 흐리게.
  - 쌓인 조각 사이에는 바탕색 2px 틈을 둬서 조각끼리 구분한다(테두리선 대신).
  - 막대 맨 위에 합계, 조각 안에는 글자가 들어갈 만큼 높을 때만 조각 개수를 쓴다.
  - 범례는 항상 위에 표시하고, 마우스를 조각에 올리면 '종류 · 결함: 개수' 설명이 뜬다.
  - 종류를 하나만 골랐으면 그 종류의 막대만, '전체'면 네 종류를 모두 그린다(0 개도 자리 유지).
  - 색은 결함 종류에 고정 (조건을 바꿔도 같은 결함은 같은 색).
"""

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QSizePolicy, QToolTip, QWidget

from .theme import DEFECT_COLORS, DEFECT_INK, DEFECT_ORDER, FONT_FAMILY, GRID, SURFACE, TEXT, TEXT_2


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


class StackedBarChart(QWidget):
    """종류별 결함 누적 막대그래프."""

    PAD_L, PAD_R, PAD_T, PAD_B = 46, 16, 96, 40    # 그림 영역 바깥 여백 (위에는 제목·범례 자리)
    GAP = 2                                        # 쌓인 조각 사이 틈(px)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 380)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)                # 버튼을 누르지 않아도 마우스 움직임을 받는다 (설명 띄우기)
        self._matrix, self._types, self._title = {}, [], ""
        self._hit = []                             # (사각형, 설명 글자) — 마우스 올림 설명용

    def show_data(self, matrix, types, title="종류별 개수 (결함별 누적)"):
        """matrix={종류:{결함:개수}}, types=그릴 종류 목록, title=제목 으로 다시 그린다."""
        self._matrix, self._types, self._title = matrix, types, title
        self.update()

    # -- 그리기 ---------------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        W, H = self.width(), self.height()
        p.fillRect(0, 0, W, H, QColor(SURFACE))
        f_title = QFont(FONT_FAMILY, 12, QFont.Bold)
        f_small = QFont(FONT_FAMILY, 9)
        f_bold = QFont(FONT_FAMILY, 9, QFont.Bold)

        p.setFont(f_title)
        p.setPen(QColor(TEXT))
        p.drawText(12, 26, self._title)
        self._draw_legend(p, f_small, 12, 54, W - 12)

        x0, x1 = self.PAD_L, W - self.PAD_R
        y0, y1 = self.PAD_T, H - self.PAD_B                        # y1 = 0 개 기준선
        totals = [sum(self._matrix.get(t, {}).values()) for t in self._types]
        mx = max(totals) if totals else 0
        step = nice_step(mx)
        top = max(step, (mx + step - 1) // step * step)
        if top - mx < step * 0.3:                                  # 맨 위 합계 글자가 들어갈 여유
            top += step
        scale = (y1 - y0) / top

        p.setFont(f_small)
        for v in range(0, top + 1, step):                          # 눈금선과 y 축 숫자
            y = y1 - v * scale
            p.setPen(QPen(QColor(GRID), 1))
            p.drawLine(int(x0), int(y), int(x1), int(y))
            p.setPen(QColor(TEXT_2))
            p.drawText(QRectF(0, y - 8, x0 - 8, 16), Qt.AlignRight | Qt.AlignVCenter, str(v))
        p.drawText(8, int(y0 - 14), "개수")

        self._hit = []
        n = max(len(self._types), 1)
        slot = (x1 - x0) / n
        bar_w = min(72, slot * 0.55)
        for i, t in enumerate(self._types):
            cx = x0 + slot * (i + 0.5)
            bx0 = cx - bar_w / 2
            y = y1
            for d in DEFECT_ORDER:
                c = self._matrix.get(t, {}).get(d, 0)
                if c == 0:
                    continue
                top_y = y - c * scale
                seg_bottom = y if y == y1 else y - self.GAP        # 아래 조각과 사이에 바탕색 틈
                rect = QRectF(bx0, top_y, bar_w, seg_bottom - top_y)
                p.fillRect(rect, QColor(DEFECT_COLORS[d]))
                self._hit.append((rect, f"{t} · {d}: {c}개"))
                if rect.height() >= 18:                            # 글자가 들어갈 때만 조각 안에 숫자
                    p.setFont(f_bold)
                    p.setPen(QColor(DEFECT_INK[d]))
                    p.drawText(rect, Qt.AlignCenter, str(c))
                y = top_y
            p.setFont(f_bold)
            p.setPen(QColor(TEXT))
            p.drawText(QRectF(cx - 40, y - 22, 80, 18), Qt.AlignCenter, str(totals[i]))   # 막대 위 합계
            p.setFont(f_small)
            p.drawText(QRectF(cx - slot / 2, y1 + 6, slot, 18), Qt.AlignCenter, t)          # x 축 이름
        p.setPen(QPen(QColor(TEXT_2), 1))
        p.drawLine(int(x0), int(y1), int(x1), int(y1))
        p.end()

    def _draw_legend(self, p, font, x, y, right):
        """결함 색 범례 (색 네모 + 글자). 폭이 모자라면 다음 줄로."""
        p.setFont(font)
        fm = p.fontMetrics()
        x_start = x
        for d in DEFECT_ORDER:
            w = 17 + fm.horizontalAdvance(d)
            if x + w > right and x > x_start:
                x, y = x_start, y + 22
            p.fillRect(QRectF(x, y - 6, 12, 12), QColor(DEFECT_COLORS[d]))
            p.setPen(QColor(TEXT))
            p.drawText(int(x + 17), int(y + 5), d)
            x += w + 16

    # -- 마우스 올림 설명 -------------------------------------------------------
    def mouseMoveEvent(self, event):
        pos = QPointF(event.pos())
        for rect, text in self._hit:
            if rect.contains(pos):
                QToolTip.showText(event.globalPos(), text, self)
                return
        QToolTip.hideText()
