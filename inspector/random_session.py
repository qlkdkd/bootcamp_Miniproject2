# -*- coding: utf-8 -*-
"""
무작위 영상 분석 모듈 — 추가 요구사항 3
  - RandomController : 분석 창에 트랙바(노이즈·블러·이동속도)와 마우스 좌클릭(부스러기 추가)을 붙이고,
                       's' 키로 '지금까지의 영상 + 분석 결과'를 저장한다.
  - run_random       : RandomConveyor(무작위 영상) + RandomController 로 run_analysis 를 돌린다.
                       영상 처리 과정은 영상 파일 분석과 완전히 같다 (pipeline.run_analysis).

[저장 ('s' 키)]
  random_saves/무작위영상_{날짜}/
      무작위영상_{날짜}.mp4     지금까지 만든 원본 영상 (분석 표시 없이 카메라가 본 그대로)
      무작위영상_{날짜}.csv     지금까지의 분석 결과 (문제지 CSV 형식)
      frames/obj_00001.png …   부품을 기록한 순간의 사진
      run_info.json            요약 (결과 화면용)
  {날짜} = YYYYMMDD_HHMMSS (초까지 넣어 여러 번 눌러도 이름이 겹치지 않게).
  저장한 영상은 처음 프레임부터 들어 있으므로 '다른 영상 분석'으로 다시 분석하면 같은 결과가 나와야 한다.

  원본 프레임은 분석하는 동안 임시 폴더에 조각(segment) mp4 로 계속 쓴다.
  's' 를 누르면 지금 조각을 닫고 새 조각을 열어 영상 쓰기를 이어 가고, 닫힌 조각들을 이어 붙여 저장한다.
  이어 붙이기는 별도 스레드에서 해서 분석 화면이 멈추지 않는다.
"""

import json
import os
import shutil
import tempfile
import threading
import time
from datetime import datetime

import cv2

from .pipeline import AnalysisResult, run_analysis, write_run_info
from .random_video import FPS, H, W, RandomConveyor

SAVE_PREFIX = "무작위영상"
WIN_TITLE = "Random Conveyor (trackbars | left click: debris | s: save | q: finish)"

# 트랙바 (이름, 최댓값, 기본값)
TB_NOISE = ("Noise", 50, 6)
TB_BLUR = ("Blur", 10, 1)
TB_SPEED = ("Speed", 12, 4)          # 0 = 정지 (최저)


class SegmentRecorder:
    """원본 프레임을 임시 폴더의 조각 mp4 들에 계속 쓰고, 필요할 때 처음부터 지금까지를 하나로 이어 붙인다."""

    def __init__(self, fps=FPS, size=(W, H)):
        self.fps, self.size = fps, size
        self.dir = tempfile.mkdtemp(prefix="random_conveyor_")
        self.closed = []          # 다 쓴 조각 경로
        self.writer = None
        self.cur = None
        self._open_new()

    def _open_new(self):
        self.cur = os.path.join(self.dir, f"seg_{len(self.closed):04d}.mp4")
        self.writer = cv2.VideoWriter(self.cur, cv2.VideoWriter_fourcc(*"mp4v"), self.fps, self.size)

    def write(self, frame):
        self.writer.write(frame)

    def cut(self):
        """지금 조각을 닫고 새 조각을 연다. 지금까지의 조각 목록(복사본)을 돌려준다."""
        self.writer.release()
        self.closed.append(self.cur)
        self._open_new()
        return list(self.closed)

    def concat(self, segments, out_path):
        """조각들을 순서대로 읽어 out_path 하나로 이어 쓴다. 쓴 프레임 수를 돌려준다."""
        tmp = out_path + ".part.mp4"
        wr = cv2.VideoWriter(tmp, cv2.VideoWriter_fourcc(*"mp4v"), self.fps, self.size)
        n = 0
        for seg in segments:
            cap = cv2.VideoCapture(seg)
            while True:
                ok, f = cap.read()
                if not ok:
                    break
                wr.write(f)
                n += 1
            cap.release()
        wr.release()
        os.replace(tmp, out_path)
        return n

    def close(self):
        if self.writer is not None:
            self.writer.release()
            self.writer = None
        shutil.rmtree(self.dir, ignore_errors=True)


