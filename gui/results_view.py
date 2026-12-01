# -*- coding: utf-8 -*-
"""
결과 보기 부품 모듈 — 추가 요구사항(출력 2, 3, 4) 을 분석 화면과 결과 화면이 같이 쓴다.
  - ResultsView : 조건 선택 줄(type·defect·초기화) + CSV 표(defect 열 옆 사진) + 누적 막대그래프 + 조회 요약.
      set_rows(rows, frames_dir) : 표·그래프를 통째로 채운다 (지난 결과 보기, 분석이 끝난 뒤 CSV 로 다시 맞추기)
      add_rows(rows)             : 부품 몇 개를 덧붙인다 (실시간 분석 중, 부품 하나 기록이 끝날 때마다)
    위젯(filter_bar, table, chart, shown)을 따로 들고 있어서, 쓰는 화면이 원하는 자리에 배치한다.
  - PhotoDialog : 사진을 원래 크기로 보여 주는 창

[실시간으로 띄우는 방법]
  분석이 부품 하나를 기록하면(CSV 한 줄 + PNG 저장) 작업 스레드가 그 줄을 메인 스레드로 보낸다.
  add_rows() 는 표 맨 아래에 한 줄을 더하고(조건에 맞을 때만) 그 줄로 스크롤하고, 그래프 개수를 다시 센다.
  표의 글자는 CSV 에 쓴 글자와 똑같다 (CsvLogger.last_row 를 그대로 받음).
  QTableWidget 은 아무 칸에나 위젯(사진)을 넣을 수 있어서 "defect 열 옆에 사진" 을 그대로 맞출 수 있다.
"""

import os

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel,
                             QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from inspector.snapshot import snapshot_path

from .bar_chart import StackedBarChart
from .images import load_pixmap
from .results_data import count_matrix, filter_records
from .theme import ALL, DEFECT_ORDER, FONT_FAMILY, NG_INK, OK_INK, TEXT, TYPE_ORDER

COLUMNS = ["object_id", "frame", "time_s", "type", "length_mm", "width_mm", "result", "defect"]
NUMERIC = {"object_id", "frame", "time_s", "length_mm", "width_mm"}
PIC_COL = len(COLUMNS)


class ClickableLabel(QLabel):
    clicked = pyqtSignal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()


class PhotoDialog(QDialog):
    """사진을 원래 크기(영상 크기)로 띄운다. Esc 로 닫는다."""

    def __init__(self, parent, path, object_id):
        super().__init__(parent)
        self.setWindowTitle(f"object_id {object_id} — {os.path.basename(path)}")
        lay = QVBoxLayout(self)
        img = QLabel()
        pm = load_pixmap(path)
        if pm is not None:
            img.setPixmap(pm)
        lay.addWidget(img)
        cap = QLabel(path)
        cap.setObjectName("muted")
        cap.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(cap)


