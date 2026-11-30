# -*- coding: utf-8 -*-
"""
결과 화면 모듈 — 추가 요구사항(출력 2, 3, 4)
  - ResultsWindow : 분석이 끝나면 뜨는 창.
      위   : 요약(전체/OK/NG) + 조건 선택(type, defect) — 필터는 그래프·표 위 한 줄에 둔다
      왼쪽 : CSV 표 + defect 열 옆 사진 (ResultsTable)
      오른쪽: 종류별 결함 누적 막대그래프 (StackedBarChart)
    조건을 바꾸면 표와 그래프가 함께 바뀐다.
"""

import os
import tkinter as tk
from tkinter import ttk

from .bar_chart import StackedBarChart
from .results_data import count_matrix, filter_records, load_records
from .results_table import ResultsTable
from .theme import ALL, DEFECT_ORDER, NG_INK, OK_INK, PANEL, SURFACE, TEXT, TEXT_2, TYPE_ORDER


def short_path(path):
    """프로그램 폴더 기준 상대 경로로 짧게 보여 준다 (다른 드라이브라 안 되면 그대로)."""
    try:
        rel = os.path.relpath(path, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return path if rel.startswith("..") else rel
    except ValueError:
        return path


class ResultsWindow(tk.Toplevel):
    """분석 결과(AnalysisResult)를 받아 표·사진·그래프로 보여 주는 창."""

    def __init__(self, master, result, fonts, on_close=None):
        super().__init__(master, bg=PANEL)
        self.result = result
        self.f = fonts
        self.on_close = on_close
        self.rows = load_records(result.csv_path)          # CSV 가 원본 (채점용 파일과 같은 내용)
        self.title(f"검사 결과 — {os.path.basename(result.video_path)}")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()   # 화면 크기에 맞춰 창 크기 정하기
        self.geometry(f"{min(sw - 40, 1600)}x{min(sh - 90, 900)}+10+10")
        self.minsize(1100, 600)
        self.protocol("WM_DELETE_WINDOW", self.close)

        self.type_var = tk.StringVar(value=ALL)
        self.defect_var = tk.StringVar(value=ALL)
        self._build_top()
        body = tk.Frame(self, bg=PANEL)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        right = tk.Frame(body, bg=PANEL)                    # 그래프 칸을 먼저 자리 잡아 창이 좁아도 잘리지 않게
        right.pack(side="right", fill="y", padx=(12, 0))
        self.table = ResultsTable(body, fonts, result.frames_dir)
        self.table.pack(side="left", fill="both", expand=True)
        self.chart = StackedBarChart(right, fonts)
        self.chart.pack(fill="x")
        self.shown_label = tk.Label(right, font=self.f["body"], bg=PANEL, fg=TEXT_2, justify="left", anchor="w")
        self.shown_label.pack(fill="x", pady=(10, 0))
        tk.Label(right, text=f"CSV : {short_path(result.csv_path)}\n사진 : {short_path(result.frames_dir)}",
                 font=self.f["small"], bg=PANEL, fg=TEXT_2, justify="left", anchor="w",
                 wraplength=500).pack(fill="x", pady=(8, 0))
        btns = tk.Frame(right, bg=PANEL)
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="결과 폴더 열기", command=self.open_folder).pack(side="left")
        ttk.Button(btns, text="시작 화면으로", command=self.close).pack(side="right")
        self.apply_filter()

    def _build_top(self):
        """요약 숫자와 조건 선택 한 줄."""
        top = tk.Frame(self, bg=PANEL)
        top.pack(fill="x", padx=12, pady=12)
        r = self.result
        tk.Label(top, text=os.path.basename(r.video_path), font=self.f["h2"], bg=PANEL, fg=TEXT).pack(side="left")
        state = " (중간에 종료)" if r.stopped_by_user else ""
        tk.Label(top, text=f"   전체 {r.total}", font=self.f["h2"], bg=PANEL, fg=TEXT).pack(side="left")
        tk.Label(top, text=f"  OK {r.ok}", font=self.f["h2"], bg=PANEL, fg=OK_INK).pack(side="left")
        tk.Label(top, text=f"  NG {r.ng}", font=self.f["h2"], bg=PANEL, fg=NG_INK).pack(side="left")
        tk.Label(top, text=state, font=self.f["body"], bg=PANEL, fg=TEXT_2).pack(side="left")

        ttk.Button(top, text="조건 초기화", command=self.reset_filter).pack(side="right")
        for label, var, values in (("defect", self.defect_var, DEFECT_ORDER), ("type", self.type_var, TYPE_ORDER)):
            box = ttk.Combobox(top, textvariable=var, values=[ALL] + values, state="readonly", width=11,
                               font=self.f["body"])
            box.pack(side="right", padx=(4, 14))
            box.bind("<<ComboboxSelected>>", lambda e: self.apply_filter())
            tk.Label(top, text=label, font=self.f["bold"], bg=PANEL, fg=TEXT).pack(side="right")

    def apply_filter(self):
        """선택한 type·defect 조건으로 표와 그래프를 다시 만든다."""
        t, d = self.type_var.get(), self.defect_var.get()
        rows = filter_records(self.rows, t, d)
        self.table.set_rows(rows)
        types = TYPE_ORDER if t == ALL else [t]
        cond = "조건 없음" if t == ALL and d == ALL else f"type={t}, defect={d}"
        self.chart.show(count_matrix(rows), types, "종류별 개수 (결함별 누적)")
        ok = sum(1 for r in rows if r["result"] == "OK")
        self.shown_label.config(text=f"조회 조건 : {cond}\n표시 {len(rows)}개  (OK {ok}, NG {len(rows) - ok})"
                                     f"  /  전체 {len(self.rows)}개")

    def reset_filter(self):
        self.type_var.set(ALL)
        self.defect_var.set(ALL)
        self.apply_filter()

    def open_folder(self):
        """CSV 와 사진이 있는 폴더를 파일 탐색기로 연다 (Windows)."""
        folder = os.path.dirname(os.path.abspath(self.result.csv_path))
        if hasattr(os, "startfile"):
            os.startfile(folder)

    def close(self):
        self.destroy()
        if self.on_close:
            self.on_close()
