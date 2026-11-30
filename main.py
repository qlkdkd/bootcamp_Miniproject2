# -*- coding: utf-8 -*-
"""
컨베이어 실시간 검사·계수 프로그램 — GUI 판 (모듈 2 미니 프로젝트 + 추가 요구사항)

[실행]
    python main.py                                   # 시작 화면(GUI): '기본 영상 분석' / '다른 영상 분석'
    python main.py --video 다른영상.mp4               # GUI 없이 바로 그 영상 분석 → 끝나면 결과 화면
    python main.py --video 다른영상.mp4 --headless    # 화면 없이 CSV·PNG 만 (점검용)

[입력 방법이 두 가지인 이유]
문제지 기능 요구사항 1: "영상 파일 경로는 코드를 고치지 않고 바꿀 수 있어야 한다 (실행 인자 또는 설정 파일)".
GUI 의 '다른 영상 분석'도 코드를 고치지 않고 영상을 바꾸므로 요구사항의 목적에 맞는다.
다만 괄호 안에 '실행 인자'가 예로 적혀 있으므로, 어떻게 해석해도 맞도록 --video 실행 인자도 그대로 남겼다.

[파일 구성]
    main.py          이 파일: 실행 인자 해석, GUI 또는 바로 분석 시작
    inspector/       영상 처리 (기존 프로젝트 모듈 그대로) + pipeline.py(메인 루프 함수) + snapshot.py(PNG 저장)
    gui/             시작 화면, 결과 화면(표·사진·누적 막대그래프)
    results/<영상이름>/  분석 결과 CSV 와 frames/obj_00001.png …

사용 라이브러리: Python 표준 라이브러리(tkinter 포함) + OpenCV + NumPy (딥러닝 사용 안 함)
"""

import argparse
import os
import sys
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_VIDEO = os.path.join(HERE, "conveyor_practice.mp4")    # '기본 영상 분석' 에 쓰는 영상
RESULTS_ROOT = os.path.join(HERE, "results")                   # 결과(CSV, PNG) 저장 위치

sys.path.insert(0, HERE)                                       # 다른 폴더에서 실행해도 패키지를 찾게

from gui.start_window import StartWindow, show_results   # noqa: E402
from gui.theme import fonts                             # noqa: E402
from inspector.pipeline import output_paths, run_analysis  # noqa: E402


def parse_args():
    """실행 인자. 아무것도 안 주면 시작 화면(GUI)이 뜬다."""
    ap = argparse.ArgumentParser(description="Conveyor real-time inspection & counting (GUI)")
    ap.add_argument("--video", default=None, help="이 영상을 GUI 시작 화면 없이 바로 분석")
    ap.add_argument("--out", default=None, help="CSV 저장 경로 (사진은 같은 폴더의 frames/). 기본: results/<영상이름>/")
    ap.add_argument("--headless", action="store_true", help="화면 없이 최대 속도로 처리 (점검용, --video 와 같이)")
    ap.add_argument("--no-sync", action="store_true", help="영상 FPS 에 맞춰 기다리지 않고 최대 속도로 재생")
    ap.add_argument("--save-video", default=None, help="분석 화면을 mp4 로 저장할 경로 (선택)")
    return ap.parse_args()


def enable_dpi_awareness():
    """Windows 화면 배율(125%, 150%)에서 tkinter 글자가 흐리게 보이지 않게 한다."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def main():
    args = parse_args()
    enable_dpi_awareness()

    if args.video:                                             # 실행 인자로 바로 분석 (기존 방식)
        if args.out:
            csv_path = args.out
            frames_dir = os.path.join(os.path.dirname(os.path.abspath(args.out)), "frames")
        else:
            csv_path, frames_dir = output_paths(args.video, RESULTS_ROOT)
        result = run_analysis(args.video, csv_path, frames_dir, show=not args.headless,
                              sync=not args.no_sync, save_video=args.save_video, verbose=args.headless)
        print(f"done: {result.total} parts (OK {result.ok}, NG {result.ng}) -> {result.csv_path}")
        if args.headless:
            return
        root = tk.Tk()
        root.withdraw()                                        # 결과 화면만 띄우고, 닫으면 끝
        show_results(root, result, fonts(), on_close=root.destroy)
        root.mainloop()
        return

    root = tk.Tk()                                             # 시작 화면 (추가 요구사항: 입력)
    StartWindow(root, DEFAULT_VIDEO, RESULTS_ROOT, sync=not args.no_sync)
    root.mainloop()


if __name__ == "__main__":
    main()