class RandomController:
    """run_analysis 에 끼워 넣는 추가 조작: 트랙바, 마우스 좌클릭, 's' 저장."""

    def __init__(self, conveyor, csv_path, frames_dir, save_root, record=True):
        self.conv = conveyor
        self.csv_path, self.frames_dir = csv_path, frames_dir
        self.save_root = save_root
        self.rec = SegmentRecorder() if record else None
        self.win = None
        self.message, self.message_until = "", 0.0
        self.saves = []           # 저장한 폴더 경로
        self.threads = []

    # -- run_analysis 훅 --------------------------------------------------------
    def setup(self, win):
        self.win = win
        for name, mx, default in (TB_NOISE, TB_BLUR, TB_SPEED):
            cv2.createTrackbar(name, win, default, mx, lambda v: None)
        cv2.setMouseCallback(win, self._on_mouse)
        self._read_trackbars()

    def on_frame(self, frame, frame_idx):
        if self.win is not None:
            self._read_trackbars()                 # 다음 프레임부터 바뀐 값으로 그린다
        if self.rec is not None:
            self.rec.write(frame)

    def on_key(self, key, frame_idx):
        if key in (ord("s"), ord("S")):
            self.save(frame_idx)
        return False

    def decorate(self, view):
        """영상 아래쪽에 조작 안내와 저장 메시지를 쓴다."""
        c = self.conv
        state = "STOPPED" if c.speed <= 0 else f"speed {c.speed:.0f}px/f"
        text = f"RANDOM  noise {c.noise}  blur {c.blur}  {state}   | click: debris  s: save  q: finish"
        cv2.rectangle(view, (0, H - 22), (W, H), (25, 25, 25), -1)
        cv2.putText(view, text, (6, H - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 230, 230), 1, cv2.LINE_AA)
        if time.time() < self.message_until:
            cv2.rectangle(view, (0, H - 46), (W, H - 22), (40, 90, 40), -1)
            cv2.putText(view, self.message, (6, H - 29), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1,
                        cv2.LINE_AA)

    # -- 조작 ------------------------------------------------------------------
    def _read_trackbars(self):
        try:
            self.conv.noise = cv2.getTrackbarPos(TB_NOISE[0], self.win)
            self.conv.blur = cv2.getTrackbarPos(TB_BLUR[0], self.win)
            self.conv.speed = float(cv2.getTrackbarPos(TB_SPEED[0], self.win))
        except cv2.error:                          # 창이 이미 닫힌 경우
            pass

    def _on_mouse(self, event, x, y, flags, param):
        """영상 부분(왼쪽 위 640×400)을 좌클릭하면 그 자리에 부스러기를 추가한다."""
        if event == cv2.EVENT_LBUTTONDOWN and 0 <= x < W and 0 <= y < H:
            self.conv.add_debris(x, y)

    def save(self, frame_idx):
        """지금까지의 영상과 분석 결과를 random_saves/무작위영상_{날짜}/ 에 저장한다."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = f"{SAVE_PREFIX}_{stamp}"
        out_dir = os.path.join(self.save_root, base)
        k = 2
        while os.path.exists(out_dir):              # 같은 초에 두 번 누른 경우
            base = f"{SAVE_PREFIX}_{stamp}_{k}"
            out_dir = os.path.join(self.save_root, base)
            k += 1
        os.makedirs(out_dir)
        # 분석 결과: CSV 는 기록할 때마다 flush 되므로 지금 복사하면 지금까지의 결과가 모두 들어 있다
        csv_out = os.path.join(out_dir, base + ".csv")
        shutil.copyfile(self.csv_path, csv_out)
        frames_out = os.path.join(out_dir, "frames")
        shutil.copytree(self.frames_dir, frames_out) if os.path.isdir(self.frames_dir) else os.makedirs(frames_out)
        with open(csv_out, encoding="utf-8") as f:
            rows = [line.split(",") for line in f.read().splitlines()[1:] if line]
        ok = sum(1 for r in rows if len(r) > 6 and r[6] == "OK")
        video_out = os.path.join(out_dir, base + ".mp4")
        result = AnalysisResult(video_path=video_out, csv_path=csv_out, frames_dir=frames_out,
                                total=len(rows), ok=ok, ng=len(rows) - ok, last_frame=frame_idx,
                                stopped_by_user=False)
        write_run_info(result, extra=dict(source="random", saved_at_frame=frame_idx,
                                          video_path=os.path.basename(video_out)))
        if self.rec is not None:                    # 영상: 조각을 이어 붙이는 일은 스레드로
            segs = self.rec.cut()
            t = threading.Thread(target=self.rec.concat, args=(segs, video_out), daemon=False)
            t.start()
            self.threads.append(t)
        self.saves.append(out_dir)
        self.message = f"saved: {base}  (.mp4 .csv, frame 0-{frame_idx}, {len(rows)} parts)"
        self.message_until = time.time() + 3.0
        print(f"[random] saved -> {out_dir}", flush=True)
        return out_dir

    def finish(self):
        for t in self.threads:                      # 저장 중인 영상이 끝까지 쓰이도록 기다린다
            t.join()
        if self.rec is not None:
            self.rec.close()


def live_paths(results_root):
    """무작위 영상을 분석하는 동안 쓰는 (저장 전) 결과 위치."""
    out_dir = os.path.join(results_root, "_random_live")
    return os.path.join(out_dir, "random_live_log.csv"), os.path.join(out_dir, "frames")


def run_random(results_root, save_root, show=True, sync=True, seed=None, max_frames=None, verbose=False,
               record=True):
    """
    무작위 영상을 만들면서 실시간으로 분석한다. q 또는 창 닫기로 끝낸다.
    분석 결과는 results/_random_live/ 에 쓰고(결과 화면용), 's' 를 누를 때마다 random_saves/ 에 따로 저장한다.
    반환: (AnalysisResult, RandomController)
    """
    csv_path, frames_dir = live_paths(results_root)
    conv = RandomConveyor(seed=seed, max_frames=max_frames)
    ctl = RandomController(conv, csv_path, frames_dir, save_root, record=record)
    try:
        result = run_analysis(f"{SAVE_PREFIX} (live)", csv_path, frames_dir, show=show, sync=sync,
                              verbose=verbose, source=conv, controller=ctl, win_title=WIN_TITLE)
    finally:
        ctl.finish()
    write_run_info(result, extra=dict(source="random", saves=[os.path.basename(p) for p in ctl.saves]))
    with open(os.path.join(os.path.dirname(csv_path), "truth.json"), "w", encoding="utf-8") as f:
        json.dump(conv.truth, f)                     # 점검용 정답(만든 부품 목록). 분석 코드는 읽지 않는다.
    return result, ctl
