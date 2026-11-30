# -*- coding: utf-8 -*-
"""
분석 결과 목록 모듈 : 결과 화면에서 고를 수 있는 '분석 한 번(run)'들을 폴더에서 찾는다.

  results/<영상이름>/<영상이름>_log.csv + frames/      영상 파일 분석 ('기본 영상', '다른 영상', --video)
  results/_random_live/random_live_log.csv + frames/   무작위 영상 분석 (가장 최근 실행, 저장 전 결과)
  random_saves/무작위영상_{날짜}/무작위영상_{날짜}.csv  무작위 영상에서 's' 로 저장한 것 (영상 .mp4 같이 있음)

run 의 id 는 프로젝트 폴더 기준 상대 경로(폴더)이다. 예: "results/conveyor_practice".
"""

import glob
import json
import os
from dataclasses import dataclass

from inspector.pipeline import RUN_INFO

RESULT_DIRS = ("results", "random_saves")       # 결과 화면이 읽을 수 있는 폴더 (사진 주소도 이 안만 허용)


@dataclass
class Run:
    run_id: str            # 프로젝트 기준 상대 폴더 (/ 구분)
    label: str             # 화면에 보일 이름
    csv_path: str
    frames_dir: str
    info: dict             # run_info.json 내용 (없으면 빈 dict)
    mtime: float

    @property
    def video_path(self):
        v = self.info.get("video_path")
        if not v:
            return None
        p = v if os.path.isabs(v) else os.path.join(os.path.dirname(self.csv_path), v)
        return p


def _find_csv(folder):
    """폴더 안의 결과 CSV. *_log.csv 를 먼저, 없으면 아무 .csv."""
    logs = sorted(glob.glob(os.path.join(folder, "*_log.csv")))
    if logs:
        return logs[0]
    any_csv = sorted(glob.glob(os.path.join(folder, "*.csv")))
    return any_csv[0] if any_csv else None


def _load_info(folder):
    try:
        with open(os.path.join(folder, RUN_INFO), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def load_run(root, run_id):
    """run_id 하나를 읽는다. 없거나 허용 폴더 밖이면 None."""
    if not run_id:
        return None
    parts = run_id.replace("\\", "/").split("/")
    if parts[0] not in RESULT_DIRS or ".." in parts:
        return None
    folder = os.path.join(root, *parts)
    csv_path = _find_csv(folder) if os.path.isdir(folder) else None
    if csv_path is None:
        return None
    info = _load_info(folder)
    frames_dir = os.path.join(folder, info.get("frames_dir", "frames"))
    name = parts[-1]
    if parts[0] == "random_saves":
        label = f"[저장한 무작위 영상] {name}"
    elif name == "_random_live":
        label = "[무작위 영상] 마지막 실행 (저장 전)"
    else:
        label = f"[영상] {name}"
    return Run(run_id="/".join(parts), label=label, csv_path=csv_path, frames_dir=frames_dir, info=info,
               mtime=os.path.getmtime(csv_path))


def list_runs(root):
    """찾을 수 있는 모든 run 을 최근 것부터."""
    runs = []
    for top in RESULT_DIRS:
        for folder in sorted(glob.glob(os.path.join(root, top, "*"))):
            if os.path.isdir(folder):
                r = load_run(root, f"{top}/{os.path.basename(folder)}")
                if r is not None:
                    runs.append(r)
    runs.sort(key=lambda r: r.mtime, reverse=True)
    return runs


def run_id_for_csv(root, csv_path):
    """CSV 경로 → run_id (그 CSV 가 들어 있는 폴더)."""
    rel = os.path.relpath(os.path.dirname(os.path.abspath(csv_path)), root)
    return rel.replace("\\", "/")
