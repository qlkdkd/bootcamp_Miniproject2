# -*- coding: utf-8 -*-
"""
사진 변환 모듈 : OpenCV 이미지(numpy BGR) 와 PNG 파일을 PyQt 화면에 띄울 수 있게 바꾼다.
  - bgr_to_pixmap : 분석 화면 한 장(numpy) → QPixmap (분석 화면에 매 프레임 띄움)
  - load_pixmap   : 저장한 PNG → (원하는 크기로 줄인) QPixmap. 한글 경로도 된다.
"""

import cv2
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPixmap

from inspector.snapshot import imread_unicode


def bgr_to_pixmap(img):
    """numpy BGR(또는 흑백) 이미지 → QPixmap. QImage 가 numpy 메모리를 빌려 쓰므로 바로 QPixmap 으로 복사한다."""
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    h, w = img.shape[:2]
    if not img.flags["C_CONTIGUOUS"]:
        img = img.copy()
    qimg = QImage(img.data, w, h, img.strides[0], QImage.Format_BGR888)
    return QPixmap.fromImage(qimg.copy())


def load_pixmap(path, max_w=None, max_h=None):
    """PNG 파일을 읽어 (가로·세로 비율을 지키며) max_w × max_h 안에 들어가게 줄인 QPixmap. 실패하면 None."""
    img = imread_unicode(path)
    if img is None:
        return None
    pm = bgr_to_pixmap(img)
    if max_w or max_h:
        pm = pm.scaled(max_w or pm.width(), max_h or pm.height(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return pm
