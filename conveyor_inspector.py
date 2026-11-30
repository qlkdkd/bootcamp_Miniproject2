# -*- coding: utf-8 -*-
"""
컨베이어 실시간 검사·계수 프로그램 (모듈 2 미니 프로젝트)

[이 파일이 하는 일]
컨베이어 벨트를 위에서 찍은 영상을 한 프레임씩 읽으면서(실시간),
  1) 벨트 영역과 기준 마커(지름 20mm 흰 원)를 찾고
  2) 벨트 위 밝은 부품만 이진화로 분리하고
  3) 맞닿은 부품은 거리 변환 + watershed 로 나누고
  4) 부품마다 추적(track)해서 중심이 x=320 기준선을 왼쪽→오른쪽으로 지나는 순간 한 번만 기록하고
  5) 모양 지표로 종류(DISC/WASHER/BLOCK/ROD)와 불량(OK/NG)을 판정해
  6) 화면에 표시하고 CSV 로그에 한 줄씩 저장한다.

[화면에 보이는 강의교안 표시(태그)]
화면의 오른쪽 패널과 각 그림 요소 옆에 [교안 이름 절번호] 형태의 영문 태그를 붙였다.
(cv2.putText 는 한글을 못 그리므로 - 「동영상·웹캠 입출력과 화면 표시」 4-5 - 영문 태그로 표시한다.)
태그와 한글 교안 이름의 대응표는 LECTURES 딕셔너리와 README.md 에 있다.

[실행 예]
    python conveyor_inspector.py --video conveyor_practice.mp4 --out result_log.csv
    python conveyor_inspector.py --video other.mp4 --headless          # 화면 없이 CSV만 (점검용)

[파일 구성]
이 파일은 메인 루프만 담고, 기능은 inspector/ 패키지의 모듈로 나눴다 (inspector/__init__.py 참고).

사용 라이브러리: Python 표준 라이브러리 + OpenCV + NumPy (딥러닝 사용 안 함)
"""

import argparse
import os
import time
from collections import deque

import cv2

from inspector.belt import BeltLocator
from inspector.classifier import classify
from inspector.config import Config
from inspector.counter import CrossingCounter
from inspector.csv_logger import CsvLogger
from inspector.marker import MarkerCalibrator
from inspector.renderer import Renderer
from inspector.segmenter import PartSegmenter


# ---------------------------------------------------------------------------
# 메인 루프  [VIDEO 1, 2, 3, 5]  (기능은 inspector/ 패키지 모듈에 있음)
# ---------------------------------------------------------------------------
def parse_args():
    """영상 경로 등을 실행 인자로 받는다 → 코드를 고치지 않고 다른 영상을 넣을 수 있다 (요구사항 1)."""
    ap = argparse.ArgumentParser(description="Conveyor real-time inspection & counting")
    ap.add_argument("--video", default="conveyor_practice.mp4", help="입력 영상 파일 경로")
    ap.add_argument("--out", default=None, help="CSV 로그 경로 (기본: <영상이름>_log.csv)")
    ap.add_argument("--headless", action="store_true", help="화면 없이 최대 속도로 처리 (점검용)")
    ap.add_argument("--no-sync", action="store_true", help="영상 FPS에 맞춰 기다리지 않고 최대 속도로 재생")
    ap.add_argument("--save-video", default=None, help="결과 화면을 mp4로 저장할 경로 (선택)")
    return ap.parse_args()


def main():
    """프레임 반복 구조: 읽기 → 처리 → 기록 → 그리기 → 키 입력 (동영상 입출력 교안 1-1)."""
    args = parse_args()
    cfg = Config()
    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise SystemExit(f"영상을 열 수 없습니다: {args.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 60.0
    if fps <= 1 or fps > 1000:
        fps = 60.0
    out_path = args.out or os.path.splitext(os.path.basename(args.video))[0] + "_log.csv"

    belt_loc = BeltLocator(cfg)
    marker = MarkerCalibrator(cfg)
    seg = PartSegmenter(cfg)
    counter = CrossingCounter(cfg)
    logger = CsvLogger(out_path)
    renderer = Renderer(cfg)
    stats = {k: 0 for k in ("TOTAL", "OK", "NG", "DISC", "WASHER", "BLOCK", "ROD",
                            "NG_DISC", "NG_WASHER", "NG_BLOCK", "NG_ROD")}
    recent = deque(maxlen=8)
    writer = None
    win = "Conveyor Inspector (q: quit)"
    frame_idx = -1
    t_next = time.perf_counter()
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break                                                  # 영상 끝
            frame_idx += 1                                              # 첫 프레임 = 0
            t0 = time.perf_counter()
            # 흑백 영상이므로 1채널 밝기만 쓴다 (OpenCV 시작 교안 3, 색공간 교안 4: 모양·크기·개수는 흑백으로 충분)
            gray = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            belt_loc.update(gray)
            belt = belt_loc.band(gray.shape[0])
            marker.update(gray, belt[0])
            dets = seg.detect(gray, belt, marker.white_level, marker.mm_per_px)
            crossed = counter.update(dets)

            for t in sorted(crossed, key=lambda t: t.cx, reverse=True):   # 같은 프레임이면 먼저 넘은(더 오른쪽) 순
                res = classify(t.samples, marker.mm_per_px, cfg)
                oid = logger.write(frame_idx, fps, res)
                res.update(id=oid, frame=frame_idx, fps=fps)
                t.result = res
                recent.append(res)
                renderer.flash.append((frame_idx, t.cx, t.cy, oid))
                stats["TOTAL"] += 1
                stats[res["result"]] += 1
                stats[res["type"]] += 1
                if res["result"] == "NG":
                    stats["NG_" + res["type"]] += 1
                if args.headless:
                    m = res["metrics"]
                    print(f"#{oid:3d} f{frame_idx:5d} {res['type']:6s} {res['length_mm']:5.1f} x {res['width_mm']:5.1f} "
                          f"{res['result']} {res['defect']:8s} | asp={m['aspect']:.2f} hole={m['hole']:.0f} "
                          f"sol={m['solidity']:.3f} hull={m['hull_extent']:.3f} dep={m['depth']:.2f} n={m['n']}")
            proc_ms = (time.perf_counter() - t0) * 1000

            if args.headless and not args.save_video:
                continue
            view = renderer.draw(frame, belt, marker, seg, counter, stats, frame_idx, fps, proc_ms, recent)
            if args.save_video:
                if writer is None:
                    writer = cv2.VideoWriter(args.save_video, cv2.VideoWriter_fourcc(*"mp4v"), fps,
                                             (view.shape[1], view.shape[0]))
                writer.write(view)
            if args.headless:
                continue
            cv2.imshow(win, view)
            # 영상 FPS에 맞춰 재생 (처리 시간만큼 빼고 기다림, 동영상 입출력 교안 2)
            t_next += 1.0 / fps
            wait = 1 if args.no_sync else max(1, int((t_next - time.perf_counter()) * 1000))
            if wait == 1 and not args.no_sync:
                t_next = time.perf_counter()
            key = cv2.waitKey(wait) & 0xFF                               # & 0xFF : 동영상 입출력 교안 5-6
            if key == ord("q"):
                break
    finally:
        logger.close()                                                  # 어떤 경우에도 로그 파일 닫기
        cap.release()
        if writer is not None:
            writer.release()
        cv2.destroyAllWindows()
    print(f"done: {stats['TOTAL']} parts (OK {stats['OK']}, NG {stats['NG']}) -> {out_path}")


if __name__ == "__main__":
    main()
