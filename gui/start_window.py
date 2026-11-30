# -*- coding: utf-8 -*-
"""
시작 화면 모듈 — 추가 요구사항(입력)
  - StartWindow : 프로그램을 켜면 처음 뜨는 창. 버튼 두 개.
      '기본 영상 분석' : 프로젝트에 들어 있는 기본 영상(conveyor_practice.mp4)을 실시간 분석
      '다른 영상 분석' : 파일 고르는 창에서 영상을 골라 같은 과정으로 실시간 분석
    분석이 끝나면(영상 끝, q, 영상 창 닫기) 결과 화면을 띄우고, 결과 화면을 닫으면 다시 시작 화면으로 온다.

영상 경로를 코드에서 고칠 필요가 없으므로 문제지 기능 요구사항 1(입력)을 만족한다.
실행 인자 --video 도 그대로 남겨 두었다 (main.py).
"""

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from inspector.pipeline import output_paths, run_analysis

from .results_window import ResultsWindow
from .theme import ACCENT, PANEL, TEXT, TEXT_2, fonts

VIDEO_TYPES = [("영상 파일", "*.mp4 *.avi *.mov *.mkv *.wmv *.m4v"), ("모든 파일", "*.*")]


class StartWindow:
    """시작 화면과 '분석 → 결과 화면 → 시작 화면' 흐름을 관리한다."""

    def __init__(self, root, default_video, results_root, sync=True):
        self.root = root
        self.default_video = default_video
        self.results_root = results_root
        self.sync = sync
        self.f = fonts()
        root.title("컨베이어 실시간 검사·계수")
        root.configure(bg=PANEL)
        root.resizable(False, False)
        self._build()

    def _build(self):
        f = self.f
        wrap = tk.Frame(self.root, bg=PANEL, padx=40, pady=30)
        wrap.pack()
        tk.Label(wrap, text="컨베이어 실시간 검사·계수", font=f["title"], bg=PANEL, fg=TEXT).pack(anchor="w")
        tk.Label(wrap, text="부품을 세고 종류·치수를 재서 OK/NG 를 판정합니다.", font=f["body"], bg=PANEL,
                 fg=TEXT_2).pack(anchor="w", pady=(4, 24))

        style = ttk.Style(self.root)
        style.configure("Big.TButton", font=f["button"], padding=(20, 14))

        b1 = ttk.Button(wrap, text="기본 영상 분석", style="Big.TButton", command=self.analyze_default)
        b1.pack(fill="x")
        exists = os.path.exists(self.default_video)
        tk.Label(wrap, text=("  " + os.path.basename(self.default_video)) if exists else "  기본 영상을 찾을 수 없습니다",
                 font=f["small"], bg=PANEL, fg=TEXT_2 if exists else "#c0392b").pack(anchor="w", pady=(4, 16))
        if not exists:
            b1.state(["disabled"])

        ttk.Button(wrap, text="다른 영상 분석", style="Big.TButton", command=self.analyze_other).pack(fill="x")
        tk.Label(wrap, text="  파일을 골라 같은 방법으로 분석합니다", font=f["small"], bg=PANEL,
                 fg=TEXT_2).pack(anchor="w", pady=(4, 20))

        tk.Label(wrap, text="분석 창에서  q  를 누르거나 창을 닫으면 그때까지의 결과 화면으로 넘어갑니다.",
                 font=f["small"], bg=PANEL, fg=ACCENT).pack(anchor="w")
        self.status = tk.Label(wrap, text="", font=f["small"], bg=PANEL, fg=TEXT_2)
        self.status.pack(anchor="w", pady=(6, 0))

    # -- 버튼 동작 -------------------------------------------------------------
    def analyze_default(self):
        self.run(self.default_video)

    def analyze_other(self):
        path = filedialog.askopenfilename(parent=self.root, title="분석할 영상 고르기", filetypes=VIDEO_TYPES,
                                          initialdir=os.path.dirname(os.path.abspath(self.default_video)))
        if path:
            self.run(path)

    def run(self, video_path):
        """시작 화면을 숨기고 실시간 분석(OpenCV 창)을 돌린 뒤 결과 화면을 연다."""
        csv_path, frames_dir = output_paths(video_path, self.results_root)
        self.root.withdraw()
        self.root.update()
        try:
            result = run_analysis(video_path, csv_path, frames_dir, show=True, sync=self.sync)
        except Exception as e:                       # 영상을 못 여는 경우 등
            self.root.deiconify()
            messagebox.showerror("분석할 수 없음", str(e), parent=self.root)
            return
        self.status.config(text=f"마지막 분석: {os.path.basename(video_path)} → {result.total}개 기록")
        show_results(self.root, result, self.f, on_close=self.root.deiconify)


def show_results(root, result, f, on_close=None):
    """결과 화면을 띄운다 (시작 화면에서도, 실행 인자로 바로 분석했을 때도 같은 함수)."""
    win = ResultsWindow(root, result, f, on_close=on_close)
    win.lift()
    win.focus_force()
    return win