class ResultsView:
    """조건 선택 + 표 + 그래프 묶음. 위젯은 쓰는 화면이 배치한다."""

    def __init__(self, parent, thumb_w=192, thumb_h=120, chart_min_h=380):
        self.parent = parent
        self.thumb_w, self.thumb_h = thumb_w, thumb_h
        self.rows = []                     # 지금까지의 모든 행 (조건과 상관없이)
        self.frames_dir = None
        self.follow = True                 # 새 줄이 생기면 그 줄로 스크롤 (실시간)
        self.thumbs = {}                   # (사진 경로, 수정 시각) → 축소 사진

        # 조건 선택 줄
        self.type_box = QComboBox()
        self.type_box.addItems([ALL] + TYPE_ORDER)
        self.defect_box = QComboBox()
        self.defect_box.addItems([ALL] + DEFECT_ORDER)
        for b in (self.type_box, self.defect_box):
            b.setMinimumWidth(110)
            b.setFocusPolicy(Qt.NoFocus)   # 분석 화면의 q·s 키가 먹도록 키보드 초점을 가져가지 않음
            b.currentIndexChanged.connect(self.apply_filter)
        self.reset_btn = QPushButton("조건 초기화")
        self.reset_btn.setFocusPolicy(Qt.NoFocus)
        self.reset_btn.clicked.connect(self.reset_filter)
        self.filter_bar = QWidget()
        fl = QHBoxLayout(self.filter_bar)
        fl.setContentsMargins(0, 0, 0, 0)
        for text, box in (("type", self.type_box), ("defect", self.defect_box)):
            lab = QLabel(text)
            lab.setObjectName("bold")
            fl.addWidget(lab)
            fl.addWidget(box)
            fl.addSpacing(6)
        fl.addWidget(self.reset_btn)

        # 표
        self.table = QTableWidget(0, len(COLUMNS) + 1)
        self.table.setHorizontalHeaderLabels(COLUMNS + ["picture"])
        self.table.horizontalHeaderItem(PIC_COL).setToolTip("사진을 누르면 원래 크기로 크게 봅니다")
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setFocusPolicy(Qt.NoFocus)
        hh = self.table.horizontalHeader()
        for c in range(len(COLUMNS)):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(PIC_COL, QHeaderView.Fixed)
        self.table.setColumnWidth(PIC_COL, thumb_w + 12)
        self.table.verticalHeader().setDefaultSectionSize(thumb_h + 6)
        sb = self.table.verticalScrollBar()
        sb.valueChanged.connect(lambda v: setattr(self, "follow", v >= sb.maximum() - 4))   # 위로 올려 보면 따라가기 멈춤

        # 그래프와 조회 요약
        self.chart = StackedBarChart()
        self.chart.setMinimumHeight(chart_min_h)
        self.shown = QLabel()
        self.shown.setObjectName("muted")
        self._empty_row = False

    # -- 데이터 넣기 -------------------------------------------------------------
    def set_rows(self, rows, frames_dir):
        """표·그래프를 rows 로 통째로 다시 만든다."""
        self.rows = list(rows)
        self.frames_dir = frames_dir
        self.apply_filter()

    def clear(self, frames_dir=None):
        self.set_rows([], frames_dir)

    def add_rows(self, rows):
        """실시간: 기록을 마친 부품들을 덧붙인다. 조건에 맞는 것만 표에 줄을 더하고, 그래프는 다시 센다."""
        if not rows:
            return
        self.rows.extend(rows)
        t, d = self.cond()
        new = filter_records(rows, t, d)
        if new:
            if self._empty_row:
                self.table.setRowCount(0)
                self.table.clearSpans()
                self._empty_row = False
            for r in new:
                self._append_row(r)
            if self.follow:                                        # 사용자가 위로 올려 보는 중이면 그대로 둔다
                self.table.scrollToBottom()
                self.table.selectRow(self.table.rowCount() - 1)    # 방금 기록한 부품 줄 강조
        self._update_summary()

    # -- 조건 조회 -------------------------------------------------------------
    def cond(self):
        return self.type_box.currentText(), self.defect_box.currentText()

    def apply_filter(self):
        """선택한 type·defect 조건으로 표와 그래프를 다시 만든다."""
        t, d = self.cond()
        rows = filter_records(self.rows, t, d)
        tb = self.table
        tb.setRowCount(0)
        tb.clearSpans()
        self._empty_row = not rows
        if not rows:
            tb.setRowCount(1)
            it = QTableWidgetItem("조건에 맞는 부품이 없습니다." if self.rows else "아직 기록한 부품이 없습니다.")
            it.setTextAlignment(Qt.AlignCenter)
            tb.setItem(0, 0, it)
            tb.setSpan(0, 0, 1, len(COLUMNS) + 1)
        for r in rows:
            self._append_row(r)
        tb.scrollToTop()
        self.follow = True
        self._update_summary()

    def reset_filter(self):
        for b in (self.type_box, self.defect_box):
            b.blockSignals(True)
            b.setCurrentIndex(0)
            b.blockSignals(False)
        self.apply_filter()

    def _update_summary(self):
        t, d = self.cond()
        rows = filter_records(self.rows, t, d)
        self.chart.show_data(count_matrix(rows), TYPE_ORDER if t == ALL else [t])
        ok = sum(1 for r in rows if r["result"] == "OK")
        cond = "조건 없음" if t == ALL and d == ALL else f"type={t}, defect={d}"
        self.shown.setText(f"조회 조건 : {cond}\n표시 {len(rows)}개  (OK {ok}, NG {len(rows) - ok})"
                           f"  /  전체 {len(self.rows)}개")

    # -- 표 한 줄 ----------------------------------------------------------------
    def _append_row(self, r):
        tb = self.table
        i = tb.rowCount()
        tb.insertRow(i)
        ng = r["result"] == "NG"
        bold = QFont(FONT_FAMILY, 9, QFont.Bold)
        for c, col in enumerate(COLUMNS):
            it = QTableWidgetItem(str(r[col]))
            it.setTextAlignment((Qt.AlignRight if col in NUMERIC else Qt.AlignLeft) | Qt.AlignVCenter)
            color = NG_INK if ng else TEXT
            if col == "result":
                color = NG_INK if ng else OK_INK
            it.setForeground(QColor(color))
            if ng and col in ("result", "defect"):
                it.setFont(bold)
            tb.setItem(i, c, it)
        tb.setCellWidget(i, PIC_COL, self._picture(int(r["object_id"])))

    def _picture(self, object_id):
        lab = ClickableLabel()
        lab.setAlignment(Qt.AlignCenter)
        path = snapshot_path(self.frames_dir, object_id) if self.frames_dir else None
        pm = None
        if path and os.path.exists(path):
            key = (path, os.path.getmtime(path))
            if key not in self.thumbs:
                self.thumbs[key] = load_pixmap(path, self.thumb_w, self.thumb_h)
            pm = self.thumbs[key]
        if pm is None:
            lab.setText("(사진 없음)")
            lab.setObjectName("muted")
        else:
            lab.setPixmap(pm)
            lab.setCursor(Qt.PointingHandCursor)
            lab.setToolTip(os.path.basename(path))
            lab.clicked.connect(lambda p=path, o=object_id: PhotoDialog(self.parent, p, o).exec_())
        return lab
