# -*- coding: utf-8 -*-
"""
결과 화면 모듈 — 추가 요구사항(출력 2, 3, 4)
  - ResultsPage : 분석이 끝나면 보이는 화면.
      위   : 분석 결과(run) 선택 + 요약(전체/OK/NG) + 조건 선택(type, defect) + 조건 초기화
      왼쪽 : CSV 표 + defect 열 바로 옆 picture 열 (사진을 누르면 원래 크기로 크게 봄)
      오른쪽: 종류별 결함 누적 막대그래프 (StackedBarChart)
    조건을 바꾸면 표와 그래프가 함께 바뀐다.
  - PhotoDialog : 사진을 원래 크기로 보여 주는 창

QTableWidget 은 아무 칸에나 위젯(사진)을 넣을 수 있어서 "defect 열 옆에 사진" 을 그대로 맞출 수 있다.
표의 값은 분석이 만든 CSV 파일을 다시 읽어서 보여 준다 (화면과 채점용 파일이 항상 같다).
"""

import os

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel,
                             QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from inspector.snapshot import snapshot_path

from .bar_chart import StackedBarChart
from .images import load_pixmap
from .results_data import count_matrix, filter_records, load_records
from .runs import list_runs, load_run
from .theme import ALL, DEFECT_ORDER, FONT_FAMILY, NG_INK, OK_INK, TEXT, TYPE_ORDER

COLUMNS = ["object_id", "frame", "time_s", "type", "length_mm", "width_mm", "result", "defect"]
NUMERIC = {"object_id", "frame", "time_s", "length_mm", "width_mm"}
THUMB_W, THUMB_H = 192, 120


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


