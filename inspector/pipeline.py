# -*- coding: utf-8 -*-
"""
실시간 분석 파이프라인 모듈  [VIDEO 1, 2, 3, 5]
  - AnalysisResult : 분석 한 번의 결과 요약 (CSV 경로, 사진 폴더, 개수 등)
  - output_paths   : 영상 이름으로 결과 폴더·CSV·사진 폴더 경로를 정한다
  - Analyzer       : 영상 하나를 한 프레임씩 분석한다 (step). PyQt 화면이 타이머로 부른다.
  - run_analysis   : 화면 없이 처음부터 끝까지 분석한다 (--headless, 점검용).

기존 프로젝트(miniproject2)의 conveyor_inspector.py 의 main() 반복문 몸통을 그대로 Analyzer.step() 으로 옮겼다.
그래서 '기본 영상 분석', '다른 영상 분석', '무작위 영상 분석', 실행 인자(--video) 모두 같은 처리 과정을 탄다
(추가 요구사항: "영상만 다르고 프로세스는 동일").
기존에서 달라진 점은 다음뿐이다.
  1) 부품을 기록할 때마다 그 프레임을 PNG 로 저장 (snapshot.py)                 — 추가 요구사항 출력 1
  2) 반복문을 step() 으로 나눔: OpenCV 창 대신 PyQt 창이 영상 FPS 에 맞춰 부른다   — 분석 화면을 GUI 안에 넣기 위해
  3) 결과를 print 대신 AnalysisResult 로 돌려줌                                  — 결과 화면에 넘기기 위해
  4) [추가 요구사항 3] 영상 파일 대신 source(무작위 영상)를 넣을 수 있다. 처리 순서는 그대로다.
  5) 분석이 끝나면 요약(run_info.json)을 CSV 옆에 남긴다 — 결과 화면이 '중간에 종료' 등을 보여 준다.
  6) 기록을 마친 부품을 new_records 로 알려 준다 — 분석 도중 부품 하나가 끝날 때마다 바로 표·그래프에 띄우기 위해.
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
    """분석 한 번의 결과 요약. 결과 화면(GUI)은 이것을 받아 CSV 와 사진을 읽는다.
    - @dataclass: dataclasses 모듈의 dataclass 클래스를 상속"""
    video_path: str
    csv_path: str
    frames_dir: str
    total: int
    ok: int
    ng: int
    last_frame: int
    stopped_by_user: bool      # q 또는 '분석 끝내기'로 중간에 끝냈는가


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


RUN_INFO = "run_info.json" # 실행 결과를 json 파일로 기록


def write_run_info(result, extra=None):
    """결과 요약을 CSV 와 같은 폴더의 run_info.json 으로 남긴다 (결과 화면에서 '중간에 종료' 등을 보여 주려고).
    - 결과 요약 json 열 구성
        - 영상 경로
        - csv 경로
        - 프레임 경로
        - 결과의 통과, 탈락, 마지막 프레임, 사용자가 영상을 멈췄는지의 여부"""
    info = dict(
        video_path=result.video_path, 
        csv_path=os.path.basename(result.csv_path),
        frames_dir=os.path.relpath(result.frames_dir, os.path.dirname(os.path.abspath(result.csv_path))),
        total=result.total, ok=result.ok, ng=result.ng, last_frame=result.last_frame,
        stopped_by_user=result.stopped_by_user
    )

    # 다른 정보(무작위 영상을 생성했는지, 어느 프레임에서 저장했는지 등)
    if extra:
        info.update(extra)
    path = os.path.join(os.path.dirname(os.path.abspath(result.csv_path)), RUN_INFO)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
    return path


class Analyzer:
    """
    영상 하나를 '한 프레임씩' 분석하는 객체.
    기존 메인 반복문의 몸통(읽기 → 처리 → 기록(CSV+PNG) → 그리기)을 step() 하나로 옮겼다.
      - 화면 없는 분석(run_analysis)은 step() 을 끝까지 반복해서 부른다.
      - PyQt 화면은 타이머로 영상 FPS 에 맞춰 step() 을 부르고, 돌려받은 화면 이미지를 창 안에 보여 준다.
    어느 쪽이든 처리 과정은 같다.

      source      : 영상 파일 대신 쓸 프레임 공급자 (read/get/release 가 있는 객체, 예: RandomConveyor)
      controller  : on_frame(frame, frame_idx) 가 있으면 원본 프레임을 읽은 직후 부른다 (무작위 영상 저장용)
      always_view : True 면 매 프레임 화면 이미지를 만든다 (화면에 보여 줄 때). False 면 기록할 때만.
      save_video  : 결과 화면을 mp4 로 저장할 경로 (선택)
    """

    def __init__(self, video_path, csv_path, frames_dir, 
                 source=None, controller=None, always_view=True,
                 save_video=None, verbose=False
    ):
        self.cfg = cfg = Config() # 설정
        self.video_path, self.csv_path, self.frames_dir = video_path, csv_path, frames_dir # 저장 경로

        self.cap = source if source is not None else cv2.VideoCapture(video_path)   # 분석 비디오 연결
        if not self.cap.isOpened():                                                 # 비디오 못 열면 종료
            raise FileNotFoundError(f"영상을 열 수 없습니다: {video_path}")

        # 영상 프레임 가져오기
        fps = self.cap.get(cv2.CAP_PROP_FPS) or 60.0
        if fps <= 1 or fps > 1000:
            fps = 60.0
        self.fps = fps
        self.frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)          # 0 이면 끝을 모름(무작위 영상)
        os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
        _prepare_frames_dir(frames_dir)                                               # 이전 사진 지우기

        self.belt_loc = BeltLocator(cfg)          # 벨트 찾기
        self.marker = MarkerCalibrator(cfg)       # 기준 원으로 px→mm
        self.seg = PartSegmenter(cfg)             # 부품 검출
        self.counter = CrossingCounter(cfg)       # 추적·기준선 통과 계수
        self.logger = CsvLogger(csv_path)         # CSV 기록
        self.renderer = Renderer(cfg)             # 결과 화면 그리기
        self.stats = {k: 0 for k in ("TOTAL", "OK", "NG", "DISC", "WASHER", "BLOCK", "ROD",
                                     "NG_DISC", "NG_WASHER", "NG_BLOCK", "NG_ROD")}
        self.recent = deque(maxlen=8)             # 최근 기록 (화면 아래 띠)
        self.ctl = controller
        self.always_view = always_view
        self.save_video, self.writer = save_video, None
        self.verbose = verbose
        self.frame_idx = -1
        self.done = False                         # 영상이 끝났는가
        self.new_records = []                     # 바로 전 step() 에서 기록을 마친 부품들 (CSV 한 줄과 같은 dict 목록)
        self.result = None

    def step(self):
        """
        한 프레임 처리. 반환: 화면 이미지(BGR, 영상 + 오른쪽 패널 + 아래 띠) 또는 None.
        영상이 끝나면 self.done = True 가 되고 None 을 돌려준다.
        이번 프레임에 기록(CSV 한 줄 + PNG 저장)을 마친 부품은 self.new_records 에 담긴다
        → 분석 화면이 그 자리에서 바로 표·그래프에 더한다 (부품 하나 분석이 끝날 때마다 바로 시각화).
        """
        # 영상 끝나면 None 반환
        if self.done:
            return None

        # 영상 불러들이기
        ok, frame = self.cap.read()
        if not ok:
            self.done = True                      # 영상 끝
            return None
        self.frame_idx += 1                       # 첫 프레임 = 0
        self.new_records = []                     # 이번 프레임에 기록(CSV 한 줄 + PNG)을 마친 부품들
        frame_idx, fps, cfg = self.frame_idx, self.fps, self.cfg # 프레임 인덱스, 프레임, 설정

        # 컨트롤러가 존재(무작위 영상일 경우)하면 프레임 기록
        if self.ctl is not None and hasattr(self.ctl, "on_frame"):
            self.ctl.on_frame(frame, frame_idx)
        t0 = time.perf_counter()
        # 흑백 영상이므로 1채널 밝기만 쓴다 (OpenCV 시작 교안 3, 색공간 교안 4: 모양·크기·개수는 흑백으로 충분)
        gray = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # 벨트 분석 -> 부품 검출
        self.belt_loc.update(gray)                                          # 벨트 위치 갱신
        belt = self.belt_loc.band(gray.shape[0])
        self.marker.update(gray, belt[0])   # 마커로 px→mm
        dets = self.seg.detect(gray, belt, self.marker.white_level, self.marker.mm_per_px)   # 부품 검출·측정
        crossed = self.counter.update(dets)                                 # 추적 → 기준선을 넘은 부품

        # 이번 프레임에 기록한 (track, 결과)
        recorded = []                                                
        for t in sorted(crossed, key=lambda t: t.cx, reverse=True):         # 같은 프레임이면 먼저 넘은(더 오른쪽) 순
            res = classify(t.samples, self.marker.mm_per_px, cfg) # 영상 분석
            # csv에 분석 결과 기록
            oid = self.logger.write(frame_idx, fps, res) 
            res.update(id=oid, frame=frame_idx, fps=fps)
            row = dict(zip(CsvLogger.HEADER, self.logger.last_row))      # CSV 에 쓴 한 줄 그대로 (실시간 결과 화면용)
            self.new_records.append(row)
            t.result = res
            self.recent.append(res) # 최근 프레임 목록에 res enque
            self.renderer.flash.append((frame_idx, t.cx, t.cy, oid)) # 분석 화면
            recorded.append((t, res)) # 결과(track, 결과)를 기록 리스트에 기록

            # 결과 기록(열 값 갱신) -> stats 딕셔너리에
            self.stats["TOTAL"] += 1
            self.stats[res["result"]] += 1
            self.stats[res["type"]] += 1
            if res["result"] == "NG":
                self.stats["NG_" + res["type"]] += 1

            # 출력 여부가 True면 결과를 콘솔에 출력
            if self.verbose:
                print(f"#{oid:3d} f{frame_idx:5d} {res['type']:6s} {res['length_mm']:5.1f} x "
                      f"{res['width_mm']:5.1f} {res['result']} {res['defect']}")
        proc_ms = (time.perf_counter() - t0) * 1000

        # 추적한 물품 테두리 표시
        if not (self.always_view or self.save_video or recorded):
            return None
        view = self.renderer.draw(frame, belt, self.marker, self.seg, self.counter, self.stats, frame_idx, fps,
                                  proc_ms, self.recent)
        # 분석 완료한 부품의 프레임을 PNG 로 저장 (영상 부분만, 그 부품에 노란 표시)
        h, w = frame.shape[:2]
        # recorded 리스트에 기록된 track과 결과를 png로 반환 -> 크기는 잘린 roi대로
        for t, res in recorded:
            save_snapshot(view[:h, :w], t.last_det, res, self.frames_dir)
        if self.save_video:
            if self.writer is None:
                self.writer = cv2.VideoWriter(self.save_video, cv2.VideoWriter_fourcc(*"mp4v"), fps,
                                              (view.shape[1], view.shape[0]))
            self.writer.write(view)
        return view

    def finish(self, stopped=False):
        """파일을 닫고 결과 요약을 만든다 (여러 번 불러도 한 번만 닫음). 반환: AnalysisResult"""
        # 결과가 없지 않으면 그 결과를 반환
        if self.result is not None:
            return self.result

        # 어떤 경우에도 로그 파일 닫기
        self.logger.close()  
        self.cap.release()
        if self.writer is not None:
            self.writer.release()

        # 반환 결과(AnalysisResult 데이터클래스 객체)를 result 생성자변수에 저장
        self.result = AnalysisResult(
            video_path=self.video_path, csv_path=self.csv_path,
            frames_dir=self.frames_dir, total=self.stats["TOTAL"], ok=self.stats["OK"],
            ng=self.stats["NG"], last_frame=self.frame_idx,
            stopped_by_user=bool(stopped and not self.done)
        )
        write_run_info(self.result)
        return self.result


def run_analysis(
        video_path, csv_path, frames_dir, 
        save_video=None, verbose=False, source=None, controller=None
):
    """화면 없이 영상 하나를 처음부터 끝까지 최대 속도로 분석한다 (--headless, 점검용)."""
    an = Analyzer(video_path, csv_path, frames_dir, source=source, controller=controller, always_view=False,
                  save_video=save_video, verbose=verbose)
    try:
        while not an.done:
            an.step()
    finally:
        result = an.finish()
    return result
