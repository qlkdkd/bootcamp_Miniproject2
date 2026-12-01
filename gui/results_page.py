# -*- coding: utf-8 -*-
"""
지난 결과 화면 모듈 — 예전에 분석한 결과를 다시 볼 때 쓴다 (시작 화면의 '최근 결과').
  - ResultsPage  : 분석 결과(run) 선택 + 요약(전체/OK/NG) + ResultsView(조건 선택 + CSV 표·사진 + 누적 막대그래프)
  - summary_html : '이름  전체 N  OK n  NG n (중간에 종료)' 한 줄

실시간 분석 중의 시각화는 분석 화면(analysis_page.py)이 같은 ResultsView 로 부품마다 바로 보여 준다.
이 화면은 이미 끝난 분석의 CSV 를 다시 읽어서 같은 모양으로 보여 준다.
"""

import os

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .results_data import load_records
from .results_view import ResultsView
from .runs import list_runs, load_run
from .theme import NG_INK, OK_INK


class ResultsPage(QWidget):
    """지난 분석 결과를 표·사진·그래프로 보여 주는 화면."""

    back = pyqtSignal()                    # '시작 화면으로'

    def __init__(self, root):
        super().__init__()
        self.root = root
        self.run = None
        self.view = ResultsView(self)

        self.run_box = QComboBox()
        self.run_box.setMinimumWidth(340)
        self.run_box.currentIndexChanged.connect(self._on_run_changed)
        self.summary = QLabel()
        self.summary.setObjectName("summary")
        self.summary.setTextFormat(Qt.RichText)

        top = QHBoxLayout()
        top.addWidget(self.run_box)
        top.addSpacing(12)
        top.addWidget(self.summary, 1)
        top.addWidget(self.view.filter_bar)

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
        side.addWidget(self.view.chart, 1)
        side.addWidget(self.view.shown)
        side.addWidget(self.paths)
        side.addLayout(btns)
        side_w = QWidget()
        side_w.setLayout(side)
        side_w.setFixedWidth(540)

        body = QHBoxLayout()
        body.addWidget(self.view.table, 1)
        body.addWidget(side_w)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.addLayout(top)
        lay.addLayout(body, 1)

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
        rows = load_records(self.run.csv_path) if self.run else []
        self.view.set_rows(rows, self.run.frames_dir if self.run else None)
        self.summary.setText(summary_html(self.run, rows))
        self.paths.setText(paths_text(self.root, self.run))

    def open_folder(self):
        open_folder(self.run)


def paths_text(root, run):
    """CSV·사진·영상 위치 (프로젝트 폴더 기준)."""
    if run is None:
        return ""
    rel = lambda p: os.path.relpath(p, root).replace("\\", "/")
    lines = [f"CSV : {rel(run.csv_path)}", f"사진 : {rel(run.frames_dir)}"]
    if run.video_path and os.path.exists(run.video_path):
        lines.append(f"영상 : {rel(run.video_path)}")
    return "\n".join(lines)


def open_folder(run):
    """CSV 와 사진이 있는 폴더를 파일 탐색기로 연다 (Windows)."""
    if run is not None and hasattr(os, "startfile"):
        os.startfile(os.path.dirname(os.path.abspath(run.csv_path)))


def summary_html(run, rows):
    """'이름  전체 N  OK n  NG n (중간에 종료)' 한 줄."""
    if run is None:
        return "아직 분석한 결과가 없습니다."
    ok = sum(1 for x in rows if x["result"] == "OK")
    name = run.label.split("] ", 1)[-1]
    extra = ""
    note = "<span style='font-size:10pt;font-weight:normal;color:#5c5b55'>({})</span>"
    if run.info.get("stopped_by_user") and run.info.get("source") != "random":   # 무작위 영상은 끝이 없어 늘 q 로 끝냄
        extra = "  " + note.format("중간에 종료")
    if run.info.get("saved_at_frame") is not None:
        extra = "  " + note.format(f"frame 0~{run.info['saved_at_frame']} 저장")
    return (f"{name} &nbsp; 전체 {len(rows)} &nbsp; <span style='color:{OK_INK}'>OK {ok}</span>"
            f" &nbsp; <span style='color:{NG_INK}'>NG {len(rows) - ok}</span>{extra}")
