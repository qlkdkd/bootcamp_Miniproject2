# -*- coding: utf-8 -*-
"""
무작위 영상 모듈 — 추가 요구사항 3 (무작위 영상 분석)
  - RandomConveyor : OpenCV 그리기 함수로 연습 영상과 같은 모양의 컨베이어 영상을 한 프레임씩 만든다.
                     cv2.VideoCapture 처럼 read() / get() / release() 를 갖고 있어서
                     분석 파이프라인(pipeline.run_analysis)이 영상 파일과 똑같이 다룬다.

[화면 구성] 연습 영상(conveyor_practice.mp4, 640×400)을 보고 같은 배치로 그렸다.
  - 바탕(회색) / 벨트(가운데 어두운 가로 띠) / 벨트 위·아래 밝은 레일
  - 오른쪽 위 지름 20mm 흰 기준 마커 (위쪽이 살짝 잘림)
  - 벨트 아래쪽 바깥에 막대 모양 물체 (벨트 밖 물체는 세면 안 됨 — 요구사항 5)
  - 벨트 위를 왼쪽 → 오른쪽으로 흐르는 부품 DISC / WASHER / BLOCK / ROD 와 불량품
    (BROKEN, NO_HOLE, OVERSIZE), 벨트 위 작은 부스러기
  - 1mm = 4px (마커 지름 80px). 분석 쪽은 이 숫자를 모르고 마커에서 직접 잰다.

[조정 값] (분석 창의 트랙바가 이 속성을 바꾼다)
  - noise  : 가우시안 잡음의 표준편차 (0 = 잡음 없음)
  - blur   : 가우시안 블러 커널 반지름 k → 커널 크기 2k+1 (0 = 블러 없음)
  - speed  : 벨트 이동속도(px/프레임). 0(최저)이면 벨트가 멈춘다 — 부품·부스러기가 움직이지 않고 새 부품도 안 나옴
  - add_debris(x, y) : 그 자리에 부스러기를 추가 (영상 마우스 좌클릭)

정답(ground truth): 부품이 기준선(x=320)을 넘을 때 truth 목록에 (종류, 결함, 길이, 폭)을 쌓는다.
분석 결과와 비교하는 점검용이며, 분석 코드는 이 값을 읽지 않는다.
"""

import math
import random

import cv2
import numpy as np

W, H = 640, 400
PX_PER_MM = 4.0
FPS = 60.0

BELT_TOP, BELT_BOT = 90, 330          # 벨트(어두운 띠) y 범위
RAIL = 9                              # 레일(밝은 선) 두께
MARKER_C, MARKER_R = (590, 39), 40    # 기준 마커 중심·반지름(px) = 지름 20mm
LINE_X = 320                          # 검사 기준선 (Config.line_x 와 같은 자리)

BG_LEVEL, BELT_LEVEL, RAIL_LEVEL = 118, 42, 160
PART_LEVEL, MARKER_LEVEL, DEBRIS_LEVEL = 222, 228, 205

SS = 4                                # 부품을 4배 크게 그린 뒤 줄여서 가장자리를 부드럽게(안티에일리어싱)

# 종류별 (정상 비율, 불량 이름). 연습 영상의 비율과 비슷하게 불량은 약 20%
PART_TYPES = ["DISC", "WASHER", "BLOCK", "ROD"]
DEFECT_OF = {"DISC": "BROKEN", "WASHER": "NO_HOLE", "BLOCK": "BROKEN", "ROD": "OVERSIZE"}
DEFECT_PROB = 0.22


