# -*- coding: utf-8 -*-
"""
실시간 분석 파이프라인 모듈  [VIDEO 1, 2, 3, 5]
  - AnalysisResult : 분석 한 번의 결과 요약 (CSV 경로, 사진 폴더, 개수 등)
  - output_paths   : 영상 이름으로 결과 폴더·CSV·사진 폴더 경로를 정한다
  - run_analysis   : 영상 하나를 처음부터 끝까지 실시간으로 처리한다.

기존 프로젝트(miniproject2)의 conveyor_inspector.py 의 main() 반복문을 그대로 옮겨 함수로 만들었다.
그래서 GUI 의 '기본 영상 분석', '다른 영상 분석', 실행 인자(--video) 모두 같은 처리 과정을 탄다
(추가 요구사항: "영상만 다르고 프로세스는 동일").
기존에서 달라진 점은 다음뿐이다.
  1) 부품을 기록할 때마다 그 프레임을 PNG 로 저장 (snapshot.py)          — 추가 요구사항 출력 1
  2) 영상 창의 X 버튼으로 닫아도 q 와 똑같이 끝냄                           — GUI 로 돌아가기 위해
  3) 결과를 print 대신 AnalysisResult 로 돌려줌                             — 결과 화면에 넘기기 위해
  4) [추가 요구사항 3] 영상 파일 대신 source(무작위 영상)를 넣을 수 있고,
     controller 로 트랙바·마우스·'s' 키 같은 추가 조작을 끼워 넣을 수 있다 (random_session.py).
     영상 처리 순서는 그대로라서 무작위 영상도 똑같은 과정으로 분석된다.
  5) 분석이 끝나면 요약(run_info.json)을 CSV 옆에 남긴다 — Dash 결과 화면이 읽는다.
"""

import glob
import json
import os
import time
from collections import deque
from dataclasses import dataclass

import cv2

from .belt import BeltLocator
from .classifier import classify
from .config import Config
from .counter import CrossingCounter
from .csv_logger import CsvLogger
from .marker import MarkerCalibrator
from .renderer import Renderer
from .segmenter import PartSegmenter
from .snapshot import save_snapshot


@dataclass
class AnalysisResult:
    """분석 한 번의 결과 요약. 결과 화면(GUI)은 이것을 받아 CSV 와 사진을 읽는다."""
    video_path: str
    csv_path: str
    frames_dir: str
    total: int
    ok: int
    ng: int
    last_frame: int
    stopped_by_user: bool      # q 또는 창 닫기로 중간에 끝냈는가


def output_paths(video_path, results_root):
    """
    결과 저장 위치를 정한다.
      results/<영상이름>/<영상이름>_log.csv
      results/<영상이름>/frames/obj_00001.png ...
    """
    stem = os.path.splitext(os.path.basename(video_path))[0] # 결과 분석 파일
    out_dir = os.path.join(results_root, stem) # 결과 파일이 담긴 폴더
    return os.path.join(out_dir, f"{stem}_log.csv"), os.path.join(out_dir, "frames")


def _prepare_frames_dir(frames_dir):
    """사진 폴더를 만들고, 같은 영상을 예전에 분석하며 남긴 obj_*.png 는 지운다 (이번 CSV 와 번호가 섞이지 않게)."""
    os.makedirs(frames_dir, exist_ok=True) # 프레임 담긴 폴더 생성
    # 이전에 분석한 같은 영상 프레임 지우기
    for old in glob.glob(os.path.join(frames_dir, "obj_*.png")):
        os.remove(old)


RUN_INFO = "run_info.json"


def write_run_info(result, extra=None):
    """결과 요약을 CSV 와 같은 폴더의 run_info.json 으로 남긴다 (결과 화면에서 '중간에 종료' 등을 보여 주려고)."""
    info = dict(video_path=result.video_path, csv_path=os.path.basename(result.csv_path),
                frames_dir=os.path.relpath(result.frames_dir, os.path.dirname(os.path.abspath(result.csv_path))),
                total=result.total, ok=result.ok, ng=result.ng, last_frame=result.last_frame,
                stopped_by_user=result.stopped_by_user)
    if extra:
        info.update(extra)
    path = os.path.join(os.path.dirname(os.path.abspath(result.csv_path)), RUN_INFO)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    return path