class ResultsPage(QWidget):
    """분석 결과를 표·사진·그래프로 보여 주는 화면."""

    back = pyqtSignal()                    # '시작 화면으로'

    def __init__(self, root):
        super().__init__()
        self.root = root
        self.run = None
        self.rows = []
        self.thumbs = {}                   # (run_id, object_id) → 축소 사진 (한 번 만든 것은 다시 씀)

        self.run_box = QComboBox()
        self.run_box.setMinimumWidth(340)
        self.run_box.currentIndexChanged.connect(self._on_run_changed)
        self.summary = QLabel()
        self.summary.setObjectName("summary")
        self.summary.setTextFormat(Qt.RichText)
        self.type_box = QComboBox()
        self.type_box.addItems([ALL] + TYPE_ORDER)
        self.defect_box = QComboBox()
        self.defect_box.addItems([ALL] + DEFECT_ORDER)
        for b in (self.type_box, self.defect_box):
            b.setMinimumWidth(120)
            b.currentIndexChanged.connect(self.apply_filter)
        reset = QPushButton("조건 초기화")
        reset.clicked.connect(self.reset_filter)

        top = QHBoxLayout()
        top.addWidget(self.run_box)
        top.addSpacing(12)
        top.addWidget(self.summary, 1)
        for text, box in (("type", self.type_box), ("defect", self.defect_box)):
            lab = QLabel(text)
            lab.setObjectName("bold")
            top.addWidget(lab)
            top.addWidget(box)
            top.addSpacing(8)
        top.addWidget(reset)

        self.table = QTableWidget(0, len(COLUMNS) + 1)
        self.table.setHorizontalHeaderLabels(COLUMNS + ["picture (누르면 크게)"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(False)
        hh = self.table.horizontalHeader()
        for c in range(len(COLUMNS)):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(len(COLUMNS), QHeaderView.Fixed)
        self.table.setColumnWidth(len(COLUMNS), THUMB_W + 12)
        self.table.verticalHeader().setDefaultSectionSize(THUMB_H + 6)

        self.chart = StackedBarChart()
        self.shown = QLabel()
        self.shown.setObjectName("muted")
        self.paths = QLabel()
        self.paths.setObjectName("small")
        self.paths.setWordWrap(True)
        self.paths.setTextInteractionFlags(Qt.TextSelectableByMouse)
        b_folder = QPushButton("결과 폴더 열기")
        b_folder.clicked.connect(self.open_folder)
        b_back = QPushButton("시작 화면으로")
        b_back.clicked.connect(self.back.emit)
        btns = QHBoxLayout()
        btns.addWidget(b_folder)
        btns.addStretch(1)
        btns.addWidget(b_back)

        side = QVBoxLayout()
        side.addWidget(self.chart, 1)
        side.addWidget(self.shown)
        side.addWidget(self.paths)
        side.addLayout(btns)
        side_w = QWidget()
        side_w.setLayout(side)
        side_w.setFixedWidth(540)

        body = QHBoxLayout()
        body.addWidget(self.table, 1)
        body.addWidget(side_w)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.addLayout(top)
        lay.addLayout(body, 1)

    # -- 결과(run) 고르기 ---------------------------------------------------------
    def show_run(self, run_id=None):
        """결과 목록을 다시 읽고 run_id (없으면 가장 최근 것) 를 보여 준다."""
        runs = list_runs(self.root)
        self.run_box.blockSignals(True)
        self.run_box.clear()
        for r in runs:
            self.run_box.addItem(r.label, r.run_id)
        idx = next((i for i, r in enumerate(runs) if r.run_id == run_id), 0)
        self.run_box.setCurrentIndex(idx if runs else -1)
        self.run_box.blockSignals(False)
        self._on_run_changed()

    def _on_run_changed(self):
        run_id = self.run_box.currentData()
        self.run = load_run(self.root, run_id) if run_id else None
        self.rows = load_records(self.run.csv_path) if self.run else []
        self._update_summary()
        self.apply_filter()

    def _update_summary(self):
        r = self.run
        if r is None:
            self.summary.setText("아직 분석한 결과가 없습니다.")
            return
        ok = sum(1 for x in self.rows if x["result"] == "OK")
        name = r.label.split("] ", 1)[-1]
        extra = ""
        if r.info.get("stopped_by_user") and r.info.get("source") != "random":   # 무작위 영상은 끝이 없어 늘 q 로 끝냄
            extra = "  <span style='font-size:10pt;font-weight:normal;color:#5c5b55'>(중간에 종료)</span>"
        if r.info.get("saved_at_frame") is not None:
            extra = (f"  <span style='font-size:10pt;font-weight:normal;color:#5c5b55'>"
                     f"(frame 0~{r.info['saved_at_frame']} 저장)</span>")
        self.summary.setText(f"{name} &nbsp; 전체 {len(self.rows)} &nbsp; <span style='color:{OK_INK}'>OK {ok}</span>"
                             f" &nbsp; <span style='color:{NG_INK}'>NG {len(self.rows) - ok}</span>{extra}")

    # -- 조건 조회 -------------------------------------------------------------
    def apply_filter(self):
        """선택한 type·defect 조건으로 표와 그래프를 다시 만든다."""
        t, d = self.type_box.currentText(), self.defect_box.currentText()
        rows = filter_records(self.rows, t, d)
        self._fill_table(rows)
        self.chart.show_data(count_matrix(rows), TYPE_ORDER if t == ALL else [t])
        ok = sum(1 for r in rows if r["result"] == "OK")
        cond = "조건 없음" if t == ALL and d == ALL else f"type={t}, defect={d}"
        self.shown.setText(f"조회 조건 : {cond}\n표시 {len(rows)}개  (OK {ok}, NG {len(rows) - ok})"
                           f"  /  전체 {len(self.rows)}개")
        if self.run is not None:
            rel = lambda p: os.path.relpath(p, self.root).replace("\\", "/")
            lines = [f"CSV : {rel(self.run.csv_path)}", f"사진 : {rel(self.run.frames_dir)}"]
            if self.run.video_path and os.path.exists(self.run.video_path):
                lines.append(f"영상 : {rel(self.run.video_path)}")
            self.paths.setText("\n".join(lines))
        else:
            self.paths.clear()

    def reset_filter(self):
        for b in (self.type_box, self.defect_box):
            b.blockSignals(True)
            b.setCurrentIndex(0)
            b.blockSignals(False)
        self.apply_filter()

    def _fill_table(self, rows):
        """CSV 8개 열 + defect 열 바로 옆 picture 열."""
        tb = self.table
        tb.setRowCount(0)
        if not rows:
            tb.setRowCount(1)
            it = QTableWidgetItem("조건에 맞는 부품이 없습니다.")
            it.setTextAlignment(Qt.AlignCenter)
            tb.setItem(0, 0, it)
            tb.setSpan(0, 0, 1, len(COLUMNS) + 1)
            return
        tb.clearSpans()
        tb.setRowCount(len(rows))
        bold = QFont(FONT_FAMILY, 9, QFont.Bold)
        for i, r in enumerate(rows):
            ng = r["result"] == "NG"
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
            tb.setCellWidget(i, len(COLUMNS), self._picture(r["object_id"]))
        tb.scrollToTop()

    def _picture(self, object_id):
        path = snapshot_path(self.run.frames_dir, object_id)
        key = (self.run.run_id, object_id, os.path.getmtime(path) if os.path.exists(path) else 0)
        if key not in self.thumbs:
            self.thumbs[key] = load_pixmap(path, THUMB_W, THUMB_H) if os.path.exists(path) else None
        pm = self.thumbs[key]
        lab = ClickableLabel()
        lab.setAlignment(Qt.AlignCenter)
        if pm is None:
            lab.setText("(사진 없음)")
            lab.setObjectName("muted")
        else:
            lab.setPixmap(pm)
            lab.setCursor(Qt.PointingHandCursor)
            lab.setToolTip(os.path.basename(path))
            lab.clicked.connect(lambda p=path, o=object_id: PhotoDialog(self, p, o).exec_())
        return lab

    def open_folder(self):
        """CSV 와 사진이 있는 폴더를 파일 탐색기로 연다 (Windows)."""
        if self.run is not None and hasattr(os, "startfile"):
            os.startfile(os.path.dirname(os.path.abspath(self.run.csv_path)))
