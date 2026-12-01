# -*- coding: utf-8 -*-
"""
시작 화면 모듈 — 추가 요구사항(입력) + 추가 요구사항 3
  - StartPage : 프로그램을 켜면 처음 보이는 화면. 버튼 세 개.
      '기본 영상 분석'   : 프로젝트에 들어 있는 기본 영상(conveyor_practice.mp4)을 실시간 분석
      '다른 영상 분석'   : 파일 고르는 창에서 영상을 골라 같은 과정으로 실시간 분석
      '무작위 영상 분석' : OpenCV 로 그린 무작위 영상을 같은 과정으로 실시간 분석
    버튼을 누르면 같은 창 안의 분석 화면으로 넘어간다 (main_window.py 가 화면을 바꾼다).

영상 경로를 코드에서 고칠 필요가 없으므로 문제지 기능 요구사항 1(입력)을 만족한다.
실행 인자 --video 도 그대로 남겨 두었다 (main.py).
"""

import os
import time

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                             QPushButton, QVBoxLayout, QWidget)

from .runs import list_runs

VIDEO_FILTER = "영상 파일 (*.mp4 *.avi *.mov *.mkv *.wmv *.m4v);;모든 파일 (*.*)"


class StartPage(QWidget):
    """시작 화면. 버튼을 누르면 신호(signal)를 보내고, 실제 분석 시작은 MainWindow 가 한다."""

    video_chosen = pyqtSignal(str)        # 분석할 영상 경로 (기본 영상 또는 고른 영상)
    random_chosen = pyqtSignal()          # 무작위 영상 분석
    run_chosen = pyqtSignal(str)          # 최근 결과 하나를 결과 화면에서 보기 (run_id)

    def __init__(self, root, default_video):
        super().__init__()
        self.root, self.default_video = root, default_video

        title = QLabel("컨베이어 실시간 검사·계수")
        title.setObjectName("title")
        sub = QLabel("부품을 세고 종류·치수를 재서 OK/NG 를 판정합니다.  "
                     "분석 영상이 재생되는 동안, 부품 하나의 분석이 끝날 때마다 결과 표와 그래프에 바로 나타납니다.")
        sub.setObjectName("muted")
        
        # 버튼 목록
        # 기본 영상 분석
        exists = os.path.exists(default_video)
        b_default = self._card_button("기본 영상 분석(처음 주어진 영상)")
        b_default.setEnabled(exists)
        b_default.clicked.connect(lambda: self.video_chosen.emit(self.default_video))
        cap_default = QLabel(os.path.basename(default_video) if exists else "기본 영상을 찾을 수 없습니다")
        cap_default.setObjectName("muted" if exists else "error")

        # 다른 영상 분석
        b_other = self._card_button("사용자 지정 영상 분석\n(파일 경로에서 직접 업로드)")
        b_other.clicked.connect(self.choose_video)
        cap_other = QLabel("파일을 골라 같은 방법으로 분석합니다")
        cap_other.setObjectName("muted")

        # 무작위 영상 분석
        b_random = self._card_button("무작위 영상 시뮬레이션 분석\n(OpenCV로 무작위로 생성됨)")
        b_random.clicked.connect(self.random_chosen.emit)
        cap_random = QLabel("OpenCV 로 그린 무작위 영상을 분석합니다\n"
                            "· 트랙바: Noise / Blur / Speed (0 = 정지)\n"
                            "· 영상 좌클릭: 부스러기 추가\n"
                            "· s: 영상·분석 저장 → random_saves/무작위영상_{날짜}/")
        cap_random.setObjectName("muted")

        # 버튼 배치
        cards = QHBoxLayout()
        cards.setSpacing(16)
        for btn, cap in ((b_default, cap_default), (b_other, cap_other), (b_random, cap_random)):
            card = QFrame()
            card.setObjectName("card")
            lay = QVBoxLayout(card)
            lay.addWidget(btn)
            lay.addWidget(cap)
            lay.addStretch(1)
            cards.addWidget(card, 1)

        hint = QLabel("분석 화면에서  q  를 누르거나 '분석 끝내기'를 누르면 분석을 멈춥니다. 표·그래프는 남아 있어 계속 조회할 수 있습니다.")
        hint.setObjectName("accent")

        # 최근 결과(이전에 기록한 결과들 불러오는 버튼)
        recent_title = QLabel("최근 결과 (두 번 누르면 결과 화면)")
        recent_title.setObjectName("h2")
        self.recent = QListWidget()
        self.recent.setMaximumHeight(170)
        self.recent.itemDoubleClicked.connect(lambda it: self.run_chosen.emit(it.data(Qt.UserRole)))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 24, 32, 24)
        lay.addWidget(title)
        lay.addWidget(sub)
        lay.addSpacing(16)
        lay.addLayout(cards)
        lay.addSpacing(10)
        lay.addWidget(hint)
        lay.addSpacing(16)
        lay.addWidget(recent_title)
        lay.addWidget(self.recent)
        lay.addStretch(1)
        self.refresh()

    @staticmethod
    def _card_button(text):
        b = QPushButton(text)
        b.setObjectName("big")
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumHeight(52)
        return b

    def refresh(self):
        """최근 결과 목록을 다시 읽는다 (시작 화면으로 돌아올 때마다)."""
        self.recent.clear()
        runs = list_runs(self.root)[:8]
        if not runs:
            self.recent.addItem("아직 분석한 결과가 없습니다.")
        for r in runs:
            it = QListWidgetItem(f"{r.label}   —   {time.strftime('%m-%d %H:%M', time.localtime(r.mtime))}")
            it.setData(Qt.UserRole, r.run_id)
            self.recent.addItem(it)

    def choose_video(self):
        '''
        분석할 영상 고르는 동작
        '''
        path, _ = QFileDialog.getOpenFileName(
            self, 
            "분석할 영상 고르기",
            os.path.dirname(os.path.abspath(self.default_video)), 
            VIDEO_FILTER
        )
        if path:
            self.video_chosen.emit(path)
