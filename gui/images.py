# -*- coding: utf-8 -*-
"""
사진 변환 모듈 : 저장한 PNG 를 tkinter 화면에 띄울 수 있게 바꾼다.
tkinter 의 PhotoImage 는 PNG 를 직접 읽을 수 있지만 크기 조절이 정수 배율뿐이라,
OpenCV 로 원하는 크기로 줄인 뒤(INTER_AREA: 줄일 때 계단이 덜 생김) PNG 바이트로 넘긴다.
(PIL 같은 추가 라이브러리 없이 문제지의 허용 라이브러리 안에서 해결)
"""

import base64

import cv2
import tkinter as tk

from inspector.snapshot import imread_unicode


def load_photo(path, max_w=None, max_h=None):
    """PNG 파일을 읽어 (가로·세로 비율을 지키며) max_w × max_h 안에 들어가게 줄인 PhotoImage. 실패하면 None."""
    img = imread_unicode(path)
    if img is None:
        return None
    h, w = img.shape[:2]
    scale = 1.0
    if max_w:
        scale = min(scale, max_w / w)
    if max_h:
        scale = min(scale, max_h / h)
    if scale < 1.0:
        img = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        return None
    return tk.PhotoImage(data=base64.b64encode(buf.tobytes()))
