# -*- coding: utf-8 -*-
"""
컨베이어 실시간 검사·계수 프로그램 — PyQt 실시간 시각화 판 (모듈 2 미니 프로젝트 + 추가 요구사항 1~3)

[실행]
    python main.py                                    # 프로그램 창: '기본 영상' / '다른 영상' / '무작위 영상' 분석
    python main.py --video 다른영상.mp4                # 시작 화면 없이 바로 그 영상 분석 (표·그래프 실시간)
    python main.py --random                           # 시작 화면 없이 바로 무작위 영상 분석
    python main.py --video 다른영상.mp4 --headless     # 창 없이 CSV·PNG 만 (점검용)

[입력 방법이 여러 가지인 이유]
문제지 기능 요구사항 1: "영상 파일 경로는 코드를 고치지 않고 바꿀 수 있어야 한다 (실행 인자 또는 설정 파일)".
시작 화면의 '다른 영상 분석'도 코드를 고치지 않고 영상을 바꾸므로 요구사항의 목적에 맞는다.
괄호 안에 '실행 인자'가 예로 적혀 있으므로 --video 실행 인자도 그대로 남겼다.

[파일 구성]
    main.py          이 파일: 실행 인자 해석, 프로그램 창(PyQt) 또는 바로 분석 시작
    inspector/       영상 처리 (기존 모듈 그대로) + pipeline.py(Analyzer: 한 프레임씩 분석) + snapshot.py(PNG 저장)
                     + random_video.py(무작위 영상 그리기) + random_session.py(저장)
    gui/             PyQt 화면 (시작 화면, 분석 화면: 영상 + 부품마다 바로 늘어나는 표·사진·누적 막대그래프, 지난 결과 화면)
    results/<영상이름>/              영상 분석 결과 CSV 와 frames/obj_00001.png …
    results/_random_live/            무작위 영상 분석 결과 (마지막 실행)
    random_saves/무작위영상_{날짜}/   무작위 영상에서 s 로 저장한 영상(.mp4)·분석(.csv)·사진

사용 라이브러리: Python 표준 라이브러리 + OpenCV + NumPy + PyQt5 (딥러닝 사용 안 함)
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_VIDEO = os.path.join(HERE, "conveyor_practice.mp4")    # '기본 영상 분석' 에 쓰는 영상
RESULTS_ROOT = os.path.join(HERE, "results")                   # 결과(CSV, PNG) 저장 위치
SAVE_ROOT = os.path.join(HERE, "random_saves")                 # 무작위 영상 's' 저장 위치

sys.path.insert(0, HERE)                                       # 다른 폴더에서 실행해도 패키지를 찾게

from inspector.pipeline import output_paths, run_analysis    # noqa: E402
from inspector.random_session import run_random               # noqa: E402


def parse_args():
    """실행 인자. 아무것도 안 주면 시작 화면이 뜬다."""
    ap = argparse.ArgumentParser(description="Conveyor real-time inspection & counting (PyQt)")
    ap.add_argument("--video", default=None, help="이 영상을 시작 화면 없이 바로 분석")
    ap.add_argument("--random", action="store_true", help="무작위 영상을 시작 화면 없이 바로 분석")
    ap.add_argument("--out", default=None, help="CSV 저장 경로 (사진은 같은 폴더의 frames/). 기본: results/<영상이름>/")
    ap.add_argument("--headless", action="store_true", help="창 없이 최대 속도로 처리 (점검용)")
    ap.add_argument("--max-frames", type=int, default=None, help="--random --headless 에서 만들 프레임 수 (기본 3600)")
    ap.add_argument("--seed", type=int, default=None, help="--random 의 난수 씨앗 (같은 영상 다시 만들기)")
    ap.add_argument("--no-sync", action="store_true", help="영상 FPS 에 맞춰 기다리지 않고 최대 속도로 재생")
    ap.add_argument("--save-video", default=None, help="분석 화면을 mp4 로 저장할 경로 (선택)")
    return ap.parse_args()


def headless(args):
    """창 없이 분석만 (점검용)."""
    if args.random:
        result, _ = run_random(RESULTS_ROOT, SAVE_ROOT, seed=args.seed, max_frames=args.max_frames or 3600,
                               verbose=True)
    else:
        csv_path, frames_dir = out_paths(args)
        result = run_analysis(args.video, csv_path, frames_dir, save_video=args.save_video, verbose=True)
    print(f"done: {result.total} parts (OK {result.ok}, NG {result.ng}) -> {result.csv_path}")


def out_paths(args):
    if args.out:
        return args.out, os.path.join(os.path.dirname(os.path.abspath(args.out)), "frames")
    return output_paths(args.video, RESULTS_ROOT)


def main():
    args = parse_args()
    if args.headless:
        if not (args.video or args.random):
            sys.exit("--headless 는 --video 또는 --random 과 같이 씁니다.")
        headless(args)
        return

    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtWidgets import QApplication
    from gui.main_window import MainWindow # 메인화면 불러오기

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)   # Windows 화면 배율(125%, 150%)에서 흐리지 않게
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    win = MainWindow(HERE, DEFAULT_VIDEO, RESULTS_ROOT, SAVE_ROOT, sync=not args.no_sync, seed=args.seed,
                     save_video=args.save_video)
    win.show()
    if args.video:                                             # 실행 인자로 바로 분석
        csv_path, frames_dir = out_paths(args)
        QTimer.singleShot(0, lambda: win.analyze_video(args.video, csv_path, frames_dir))
    elif args.random:
        QTimer.singleShot(0, win.analyze_random)
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