def _sprite(kind, defect, angle_deg, rng):
    """
    부품 하나를 그린 '투명도(alpha) 그림'을 만든다. 값 0~1, 크기는 부품을 감싸는 정사각형.
    돌아간 모양을 OpenCV 그리기 함수(circle, fillPoly)로 4배 크게 그린 뒤 INTER_AREA 로 줄인다.
    반환: (alpha, 길이mm, 폭mm)
    """
    mm = PX_PER_MM * SS
    jitter = lambda: rng.uniform(-0.3, 0.3)                       # 실제 부품처럼 규격 ±0.3mm
    if kind == "DISC":
        L = Wd = 25.0 + jitter()
    elif kind == "WASHER":
        L = Wd = 30.0 + jitter()
    elif kind == "BLOCK":
        L = Wd = 20.0 + jitter()
    else:
        L, Wd = (48.0 if defect == "OVERSIZE" else 40.0) + jitter(), 10.0 + jitter() * 0.5
    size = int(math.ceil(math.hypot(L, Wd) * mm)) + 8 * SS
    size += size % SS
    c = size / 2.0
    img = np.zeros((size, size), np.uint8)
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)

    def rot(px, py):                                              # 부품 중심 기준 회전 → 그림 좌표
        return c + px * ca - py * sa, c + px * sa + py * ca

    if kind in ("DISC", "WASHER"):
        r = L / 2 * mm
        cv2.circle(img, (int(c), int(c)), int(round(r)), 255, -1, cv2.LINE_AA)
        if kind == "WASHER" and defect != "NO_HOLE":
            cv2.circle(img, (int(c), int(c)), int(round(6.0 * mm)), 0, -1, cv2.LINE_AA)
    else:
        hl, hw = L / 2 * mm, Wd / 2 * mm
        pts = np.array([rot(-hl, -hw), rot(hl, -hw), rot(hl, hw), rot(-hl, hw)], np.float32)
        cv2.fillPoly(img, [np.round(pts).astype(np.int32)], 255, cv2.LINE_AA)

    if defect == "BROKEN":                                        # 가장자리 한 곳이 깨져 안쪽으로 파인 자국 (깊이 4.5~7mm)
        depth = rng.uniform(4.5, 7.0) * mm
        bite_r = rng.uniform(5.0, 7.0) * mm
        if kind == "BLOCK":                                       # 네모: 한 변의 가운데 쪽을 원 모양으로 떼어 냄
            side = rng.randrange(4)
            t = rng.uniform(-0.35, 0.35) * L * mm                 # 변 위의 위치
            hl = L / 2 * mm
            px, py = [(hl + bite_r - depth, t), (-hl - bite_r + depth, t),
                      (t, hl + bite_r - depth), (t, -hl - bite_r + depth)][side]
            bx, by = rot(px, py)
        else:                                                     # 원판: 가장자리 원 모양 자국
            r = L / 2 * mm
            ang = rng.uniform(0, 2 * math.pi)
            dist = r + bite_r - depth
            bx, by = c + dist * math.cos(ang), c + dist * math.sin(ang)
        cv2.circle(img, (int(bx), int(by)), int(bite_r), 0, -1, cv2.LINE_AA)

    small = cv2.resize(img, (size // SS, size // SS), interpolation=cv2.INTER_AREA)
    ys, xs = np.nonzero(small)
    small = small[ys.min():ys.max() + 1, xs.min():xs.max() + 1]   # 빈 테두리 잘라 내기
    return small.astype(np.float32) / 255.0, L, Wd


class RandomConveyor:
    """무작위 컨베이어 영상을 실시간으로 만드는 '가짜 카메라'. VideoCapture 와 같은 방식으로 쓴다."""

    def __init__(self, seed=None, noise=6, blur=1, speed=4.0, max_frames=None):
        self.rng = random.Random(seed)
        self.seed = seed
        self._rng_seeded = False
        self._noise = np.empty((H, W), np.float32)
        self.noise, self.blur, self.speed = noise, blur, speed
        self.max_frames = max_frames
        self.frame_idx = -1
        self.parts = []                 # dict(x, y, alpha, kind, defect, L, Wd, counted)
        self.debris = []                # dict(x, y, rx, ry, ang, on_belt)
        self.truth = []                 # 기준선을 넘은 순서대로 (종류, 결함, 길이mm, 폭mm) — 점검용
        self.next_gap = self.rng.uniform(40, 120)
        self.travel = 0.0               # 마지막 부품을 내보낸 뒤 벨트가 움직인 거리(px)
        self.bg = self._background()

    # -- VideoCapture 흉내 ----------------------------------------------------
    def isOpened(self):
        return True

    def get(self, prop):
        if prop == cv2.CAP_PROP_FPS:
            return FPS
        if prop == cv2.CAP_PROP_FRAME_WIDTH:
            return W
        if prop == cv2.CAP_PROP_FRAME_HEIGHT:
            return H
        return 0

    def release(self):
        pass

    def read(self):
        """다음 프레임 (BGR, 640×400). max_frames 를 넘으면 (False, None)."""
        if self.max_frames is not None and self.frame_idx + 1 >= self.max_frames:
            return False, None
        self.frame_idx += 1
        self._step()
        gray = self._render()
        return True, cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    # -- 사용자 조작 ------------------------------------------------------------
    def add_debris(self, x, y, size_px=None):
        """(x, y) 에 부스러기 하나 추가. 벨트 위면 벨트와 같이 흘러가고, 벨트 밖이면 그 자리에 남는다."""
        r = size_px if size_px is not None else self.rng.uniform(1.5, 4.0)
        self.debris.append(dict(x=float(x), y=float(y), rx=r, ry=r * self.rng.uniform(0.5, 1.0),
                                ang=self.rng.uniform(0, 180), on_belt=BELT_TOP <= y <= BELT_BOT))

    # -- 내부 ------------------------------------------------------------------
    def _background(self):
        """움직이지 않는 부분: 바탕, 레일, 벨트, 기준 마커, 벨트 밖 막대."""
        yy = np.linspace(-1, 1, H, dtype=np.float32)[:, None]
        xx = np.linspace(-1, 1, W, dtype=np.float32)[None, :]
        img = BG_LEVEL + 8 * xx - 4 * yy * yy + np.zeros((H, W), np.float32)   # 조명이 살짝 고르지 않게
        img[BELT_TOP - RAIL:BELT_TOP, :] = RAIL_LEVEL
        img[BELT_BOT:BELT_BOT + RAIL, :] = RAIL_LEVEL
        img[BELT_TOP:BELT_BOT, :] = BELT_LEVEL + 3 * xx
        u8 = np.clip(img, 0, 255).astype(np.uint8)
        cv2.circle(u8, MARKER_C, MARKER_R, MARKER_LEVEL, -1, cv2.LINE_AA)
        cv2.line(u8, (95, 366), (245, 375), 196, 18, cv2.LINE_AA)                # 벨트 밖 물체
        cv2.circle(u8, (250, 375), 15, 200, -1, cv2.LINE_AA)
        return u8.astype(np.float32)

    def _spawn(self):
        kind = self.rng.choice(PART_TYPES)
        defect = DEFECT_OF[kind] if self.rng.random() < DEFECT_PROB else "NONE"
        if kind == "ROD":
            angle = self.rng.uniform(-30, 30)
        elif kind == "BLOCK":
            angle = self.rng.uniform(0, 90)
        else:
            angle = 0.0
        alpha, L, Wd = _sprite(kind, defect, angle, self.rng)
        h, w = alpha.shape
        margin = 10
        y = self.rng.uniform(BELT_TOP + margin + h / 2, BELT_BOT - margin - h / 2)
        self.parts.append(dict(x=-w / 2.0, y=y, alpha=alpha, kind=kind, defect=defect, L=L, Wd=Wd, counted=False))
        self.travel = 0.0
        # 다음 부품까지 간격: 이번 부품 폭 + 25~110px. 가끔(8%) 바로 뒤에 붙여서 '맞닿은 부품'도 만든다
        self.next_gap = w + self.rng.uniform(25, 110) if self.rng.random() > 0.08 else w + self.rng.uniform(-3, 4)

    def _step(self):
        v = max(0.0, float(self.speed))
        if v <= 0:                                                 # 최저 속도 = 정지
            return
        for p in self.parts:
            p["x"] += v
            if not p["counted"] and p["x"] >= LINE_X:
                p["counted"] = True
                self.truth.append((p["kind"], p["defect"], round(p["L"], 1), round(p["Wd"], 1)))
        self.parts = [p for p in self.parts if p["x"] - p["alpha"].shape[1] / 2 < W + 5]
        for d in self.debris:
            if d["on_belt"]:
                d["x"] += v
        self.debris = [d for d in self.debris if d["x"] < W + 10]
        self.travel += v
        if self.travel >= self.next_gap:
            self._spawn()
        if self.rng.random() < 0.02 * v:                           # 벨트 위에 저절로 생기는 부스러기
            self.add_debris(-5, self.rng.uniform(BELT_TOP + 5, BELT_BOT - 5))

    def _render(self):
        img = self.bg.copy()
        for p in self.parts:                                       # 부품: 벨트 위에 알파 합성
            a = p["alpha"]
            h, w = a.shape
            x0, y0 = int(round(p["x"] - w / 2)), int(round(p["y"] - h / 2))
            sx0, sy0 = max(0, -x0), max(0, -y0)
            sx1, sy1 = min(w, W - x0), min(h, H - y0)
            if sx1 <= sx0 or sy1 <= sy0:
                continue
            sub = a[sy0:sy1, sx0:sx1]
            roi = img[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1]
            roi[:] = roi * (1 - sub) + PART_LEVEL * sub
        for d in self.debris:                                      # 부스러기: 작은 타원
            cv2.ellipse(img, (int(d["x"]), int(d["y"])), (max(1, int(d["rx"])), max(1, int(d["ry"]))),
                        d["ang"], 0, 360, DEBRIS_LEVEL, -1, cv2.LINE_AA)
        k = int(self.blur)
        if k > 0:
            img = cv2.GaussianBlur(img, (2 * k + 1, 2 * k + 1), 0)
        if self.noise > 0:                                         # 가우시안 잡음 (cv2.randn 이 numpy 보다 몇 배 빠름)
            if not self._rng_seeded:                               # OpenCV 난수는 스레드마다 따로라서 그리는 스레드에서 씨앗을 준다
                if self.seed is not None:
                    cv2.setRNGSeed(int(self.seed))
                self._rng_seeded = True
            cv2.randn(self._noise, 0.0, float(self.noise))
            cv2.add(img, self._noise, dst=img)
        return cv2.convertScaleAbs(np.clip(img, 0, 255))
