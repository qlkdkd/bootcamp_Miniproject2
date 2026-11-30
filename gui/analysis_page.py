# -*- coding: utf-8 -*-
"""
분석 화면 모듈 — 실시간 분석을 '같은 창 안에서' 보여 준다. 추가 요구사항 3(무작위 영상)의 조작도 여기서 받는다.
  - AnalysisWorker : 작업 스레드. 영상 FPS 에 맞춰 Analyzer.step() 을 반복해서 부르고, 화면 이미지를 넘긴다.
  - VideoView      : 분석 화면 이미지(영상 + 오른쪽 패널 + 아래 띠)를 창 크기에 맞춰 보여 주고,
                     마우스 좌클릭 위치를 '영상 픽셀 좌표'로 바꿔 알려 준다.
  - AnalysisPage   : 분석 화면. 무작위 영상이면 오른쪽에 트랙바(슬라이더) 세 개와 저장 버튼을 보여 준다.

[왜 작업 스레드인가]
  OpenCV 판은 while 반복문 + cv2.imshow + cv2.waitKey 로 재생했다 (동영상 입출력 교안 1-1, 2).
  PyQt 는 창을 그리고 버튼·마우스를 처리하는 '이벤트 반복문'이 메인 스레드에서 돌고 있어서, 거기서 while 을 돌리면
  창이 멈춘다. 그래서 같은 while 반복문(읽기 → 처리 → 기록 → 그리기 → FPS 맞춰 기다리기)을 작업 스레드에서 돌리고,
  메인 스레드는 받은 화면을 그리기만 한다. 처리(한 프레임 약 10ms)와 화면 그리기가 겹쳐서 60fps 를 따라간다.

[조작이 분석과 섞이지 않게]
  슬라이더·클릭·저장·끝내기는 작업 스레드에 '명령'으로 보내고(queue), 작업 스레드가 프레임과 프레임 사이에 처리한다.
  그래서 부품을 그리는 도중에 부스러기 목록이 바뀌거나, 영상을 쓰는 도중에 저장 파일을 닫는 일이 없다.

[조작]
  q 또는 '분석 끝내기'   : 그때까지의 결과로 끝내고 결과 화면으로
  s 또는 '저장'          : (무작위 영상) 지금까지의 영상·분석을 random_saves/무작위영상_{날짜}/ 에 저장
  영상 좌클릭            : (무작위 영상) 그 자리에 부스러기 추가
  Noise / Blur / Speed   : (무작위 영상) 노이즈, 블러, 벨트 이동속도 (Speed 0 = 정지)
"""

import os
import queue
import threading
import time
import traceback

import cv2
from PyQt5.QtCore import QPointF, QRectF, Qt, QThread, pyqtSignal
from PyQt5.QtGui import QImage, QPainter, QPixmap
from PyQt5.QtWidgets import (QGroupBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSizePolicy, QSlider,
                             QVBoxLayout, QWidget)

from inspector.random_session import TB_BLUR, TB_NOISE, TB_SPEED, finish_random
from inspector.random_video import H as RAND_H, W as RAND_W

KOREAN_Q, KOREAN_S = "ㅂ", "ㄴ"            # 한글 입력 상태에서 q, s 자리 글자


