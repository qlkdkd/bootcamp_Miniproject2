# -*- coding: utf-8 -*-
"""
컨베이어 실시간 검사·계수 프로그램 — Dash 판 (모듈 2 미니 프로젝트 + 추가 요구사항 1~3)

[실행]
    python main.py                                    # Dash 화면(브라우저): '기본 영상' / '다른 영상' / '무작위 영상' 분석
    python main.py --video 다른영상.mp4                # 시작 화면 없이 바로 그 영상 분석 → 끝나면 Dash 결과 화면
    python main.py --random                           # 시작 화면 없이 바로 무작위 영상 분석 → 끝나면 Dash 결과 화면
    python main.py --video 다른영상.mp4 --headless     # 창 없이 CSV·PNG 만 (점검용)

[입력 방법이 여러 가지인 이유]
문제지 기능 요구사항 1: "영상 파일 경로는 코드를 고치지 않고 바꿀 수 있어야 한다 (실행 인자 또는 설정 파일)".
Dash 시작 화면의 '다른 영상 분석'도 코드를 고치지 않고 영상을 바꾸므로 요구사항의 목적에 맞는다.
괄호 안에 '실행 인자'가 예로 적혀 있으므로 --video 실행 인자도 그대로 남겼다.

[파일 구성]
    main.py          이 파일: 실행 인자 해석, Dash 화면 또는 바로 분석 시작
    inspector/       영상 처리 (기존 모듈 그대로) + pipeline.py(메인 루프) + snapshot.py(PNG 저장)
                     + random_video.py(무작위 영상 그리기) + random_session.py(트랙바·마우스·s 저장)
    gui/             Dash 화면 (시작 화면, 결과 화면: 표·사진·누적 막대그래프)
    results/<영상이름>/              영상 분석 결과 CSV 와 frames/obj_00001.png …
    results/_random_live/            무작위 영상 분석 결과 (마지막 실행)
    random_saves/무작위영상_{날짜}/   무작위 영상에서 s 로 저장한 영상(.mp4)·분석(.csv)·사진

사용 라이브러리: Python 표준 라이브러리 + OpenCV + NumPy + Dash(plotly) (딥러닝 사용 안 함)
"""

import argparse
import os
import sys
import threading
import webbrowser
from urllib.parse import urlencode

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_VIDEO = os.path.join(HERE, "conveyor_practice.mp4")    # '기본 영상 분석' 에 쓰는 영상
RESULTS_ROOT = os.path.join(HERE, "results")                   # 결과(CSV, PNG) 저장 위치
SAVE_ROOT = os.path.join(HERE, "random_saves")                 # 무작위 영상 's' 저장 위치

sys.path.insert(0, HERE)                                       # 다른 폴더에서 실행해도 패키지를 찾게

from inspector.pipeline import output_paths, run_analysis    # noqa: E402
from inspector.random_session import run_random               # noqa: E402


def parse_args():
    """실행 인자. 아무것도 안 주면 Dash 시작 화면이 뜬다."""
    ap = argparse.ArgumentParser(description="Conveyor real-time inspection & counting (Dash)")
    ap.add_argument("--video", default=None, help="이 영상을 시작 화면 없이 바로 분석")
    ap.add_argument("--random", action="store_true", help="무작위 영상을 시작 화면 없이 바로 분석")
    ap.add_argument("--out", default=None, help="CSV 저장 경로 (사진은 같은 폴더의 frames/). 기본: results/<영상이름>/")
    ap.add_argument("--headless", action="store_true", help="화면 없이 최대 속도로 처리 (점검용)")
    ap.add_argument("--max-frames", type=int, default=None, help="--random 에서 만들 프레임 수 (점검용, 기본 무한)")
    ap.add_argument("--seed", type=int, default=None, help="--random 의 난수 씨앗 (같은 영상 다시 만들기)")
    ap.add_argument("--no-sync", action="store_true", help="영상 FPS 에 맞춰 기다리지 않고 최대 속도로 재생")
    ap.add_argument("--save-video", default=None, help="분석 화면을 mp4 로 저장할 경로 (선택)")
    ap.add_argument("--no-results", action="store_true", help="분석이 끝나도 결과 화면을 띄우지 않음 (Dash 가 쓰는 옵션)")
    ap.add_argument("--port", type=int, default=8050, help="Dash 화면 포트 (기본 8050)")
    ap.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않음")
    return ap.parse_args()


def enable_dpi_awareness():
    """Windows 화면 배율(125%, 150%)에서 OpenCV 창 좌표(마우스 클릭)가 영상 픽셀과 어긋나지 않게 한다."""
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def serve(args, path="/"):
    """Dash 서버를 켜고 브라우저로 path 를 연다. 터미널에서 Ctrl+C 로 끈다."""
    from gui.app import create_app
    app = create_app(HERE, DEFAULT_VIDEO, RESULTS_ROOT, SAVE_ROOT, os.path.abspath(__file__), no_sync=args.no_sync)
    url = f"http://127.0.0.1:{args.port}{path}"
    print(f"Dash 화면: {url}   (끄려면 Ctrl+C)", flush=True)
    if not args.no_browser:
        threading.Timer(1.2, webbrowser.open, args=(url,)).start()
    app.run(host="127.0.0.1", port=args.port, debug=False)


def main():
    args = parse_args()
    enable_dpi_awareness()

    if args.video or args.random:                             # 실행 인자로 바로 분석
        if args.random:
            result, ctl = run_random(RESULTS_ROOT, SAVE_ROOT, show=not args.headless, sync=not args.no_sync,
                                     seed=args.seed, max_frames=args.max_frames, verbose=args.headless)
            for d in ctl.saves:
                print(f"saved: {d}")
        else:
            if args.out:
                csv_path = args.out
                frames_dir = os.path.join(os.path.dirname(os.path.abspath(args.out)), "frames")
            else:
                csv_path, frames_dir = output_paths(args.video, RESULTS_ROOT)
            result = run_analysis(args.video, csv_path, frames_dir, show=not args.headless,
                                  sync=not args.no_sync, save_video=args.save_video, verbose=args.headless)
        print(f"done: {result.total} parts (OK {result.ok}, NG {result.ng}) -> {result.csv_path}", flush=True)
        if args.headless or args.no_results:
            return
        from gui.runs import run_id_for_csv
        serve(args, "/results?" + urlencode({"run": run_id_for_csv(HERE, result.csv_path)}))
        return

    serve(args)                                                # 시작 화면 (Dash)


if __name__ == "__main__":
    main()