def run_analysis(video_path, csv_path, frames_dir, show=True, sync=True, save_video=None, verbose=False,
                 source=None, controller=None, win_title=None):
    """
    영상 하나를 실시간으로 분석한다.
    프레임 반복 구조: 읽기 → 처리 → 기록(CSV+PNG) → 그리기 → 키 입력 (동영상 입출력 교안 1-1)
      show=False  : 화면 없이 최대 속도로 처리 (점검용)
      sync=False  : 영상 FPS 에 맞춰 기다리지 않음
      save_video  : 결과 화면을 mp4 로 저장할 경로 (선택)
      source      : 영상 파일 대신 쓸 프레임 공급자 (read/get/release 가 있는 객체, 예: RandomConveyor)
      controller  : 추가 조작 (None 이면 기존과 똑같이 동작). 있는 메서드만 부른다.
                      setup(win)                       창을 만든 직후 (트랙바·마우스 등록)
                      on_frame(frame, frame_idx)       원본 프레임을 읽은 직후 (영상 저장용)
                      on_key(key, frame_idx) -> bool   키 입력마다, True 면 분석 종료
                      decorate(view)                   보여 주기 직전에 화면에 글자 더 쓰기
      win_title   : 분석 창 제목 (None 이면 기본 제목)
    """
    cfg = Config()

    # 분석 비디오 연결
    cap = source if source is not None else cv2.VideoCapture(video_path)
    # 비디오 못열면 종료
    if not cap.isOpened():
        raise FileNotFoundError(f"영상을 열 수 없습니다: {video_path}")
    # 영상 프레임 가져오기
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    if fps <= 1 or fps > 1000:
        fps = 60.0
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True) # 결과 프레임 담길 폴더 생성
    _prepare_frames_dir(frames_dir) # 이전에 생성한 폴더 제거

    belt_loc = BeltLocator(cfg) # 벨트 찾기
    marker = MarkerCalibrator(cfg) # 기준 원으로 물체 크기 측정
    seg = PartSegmenter(cfg) # 물체 검출
    counter = CrossingCounter(cfg) # 물건 세기
    logger = CsvLogger(csv_path) # csv에 물건 정보 저장
    renderer = Renderer(cfg) # 결과화면 만들기
    stats = {k: 0 for k in ("TOTAL", "OK", "NG", "DISC", "WASHER", "BLOCK", "ROD",
                            "NG_DISC", "NG_WASHER", "NG_BLOCK", "NG_ROD")} # 물건 정보 담긴 딕셔너리
    recent = deque(maxlen=8) # 최근 프레임 저장할 큐
    writer = None
    win = win_title or "Conveyor Inspector (q or close window: finish)" # 제목
    ctl = controller
    if show:
        cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)                 # 창을 먼저 만들어야 트랙바·마우스를 붙일 수 있다
        if ctl is not None and hasattr(ctl, "setup"):
            ctl.setup(win)
    frame_idx = -1
    stopped = False # 멈춤 여부
    t_next = time.perf_counter()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break   # 영상 끝
            frame_idx += 1  # 첫 프레임 = 0
            if ctl is not None and hasattr(ctl, "on_frame"):
                ctl.on_frame(frame, frame_idx)
            t0 = time.perf_counter()
            # 흑백 영상이므로 1채널 밝기만 쓴다 (OpenCV 시작 교안 3, 색공간 교안 4: 모양·크기·개수는 흑백으로 충분)
            # 영상이 흑백이면 채널 그대로, 아니면 컬러로 변환
            gray = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            belt_loc.update(gray) # 벨트 상태 업데이트
            belt = belt_loc.band(gray.shape[0]) # 벨트의 상태
            marker.update(gray, belt[0]) # 물체 상태 업데이트
            dets = seg.detect(gray, belt, marker.white_level, marker.mm_per_px) # 물건 정보 저장
            crossed = counter.update(dets) # 프레임 검출 상태 업데이트

            recorded = []                                               # 이번 프레임에 기록한 (track, 결과)
            for t in sorted(crossed, key=lambda t: t.cx, reverse=True):   # 같은 프레임이면 먼저 넘은(더 오른쪽) 순
                res = classify(t.samples, marker.mm_per_px, cfg)
                oid = logger.write(frame_idx, fps, res)
                res.update(id=oid, frame=frame_idx, fps=fps)
                t.result = res
                recent.append(res)
                renderer.flash.append((frame_idx, t.cx, t.cy, oid))
                recorded.append((t, res))
                stats["TOTAL"] += 1
                stats[res["result"]] += 1
                stats[res["type"]] += 1
                if res["result"] == "NG":
                    stats["NG_" + res["type"]] += 1
                if verbose:
                    print(f"#{oid:3d} f{frame_idx:5d} {res['type']:6s} {res['length_mm']:5.1f} x "
                          f"{res['width_mm']:5.1f} {res['result']} {res['defect']}")
            proc_ms = (time.perf_counter() - t0) * 1000

            need_view = show or save_video or recorded
            if not need_view:
                continue
            view = renderer.draw(frame, belt, marker, seg, counter, stats, frame_idx, fps, proc_ms, recent)
            # 분석 완료한 부품의 프레임을 PNG 로 저장 (영상 부분만, 그 부품에 노란 표시)
            h, w = frame.shape[:2]
            for t, res in recorded:
                save_snapshot(view[:h, :w], t.last_det, res, frames_dir)
            if save_video:
                if writer is None:
                    writer = cv2.VideoWriter(save_video, cv2.VideoWriter_fourcc(*"mp4v"), fps,
                                             (view.shape[1], view.shape[0]))
                writer.write(view)
            if not show:
                continue
            if ctl is not None and hasattr(ctl, "decorate"):
                ctl.decorate(view)
            cv2.imshow(win, view)
            # 영상 FPS 에 맞춰 재생 (처리 시간만큼 빼고 기다림, 동영상 입출력 교안 2)
            t_next += 1.0 / fps
            wait = 1 if not sync else max(1, int((t_next - time.perf_counter()) * 1000))
            if wait == 1 and sync:
                t_next = time.perf_counter()
            key = cv2.waitKey(wait) & 0xFF                               # & 0xFF : 동영상 입출력 교안 5-6
            if key == ord("q") or cv2.getWindowProperty(win, cv2.WND_PROP_VISIBLE) < 1:
                stopped = True                                          # q 또는 창 닫기
                break
            if ctl is not None and hasattr(ctl, "on_key") and ctl.on_key(key, frame_idx):
                stopped = True
                break
    finally:
        logger.close()                                                  # 어떤 경우에도 로그 파일 닫기
        cap.release()
        if writer is not None:
            writer.release()
        cv2.destroyAllWindows()
        cv2.waitKey(1)                                                  # Windows 에서 창이 실제로 닫히게 한 번 돌림
    result = AnalysisResult(video_path=video_path, csv_path=csv_path, frames_dir=frames_dir,
                            total=stats["TOTAL"], ok=stats["OK"], ng=stats["NG"],
                            last_frame=frame_idx, stopped_by_user=stopped)
    write_run_info(result)
    return result
