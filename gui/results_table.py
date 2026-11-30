# -*- coding: utf-8 -*-
"""
결과 표 모듈 — 추가 요구사항(출력 2)
  - ResultsTable : CSV 의 8개 열 + defect 열 바로 옆 'picture' 열(저장한 PNG 축소본)을 보여 주는 표.
                   사진을 누르면 원래 크기로 크게 본다.

ttk.Treeview 는 사진을 맨 왼쪽 열에만 넣을 수 있어서 "defect 열 옆에 사진" 요구를 맞출 수 없다.
그래서 스크롤되는 Canvas 안에 칸(Label)을 격자로 놓는 방식으로 표를 만들었다.
"""

import os
import tkinter as tk

from inspector.snapshot import snapshot_path

from .images import load_photo
from .theme import GRID, NG_INK, OK_INK, SURFACE, TEXT, TEXT_2

COLUMNS = [  # (열 이름, 칸 너비(글자 수), 정렬)
    ("object_id", 9, "e"), ("frame", 7, "e"), ("time_s", 7, "e"), ("type", 9, "w"),
    ("length_mm", 10, "e"), ("width_mm", 10, "e"), ("result", 7, "w"), ("defect", 10, "w"),
]
THUMB_W, THUMB_H = 192, 120


class ResultsTable(tk.Frame):
    """스크롤되는 결과 표. set_rows() 로 보여 줄 행을 바꾼다."""

    def __init__(self, master, fonts, frames_dir):
        super().__init__(master, bg=SURFACE)
        self.f = fonts
        self.frames_dir = frames_dir
        self.thumbs = {}                     # object_id → 축소 사진 (한 번 만든 것은 다시 씀)

        self.header = tk.Frame(self, bg=SURFACE)
        self.header.pack(fill="x")
        self.canvas = tk.Canvas(self, bg=SURFACE, highlightthickness=0)
        sb = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=SURFACE)
        self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        # 마우스가 표 위에 있을 때만 휠로 스크롤
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._on_wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))
        self._build_header()

    def _cell(self, parent, text, width, anchor, font, fg=TEXT, bg=SURFACE):
        return tk.Label(parent, text=text, width=width, anchor=anchor, font=font, fg=fg, bg=bg, padx=4)

    def _build_header(self):
        """머리글: CSV 열 이름 그대로 + picture."""
        for c, (name, w, anchor) in enumerate(COLUMNS):
            self._cell(self.header, name, w, anchor, self.f["bold"], bg="#e9e7e1").grid(row=0, column=c, sticky="nsew")
        tk.Label(self.header, text="picture (클릭하면 크게)", width=27, anchor="w", font=self.f["bold"],
                 bg="#e9e7e1", fg=TEXT, padx=4).grid(row=0, column=len(COLUMNS), sticky="nsew")

    def _thumb(self, object_id):
        """그 부품의 저장 사진 축소본 (없으면 None)."""
        if object_id not in self.thumbs:
            path = snapshot_path(self.frames_dir, object_id)
            self.thumbs[object_id] = load_photo(path, THUMB_W, THUMB_H) if os.path.exists(path) else None
        return self.thumbs[object_id]

    def set_rows(self, rows):
        """표 내용을 rows 로 바꾼다 (조건을 바꿀 때마다 불림)."""
        for w in self.body.winfo_children():
            w.destroy()
        if not rows:
            tk.Label(self.body, text="조건에 맞는 부품이 없습니다.", font=self.f["body"], fg=TEXT_2,
                     bg=SURFACE, pady=20).grid(row=0, column=0, columnspan=len(COLUMNS) + 1)
        for i, r in enumerate(rows):
            ink = NG_INK if r["result"] == "NG" else TEXT
            values = [r["object_id"], r["frame"], r["time_s"], r["type"], r["length_mm"], r["width_mm"],
                      r["result"], r["defect"]]
            for c, ((_, w, anchor), v) in enumerate(zip(COLUMNS, values)):
                fg = ink
                if COLUMNS[c][0] == "result":
                    fg = OK_INK if v == "OK" else NG_INK
                font = self.f["bold"] if COLUMNS[c][0] in ("result", "defect") and r["result"] == "NG" else self.f["body"]
                self._cell(self.body, str(v), w, anchor, font, fg=fg).grid(row=2 * i, column=c, sticky="nsew")
            photo = self._thumb(r["object_id"])
            if photo is not None:
                pic = tk.Label(self.body, image=photo, bg=SURFACE, cursor="hand2", padx=4, pady=3)
                pic.bind("<Button-1>", lambda e, oid=r["object_id"]: self.open_full(oid))
            else:
                pic = tk.Label(self.body, text="(사진 없음)", width=27, fg=TEXT_2, bg=SURFACE, font=self.f["small"])
            pic.grid(row=2 * i, column=len(COLUMNS), sticky="w")
            tk.Frame(self.body, height=1, bg=GRID).grid(row=2 * i + 1, column=0, columnspan=len(COLUMNS) + 1,
                                                        sticky="ew")
        self.canvas.yview_moveto(0)
        self.after_idle(self._sync_header_widths)

    def _sync_header_widths(self):
        """머리글(고정)과 본문(스크롤) 은 다른 격자라서, 열마다 둘 중 넓은 쪽 너비로 맞춘다."""
        self.update_idletasks()
        for c in range(len(COLUMNS) + 1):
            w = max(self.header.grid_bbox(c, 0)[2], self.body.grid_bbox(c, 0)[2] if self.body.winfo_children() else 0)
            if w > 0:
                self.header.grid_columnconfigure(c, minsize=w)
                self.body.grid_columnconfigure(c, minsize=w)

    def open_full(self, object_id):
        """사진을 원래 크기(영상 크기)로 새 창에 띄운다."""
        path = snapshot_path(self.frames_dir, object_id)
        photo = load_photo(path)
        if photo is None:
            return
        win = tk.Toplevel(self)
        win.title(f"object_id {object_id} — {os.path.basename(path)}")
        lbl = tk.Label(win, image=photo)
        lbl.image = photo                    # 사진이 지워지지 않게 참조 유지
        lbl.pack()
        tk.Label(win, text=path, font=self.f["small"], fg=TEXT_2).pack(anchor="w", padx=6, pady=4)
        win.bind("<Escape>", lambda e: win.destroy())

    def _on_wheel(self, event):
        self.canvas.yview_scroll(int(-event.delta / 120), "units")
