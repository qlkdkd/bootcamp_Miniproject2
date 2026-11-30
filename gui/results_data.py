# -*- coding: utf-8 -*-
"""
결과 데이터 모듈 : 결과 화면이 쓰는 데이터 준비.
  - load_records    : 분석이 만든 CSV 를 읽어 행 목록으로 만든다 (CSV 가 유일한 원본)
  - filter_records  : 선택한 종류(type)·결함(defect) 조건에 맞는 행만 남긴다
  - count_matrix    : 종류 × 결함 개수표 (막대그래프용)
"""

import csv

from .theme import ALL, DEFECT_ORDER, TYPE_ORDER


def load_records(csv_path):
    """CSV(문제지 형식)를 읽어 dict 목록으로 돌려준다. 숫자 열은 숫자로 바꾼다."""
    rows = []
    with open(csv_path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.append({
                "object_id": int(r["object_id"]),
                "frame": int(r["frame"]),
                "time_s": r["time_s"],              # CSV 에 쓴 글자 그대로 보여 준다
                "type": r["type"],
                "length_mm": r["length_mm"],
                "width_mm": r["width_mm"],
                "result": r["result"],
                "defect": r["defect"],
            })
    return rows


def filter_records(rows, type_sel=ALL, defect_sel=ALL):
    """종류·결함 조건으로 거른다. '전체'는 조건 없음."""
    return [r for r in rows
            if (type_sel == ALL or r["type"] == type_sel)
            and (defect_sel == ALL or r["defect"] == defect_sel)]


def count_matrix(rows):
    """{종류: {결함: 개수}} 를 만든다. 없는 칸은 0."""
    m = {t: {d: 0 for d in DEFECT_ORDER} for t in TYPE_ORDER}
    for r in rows:
        if r["type"] in m and r["defect"] in m[r["type"]]:
            m[r["type"]][r["defect"]] += 1
    return m