class AnalysisWorker(QThread):
    """
    작업 스레드: 분석 반복문.
      frame_ready      : 새 화면이 준비됨 (메인 스레드가 latest() 로 가져감. 밀리면 오래된 화면은 건너뜀)
      saved(str, int, int) : 저장한 폴더, 부품 수, 마지막 frame
      done(object)     : 끝남. AnalysisResult (실패면 Exception)
    """

    frame_ready = pyqtSignal()
    saved = pyqtSignal(str, int, int)
    done = pyqtSignal(object)

    def __init__(self, an, ctl=None, conv=None, sync=True):
        super().__init__()
        self.an, self.ctl, self.conv = an, ctl, conv
        self.sync = sync
        self.commands = queue.Queue()
        self._lock = threading.Lock()
        self._latest = None
        self._pending = False
        self._stop_user = None             # None = 계속, True/False = 끝내기 (사용자가 끝냈나)

    # -- 메인 스레드가 부르는 것 ---------------------------------------------------
    def send(self, name, *args):
        """명령 보내기: ('noise', v) ('blur', v) ('speed', v) ('debris', x, y) ('save',) ('stop', user)"""
        self.commands.put((name, args))

    def latest(self):
        """가장 최근 화면 (QImage, 통계, frame 번호). 가져가면 다음 frame_ready 를 받을 수 있다."""
        with self._lock:
            item, self._latest, self._pending = self._latest, None, False
        return item

    # -- 작업 스레드 --------------------------------------------------------------
    def _apply_commands(self):
        while True:
            try:
                name, args = self.commands.get_nowait()
            except queue.Empty:
                return
            if name == "stop":
                self._stop_user = args[0]
            elif self.conv is not None:
                if name == "noise":
                    self.conv.noise = args[0]
                elif name == "blur":
                    self.conv.blur = args[0]
                elif name == "speed":
                    self.conv.speed = float(args[0])
                elif name == "debris":
                    self.conv.add_debris(*args)
                elif name == "save" and self.ctl is not None and self.an.frame_idx >= 0:
                    out_dir, n = self.ctl.save(self.an.frame_idx)
                    self.saved.emit(out_dir, n, self.an.frame_idx)

    def run(self):
        an = self.an
        result = None
        try:
            t_next = time.perf_counter()
            while True:
                self._apply_commands()
                if self._stop_user is not None:
                    break
                view = an.step()
                if an.done:                                   # 영상 끝
                    self._stop_user = False
                    break
                if view is not None:
                    rgb = cv2.cvtColor(view, cv2.COLOR_BGR2RGB)
                    img = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format_RGB888).copy()
                    with self._lock:
                        self._latest = (img, dict(an.stats), an.frame_idx)
                        emit = not self._pending
                        self._pending = True
                    if emit:
                        self.frame_ready.emit()
                # 영상 FPS 에 맞춰 기다림 (처리 시간만큼 빼고, 동영상 입출력 교안 2). 늦었으면 바로 다음 프레임.
                t_next += 1.0 / an.fps
                wait = t_next - time.perf_counter()
                if not self.sync or wait <= 0:
                    t_next = time.perf_counter()
                else:
                    time.sleep(wait)
        except Exception as e:                                # 분석 중 오류: 파일은 닫고 알린다
            traceback.print_exc()
            result = e
        finally:
            stopped = bool(self._stop_user)
            try:
                res = finish_random(an, self.ctl, self.conv, stopped=stopped) if self.ctl is not None \
                    else an.finish(stopped=stopped)
            except Exception as e:
                res = e
            self.done.emit(result if result is not None else res)


class VideoView(QWidget):
    """분석 화면을 비율을 지키며 창에 맞춰 그리고, 클릭 위치를 이미지 좌표로 돌려준다."""

    clicked = pyqtSignal(int, int)

    def __init__(self):
        super().__init__()
        self.pixmap = None
        self.target = QRectF()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(640, 360)
        self.setAttribute(Qt.WA_OpaquePaintEvent)

    def set_frame(self, pixmap):
        self.pixmap = pixmap
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.black)
        if self.pixmap is not None:
            pw, ph = self.pixmap.width(), self.pixmap.height()
            s = min(self.width() / pw, self.height() / ph)
            w, h = pw * s, ph * s
            self.target = QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
            p.setRenderHint(QPainter.SmoothPixmapTransform, s < 1)
            p.drawPixmap(self.target, self.pixmap, QRectF(self.pixmap.rect()))
        p.end()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self.pixmap is None or not self.target.contains(QPointF(event.pos())):
            return
        s = self.target.width() / self.pixmap.width()
        x = (event.pos().x() - self.target.x()) / s
        y = (event.pos().y() - self.target.y()) / s
        self.clicked.emit(int(x), int(y))


