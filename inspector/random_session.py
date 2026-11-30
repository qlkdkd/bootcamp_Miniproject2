# -*- coding: utf-8 -*-
"""
무작위 영상 분석 모듈 — 추가 요구사항 3
  - RandomController : 분석하는 동안 원본 프레임을 기록해 두고, save() 로 '지금까지의 영상 + 분석 결과'를 저장한다.
                       트랙바(노이즈·블러·이동속도)와 마우스 좌클릭(부스러기 추가), 's' 키는 PyQt 분석 화면
                       (gui/analysis_page.py)이 받아서 RandomConveyor 의 값을 바꾸거나 save() 를 부른다.
  - start_random     : RandomConveyor(무작위 영상) + RandomController 로 Analyzer 를 만든다 (GUI 용).
  - run_random       : 화면 없이 끝까지 분석한다 (--random --headless, 점검용).
  영상 처리 과정은 영상 파일 분석과 완전히 같다 (pipeline.Analyzer).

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
from datetime import datetime

import cv2

from .pipeline import AnalysisResult, Analyzer, write_run_info
from .random_video import FPS, H, W, RandomConveyor

SAVE_PREFIX = "무작위영상"
LIVE_LABEL = f"{SAVE_PREFIX} (live)"

# 트랙바 (이름, 최댓값, 기본값) — 분석 화면의 슬라이더가 쓴다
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
    """Analyzer 에 끼워 넣는 추가 조작: 원본 프레임 기록(on_frame)과 's' 저장(save)."""

    def __init__(self, conveyor, csv_path, frames_dir, save_root, record=True):
        self.conv = conveyor
        self.csv_path, self.frames_dir = csv_path, frames_dir
        self.save_root = save_root
        self.rec = SegmentRecorder() if record else None
        self.saves = []           # 저장한 폴더 경로
        self.threads = []

    def on_frame(self, frame, frame_idx):
        """Analyzer 가 원본 프레임을 읽은 직후 부른다 → 저장용 영상에 쓴다."""
        if self.rec is not None:
            self.rec.write(frame)

    def save(self, frame_idx):
        """지금까지의 영상과 분석 결과를 random_saves/무작위영상_{날짜}/ 에 저장하고 (폴더, 부품 수) 를 돌려준다."""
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
        if os.path.isdir(self.frames_dir):
            shutil.copytree(self.frames_dir, frames_out)
        else:
            os.makedirs(frames_out)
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
        print(f"[random] saved -> {out_dir}", flush=True)
        return out_dir, len(rows)

    def finish(self):
        for t in self.threads:                      # 저장 중인 영상이 끝까지 쓰이도록 기다린다
            t.join()
        if self.rec is not None:
            self.rec.close()
            self.rec = None


def live_paths(results_root):
    """무작위 영상을 분석하는 동안 쓰는 (저장 전) 결과 위치."""
    out_dir = os.path.join(results_root, "_random_live")
    return os.path.join(out_dir, "random_live_log.csv"), os.path.join(out_dir, "frames")


def start_random(results_root, save_root, seed=None, max_frames=None, always_view=True, verbose=False,
                 record=True):
    """
    무작위 영상 분석을 시작한다. 분석 결과는 results/_random_live/ 에 쓰고(결과 화면용),
    save() 를 부를 때마다 random_saves/ 에 따로 저장한다.
    반환: (Analyzer, RandomController, RandomConveyor)
    """
    csv_path, frames_dir = live_paths(results_root)
    conv = RandomConveyor(seed=seed, max_frames=max_frames,
                          noise=TB_NOISE[2], blur=TB_BLUR[2], speed=float(TB_SPEED[2]))
    ctl = RandomController(conv, csv_path, frames_dir, save_root, record=record)
    an = Analyzer(LIVE_LABEL, csv_path, frames_dir, source=conv, controller=ctl, always_view=always_view,
                  verbose=verbose)
    return an, ctl, conv


def finish_random(an, ctl, conv, stopped=False):
    """무작위 영상 분석을 끝낸다: 저장 중인 영상을 기다리고, 요약·점검용 정답을 남긴다. 반환: AnalysisResult"""
    try:
        result = an.finish(stopped=stopped)
    finally:
        ctl.finish()
    write_run_info(result, extra=dict(source="random", saves=[os.path.basename(p) for p in ctl.saves]))
    with open(os.path.join(os.path.dirname(an.csv_path), "truth.json"), "w", encoding="utf-8") as f:
        json.dump(conv.truth, f)                     # 점검용 정답(만든 부품 목록). 분석 코드는 읽지 않는다.
    return result


def run_random(results_root, save_root, seed=None, max_frames=None, verbose=False, record=True):
    """화면 없이 무작위 영상을 max_frames 까지 분석한다 (점검용). 반환: (AnalysisResult, RandomController)"""
    an, ctl, conv = start_random(results_root, save_root, seed=seed, max_frames=max_frames, always_view=False,
                                 verbose=verbose, record=record)
    try:
        while not an.done:
            an.step()
    finally:
        result = finish_random(an, ctl, conv)
    return result, ctl
