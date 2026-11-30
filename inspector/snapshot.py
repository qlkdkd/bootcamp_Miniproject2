# -*- coding: utf-8 -*-
"""
분석 완료 프레임 저장 모듈  [VIDEO 3, 4] [TRIG 3-5, 3-7] — 추가 요구사항(출력 1)
  - snapshot_path : 부품 번호로 PNG 파일 이름을 만든다 (obj_00001.png)
  - save_snapshot : 부품을 기록한 바로 그 프레임의 결과 화면에 그 부품을 노란 사각형으로 표시해 PNG 로 저장한다.
  - imwrite_unicode / imread_unicode : 한글이 들어간 경로에서도 읽고 쓰기

[교안 근거]
  - 「트리거와 캡처 타이밍」 3-5 "판정에 쓴 프레임은 저장해 두면 나중에 원인 분석에 쓸 수 있다",
    3-7 문제 2 "제품 번호를 다섯 자리로 맞춘 파일 이름(ng_00002.png)" → obj_00001.png 형식.
    다섯 자리로 맞추면 파일 탐색기에서 이름순 정렬이 곧 기록 순서가 된다.
  - 「동영상·웹캠 입출력과 화면 표시」 4-5 "판정은 원본으로, 그리기는 복사본에" → 그린 화면의 복사본에 표시를 더한다.
  - Windows 의 cv2.imwrite 는 한글 경로에 저장하지 못하고 False 만 돌려준다(직접 확인함).
    그래서 cv2.imencode 로 PNG 바이트를 만든 뒤 numpy 로 파일에 쓴다.
"""

import os

import cv2
import numpy as np

YELLOW = (0, 230, 230)
GREEN, RED = (0, 220, 0), (0, 0, 255)


def snapshot_path(frames_dir, object_id):
    """object_id 에 해당하는 PNG 경로. 결과 화면도 같은 규칙으로 사진을 찾는다."""
    return os.path.join(frames_dir, f"obj_{object_id:05d}.png")


def imwrite_unicode(path, img):
    """한글 경로에서도 동작하는 PNG 저장. 성공하면 True."""
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        return False
    buf.tofile(path)
    return True


def imread_unicode(path):
    """한글 경로에서도 동작하는 이미지 읽기. 실패하면 None."""
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def save_snapshot(view, det, res, frames_dir):
    """
    결과 화면(영상 부분, 이미 윤곽·종류·치수가 그려진 복사본)에
      - 기록한 부품 둘레에 노란 사각형
      - 맨 위에 CSV 한 줄과 같은 내용의 띠
    를 더 그려 PNG 로 저장하고, 저장한 경로를 돌려준다.
    """
    img = view.copy()
    x, y, w, h = cv2.boundingRect(det.contour)
    pad = 6
    cv2.rectangle(img, (x - pad, y - pad), (x + w + pad, y + h + pad), YELLOW, 2)
    col = GREEN if res["result"] == "OK" else RED
    text = (f"#{res['id']}  frame {res['frame']}  t={res['frame'] / res['fps']:.2f}s  {res['type']}  "
            f"{res['length_mm']:.1f} x {res['width_mm']:.1f} mm  {res['result']} {res['defect']}")
    cv2.rectangle(img, (0, 0), (img.shape[1], 22), (20, 20, 20), -1)
    cv2.putText(img, text, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.47, col, 1, cv2.LINE_AA)
    path = snapshot_path(frames_dir, res["id"])
    imwrite_unicode(path, img)
    return path