class AnalysisPage(QWidget):
    """실시간 분석 화면. start(...) 로 시작, 끝나면 finished(AnalysisResult) 신호."""

    finished = pyqtSignal(object)

    def __init__(self, sync=True):
        super().__init__()
        self.sync = sync
        self.worker = None
        self.random_mode = False
        self.emit_on_done = True
        self.fps, self.frame_count = 60.0, 0
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_InputMethodEnabled, False)   # 한글 입력기 조합 없이 q·s 키를 바로 받는다

        self.title = QLabel()
        self.title.setObjectName("h2")
        self.progress = QLabel()
        self.progress.setObjectName("muted")
        self.view = VideoView()
        self.view.clicked.connect(self._on_click)

        self.counts = QLabel()
        self.counts.setObjectName("counts")
        self.btn_stop = QPushButton("분석 끝내기  (q)")
        self.btn_stop.clicked.connect(lambda: self.stop(user=True))

        # 무작위 영상 조작판 (트랙바 = 슬라이더)
        self.random_box = QGroupBox("무작위 영상 조정")
        rlay = QVBoxLayout(self.random_box)
        self.sliders = {}
        for name, mx, default in (TB_NOISE, TB_BLUR, TB_SPEED):
            lab = QLabel()
            sl = QSlider(Qt.Horizontal)
            sl.setRange(0, mx)
            sl.setValue(default)
            sl.setFocusPolicy(Qt.NoFocus)                     # 키보드 초점은 화면에 두어 q·s 가 늘 먹게
            sl.valueChanged.connect(lambda v, n=name: self._on_slider(n, v))
            rlay.addWidget(lab)
            rlay.addWidget(sl)
            self.sliders[name] = (sl, lab)
            self._on_slider(name, default)
        rlay.addSpacing(6)
        tip = QLabel("영상을 좌클릭하면 그 자리에 부스러기가 생깁니다.\nSpeed 를 0 으로 내리면 벨트가 멈춥니다.")
        tip.setObjectName("muted")
        tip.setWordWrap(True)
        rlay.addWidget(tip)
        self.btn_save = QPushButton("영상·분석 저장  (s)")
        self.btn_save.clicked.connect(self.save)
        rlay.addWidget(self.btn_save)
        self.save_msg = QLabel()
        self.save_msg.setObjectName("ok")
        self.save_msg.setWordWrap(True)
        rlay.addWidget(self.save_msg)

        for b in (self.btn_stop, self.btn_save):
            b.setFocusPolicy(Qt.NoFocus)

        side = QVBoxLayout()
        side.addWidget(self.counts)
        side.addWidget(self.random_box)
        side.addStretch(1)
        side.addWidget(self.btn_stop)
        side_w = QWidget()
        side_w.setLayout(side)
        side_w.setFixedWidth(330)

        head = QHBoxLayout()
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.progress)
        body = QHBoxLayout()
        body.addWidget(self.view, 1)
        body.addWidget(side_w)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.addLayout(head)
        lay.addLayout(body, 1)

    # -- 시작 ------------------------------------------------------------------
    def start(self, title, an, ctl=None, conv=None):
        """Analyzer(와 무작위 영상이면 RandomController, RandomConveyor) 를 받아 분석을 시작한다."""
        self.random_mode = conv is not None
        self.fps, self.frame_count = an.fps, an.frame_count
        self.title.setText(title)
        self.random_box.setVisible(self.random_mode)
        self.view.setCursor(Qt.CrossCursor if self.random_mode else Qt.ArrowCursor)
        self.save_msg.clear()
        self.view.set_frame(None)
        self._show_counts(an.stats, -1)
        self.emit_on_done = True
        self.worker = AnalysisWorker(an, ctl, conv, sync=self.sync)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.saved.connect(self._on_saved)
        self.worker.done.connect(self._on_done)
        if self.random_mode:
            for name, (sl, _) in self.sliders.items():
                self._on_slider(name, sl.value())             # 지금 슬라이더 값을 영상에 적용
        self.setFocus()
        self.worker.start()

    @property
    def running(self):
        return self.worker is not None

    # -- 작업 스레드에서 온 것 ------------------------------------------------------
    def _on_frame(self):
        if self.worker is None:
            return
        item = self.worker.latest()
        if item is None:
            return
        img, stats, frame_idx = item
        self.view.set_frame(QPixmap.fromImage(img))
        self._show_counts(stats, frame_idx)

    def _show_counts(self, st, frame_idx):
        self.counts.setText(f"전체 {st['TOTAL']}\nOK {st['OK']}   NG {st['NG']}\n\n"
                            f"DISC {st['DISC']}  WASHER {st['WASHER']}\nBLOCK {st['BLOCK']}  ROD {st['ROD']}")
        f = max(frame_idx, 0)
        if self.frame_count:
            self.progress.setText(f"frame {f} / {self.frame_count - 1}   ({f / self.fps:.1f}s)")
        else:
            stopped = self.random_mode and self.sliders[TB_SPEED[0]][0].value() == 0
            self.progress.setText(f"frame {f}   ({f / self.fps:.1f}s)" + ("  · 벨트 정지" if stopped else ""))

    def _on_saved(self, out_dir, n, frame_idx):
        self.save_msg.setText(f"저장함: {os.path.basename(out_dir)}\n(.mp4 .csv, frame 0~{frame_idx}, {n}개)")

    def _on_done(self, result):
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.wait()
        if isinstance(result, Exception):
            QMessageBox.critical(self, "분석 오류", f"분석 중 오류가 났습니다.\n{result}")
        if self.emit_on_done:
            self.finished.emit(result)

    # -- 조작 (작업 스레드에 명령으로 보냄) -------------------------------------------
    def _on_slider(self, name, v):
        _, lab = self.sliders[name]
        if name == TB_NOISE[0]:
            lab.setText(f"Noise (노이즈 세기) : {v}")
            cmd = "noise"
        elif name == TB_BLUR[0]:
            lab.setText(f"Blur (블러 커널 {2 * v + 1}×{2 * v + 1}) : {v}" if v else "Blur (블러) : 0 (없음)")
            cmd = "blur"
        else:
            lab.setText(f"Speed (벨트 속도) : {v} px/프레임" if v else "Speed (벨트 속도) : 0 = 정지")
            cmd = "speed"
        if self.worker is not None and self.random_mode:
            self.worker.send(cmd, v)

    def _on_click(self, x, y):
        """영상 부분(왼쪽 위, 원본 영상 크기)을 누르면 부스러기 추가. 오른쪽 패널·아래 띠는 무시."""
        if self.worker is not None and self.random_mode and 0 <= x < RAND_W and 0 <= y < RAND_H:
            self.worker.send("debris", x, y)

    def save(self):
        if self.worker is not None and self.random_mode:
            self.worker.send("save")

    def keyPressEvent(self, event):
        t = event.text()
        if event.key() == Qt.Key_Q or t == KOREAN_Q:
            self.stop(user=True)
        elif event.key() == Qt.Key_S or t == KOREAN_S:
            self.save()
        else:
            super().keyPressEvent(event)

    def stop(self, user=True, wait=False):
        """
        분석 끝내기를 요청한다. 작업 스레드가 지금 프레임을 마치고 파일을 닫은 뒤 finished 신호가 온다.
        wait=True 면 (창을 닫을 때) 끝날 때까지 기다리고, 결과 화면으로 넘어가지 않는다.
        """
        if self.worker is None:
            return
        self.worker.send("stop", user)
        if wait:
            self.emit_on_done = False
            worker = self.worker
            worker.wait()
            self.worker = None
