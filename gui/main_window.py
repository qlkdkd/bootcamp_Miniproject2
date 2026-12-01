# -*- coding: utf-8 -*-
"""
메인 창 모듈 — 하나의 창 안에서 '시작 화면 → 실시간 분석 화면(표·그래프도 실시간)' 을 바꿔 가며 보여 준다.
지난 결과는 시작 화면의 '최근 결과'에서 결과 화면으로 다시 볼 수 있다.
  - MainWindow : QStackedWidget 에 세 화면을 겹쳐 두고, 신호(signal)를 받아 화면을 바꾼다.
  - STYLE      : 화면 공통 스타일 (색은 theme.py 와 같은 값)

  StartPage.video_chosen(경로) ─┐
  StartPage.random_chosen() ────┴→ AnalysisPage 시작 (부품마다 표·그래프 바로 갱신, 끝나도 그 화면에 남음)
  StartPage.run_chosen(run_id) ─────────────────────────────────────────→ ResultsPage.show_run(run_id)
  AnalysisPage.back() / ResultsPage.back() ─────────────────────────────→ StartPage
"""

import os

from PyQt5.QtWidgets import QMainWindow, QMessageBox, QStackedWidget

from inspector.pipeline import Analyzer, output_paths
from inspector.random_session import start_random

from .analysis_page import AnalysisPage
from .results_page import ResultsPage
from .start_page import StartPage
from .theme import ACCENT, FONT_FAMILY, GRID, NG_INK, OK_INK, PANEL, SURFACE, TEXT, TEXT_2


'''스타일 변수 선언'''
STYLE = f"""
QWidget {{ font-family: '{FONT_FAMILY}'; font-size: 10pt; color: {TEXT}; }}
QMainWindow, QStackedWidget > QWidget {{ background: {PANEL}; }}
QLabel#title {{ font-size: 20pt; font-weight: bold; }}
QLabel#h2 {{ font-size: 13pt; font-weight: bold; }}
QLabel#summary {{ font-size: 13pt; font-weight: bold; }}
QLabel#counts {{ font-size: 12pt; font-weight: bold; background: {SURFACE}; border: 1px solid {GRID};
                 border-radius: 6px; padding: 10px; }}
QLabel#muted {{ color: {TEXT_2}; }}
QLabel#small {{ color: {TEXT_2}; font-size: 9pt; }}
QLabel#error {{ color: {NG_INK}; }}
QLabel#ok {{ color: {OK_INK}; }}
QLabel#accent {{ color: {ACCENT}; }}
QLabel#bold {{ font-weight: bold; }}
QFrame#card {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 8px; }}
QFrame#card QLabel {{ background: transparent; }}
QPushButton {{ padding: 6px 14px; border: 1px solid #c9c7c0; border-radius: 6px; background: white; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #aaa; }}
QPushButton#big {{ font-size: 13pt; font-weight: bold; color: white; background: {ACCENT}; border-color: {ACCENT}; }}
QPushButton#big:hover {{ background: #1f63b5; }}
QPushButton#big:disabled {{ background: #9dbde4; border-color: #9dbde4; }}
QGroupBox {{ font-weight: bold; background: {SURFACE}; border: 1px solid {GRID}; border-radius: 6px;
             margin-top: 14px; padding: 10px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
QGroupBox QLabel {{ font-weight: normal; background: transparent; }}
QTableWidget {{ background: {SURFACE}; gridline-color: {GRID}; border: 1px solid {GRID}; }}
QHeaderView::section {{ background: #e9e7e1; padding: 5px 6px; border: none; font-weight: bold; }}
QListWidget {{ background: {SURFACE}; border: 1px solid {GRID}; }}
"""


class MainWindow(QMainWindow):
    """시작·분석·결과 화면을 한 창에서 바꿔 가며 보여 준다."""

    def __init__(
            self, 
            root, default_video, results_root, save_root, 
            sync=True, seed=None, save_video=None
    ):
        super().__init__()
        self.root, self.results_root, self.save_root = root, results_root, save_root
        self.seed, self.save_video = seed, save_video
        self.setWindowTitle("컨베이어 실시간 검사·계수") # 타이틀
        self.setStyleSheet(STYLE) #스타일 불러오기
        self.resize(1500, 860) # 창 사이즈

        self.start = StartPage(root, default_video) # 시작화면
        self.analysis = AnalysisPage(root, sync=sync) # 분석 화면 (실시간 표·그래프 포함)
        self.results = ResultsPage(root) # 지난 결과 화면
        self.stack = QStackedWidget() 
        for page in (self.start, self.analysis, self.results):
            self.stack.addWidget(page)
        self.setCentralWidget(self.stack)

        # 시작 화면에 각각의 화면들로 넘어가는 기능
        self.start.video_chosen.connect(self.analyze_video) # 분석(기본/다른 비디오)
        self.start.random_chosen.connect(self.analyze_random) # 랜덤영상 분석
        self.start.run_chosen.connect(self.show_results) # 결과
        self.analysis.finished.connect(self._on_finished) # 끝내기
        self.analysis.back.connect(self.show_start) # 뒤로
        self.results.back.connect(self.show_start) # 뒤로

    # -- 화면 바꾸기 -------------------------------------------------------------
    def show_start(self):
        '''시작 화면'''
        self.start.refresh() 
        self.stack.setCurrentWidget(self.start)
        self.setWindowTitle("컨베이어 실시간 검사·계수")

    def show_results(self, run_id=None):
        '''결과 화면'''
        self.results.show_run(run_id)
        self.stack.setCurrentWidget(self.results)
        self.setWindowTitle("검사 결과 — 컨베이어 실시간 검사·계수")

    def analyze_video(self, video_path, csv_path=None, frames_dir=None):
        """영상 파일 분석 시작 (기본 영상, 다른 영상, --video 모두 여기로)."""
        if csv_path is None:
            csv_path, frames_dir = output_paths(video_path, self.results_root)

        # 영상 분석 파이프라인 가져와서 분석 실행
        try:
            an = Analyzer(video_path, csv_path, frames_dir, always_view=True, save_video=self.save_video)
        except Exception as e:                                   # 영상을 못 여는 경우 등
            QMessageBox.critical(self, "분석할 수 없음", str(e))
            self.show_start()
            return
        self.analysis.start(f"분석 중 : {os.path.basename(video_path)}", an)
        self.stack.setCurrentWidget(self.analysis)
        self.setWindowTitle("실시간 분석 — 컨베이어 실시간 검사·계수")

    def analyze_random(self):
        '''무작위 영상 분석 가져오기'''
        an, ctl, conv = start_random(self.results_root, self.save_root, seed=self.seed, always_view=True)
        self.analysis.start("분석 중 : 무작위 영상", an, ctl, conv)
        self.stack.setCurrentWidget(self.analysis)
        self.setWindowTitle("무작위 영상 분석 — 컨베이어 실시간 검사·계수")

    def _on_finished(self, result):
        """분석이 끝나도 분석 화면에 그대로 남는다 (표·그래프는 이미 실시간으로 채워져 있음)."""
        if isinstance(result, Exception):                        # 분석 중 오류 (분석 화면이 이미 알림)
            self.show_start()
            return
        self.setWindowTitle("분석 완료 — 컨베이어 실시간 검사·계수")

    def closeEvent(self, event):
        """분석 도중 창을 닫아도 CSV·영상 파일을 제대로 닫고 끝낸다."""
        if self.analysis.running:
            self.analysis.stop(user=True, wait=True)
        super().closeEvent(event)
