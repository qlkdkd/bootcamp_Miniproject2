# -*- coding: utf-8 -*-
"""
CSV 로그 모듈  [VIDEO 3] — 요구사항 11, 12
  - CsvLogger : 부품을 기록할 때마다 문제지 형식대로 한 줄씩 쓰고 바로 flush 한다.
"""

import csv


class CsvLogger:
    """부품을 기록할 때마다 한 줄씩 쓰고 바로 flush 한다 → q 로 끝내거나 영상이 끝나도 빠짐없이 남는다."""

    HEADER = ["object_id", "frame", "time_s", "type", "length_mm", "width_mm", "result", "defect"]

    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8", newline="")
        self.w = csv.writer(self.f)
        self.w.writerow(self.HEADER)
        self.f.flush()
        self.count = 0

    def write(self, frame_idx, fps, res):
        self.count += 1
        self.w.writerow([self.count, frame_idx, f"{frame_idx / fps:.2f}", res["type"],
                         f"{res['length_mm']:.1f}", f"{res['width_mm']:.1f}", res["result"], res["defect"]])
        self.f.flush()
        return self.count

    def close(self):
        self.f.close()
