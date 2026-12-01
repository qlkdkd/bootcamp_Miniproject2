# -*- coding: utf-8 -*-
"""
분석 화면 모듈 — 실시간 분석과 결과 시각화를 '같은 화면에서 동시에' 보여 준다.
추가 요구사항 3(무작위 영상)의 조작도 여기서 받는다.
  - AnalysisWorker : 작업 스레드. 영상 FPS 에 맞춰 Analyzer.step() 을 반복해서 부르고,
                     화면 이미지와 '방금 기록을 마친 부품'을 메인 스레드로 넘긴다.
  - VideoView      : 분석 화면 이미지(영상 + 오른쪽 패널 + 아래 띠)를 창 크기에 맞춰 보여 주고,
                     마우스 좌클릭 위치를 '영상 픽셀 좌표'로 바꿔 알려 준다.
  - AnalysisPage   : 분석 화면.
        왼쪽 위   : 실시간 분석 영상
        왼쪽 아래 : 결과 표 — 부품 하나의 기록(CSV 한 줄 + PNG)이 끝나는 즉시 한 줄씩 늘어난다 (defect 옆 사진)
        오른쪽    : 조건 선택(type·defect) + 종류별 결함 누적 막대그래프 — 부품이 기록될 때마다 바로 다시 그린다
                    + 무작위 영상이면 트랙바(슬라이더) 세 개와 저장 버튼

[왜 실시간으로 띄우나]
  문제지: "영상을 다 분석한 뒤에 결과만 보여 주는 방식은 안 된다". 이전 판도 분석 화면은 실시간이었지만, 표·그래프는
  분석이 끝난 뒤에 보여 줘서 오해의 여지가 있었다. 그래서 부품 하나의 분석이 끝나는 바로 그 프레임에 표와 그래프에
  더한다. 영상 처리 알고리즘과 실시간 분석 영상은 그대로다.

[왜 작업 스레드인가]
  OpenCV 판은 while 반복문 + cv2.imshow + cv2.waitKey 로 재생했다 (동영상 입출력 교안 1-1, 2).
  PyQt 는 창을 그리고 버튼·마우스를 처리하는 '이벤트 반복문'이 메인 스레드에서 돌고 있어서, 거기서 while 을 돌리면
  창이 멈춘다. 그래서 같은 while 반복문(읽기 → 처리 → 기록 → 그리기 → FPS 맞춰 기다리기)을 작업 스레드에서 돌리고,
  메인 스레드는 받은 화면·기록을 그리기만 한다. 처리(한 프레임 약 10ms)와 화면 그리기가 겹쳐서 60fps 를 따라간다.
  화면 이미지는 밀리면 오래된 것을 건너뛰지만, 기록한 부품은 하나도 빠뜨리지 않고 순서대로 넘긴다.

[조작이 분석과 섞이지 않게]
  슬라이더·클릭·저장·끝내기는 작업 스레드에 '명령'으로 보내고(queue), 작업 스레드가 프레임과 프레임 사이에 처리한다.
  그래서 부품을 그리는 도중에 부스러기 목록이 바뀌거나, 영상을 쓰는 도중에 저장 파일을 닫는 일이 없다.

[조작]
  q 또는 '분석 끝내기'   : 그때까지의 결과로 끝낸다 (표·그래프는 그대로 남아 계속 조회할 수 있다)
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
                             QSplitter, QVBoxLayout, QWidget)

from inspector.random_session import TB_BLUR, TB_NOISE, TB_SPEED, finish_random
from inspector.random_video import H as RAND_H, W as RAND_W

from .results_data import load_records
from .results_page import open_folder, paths_text
from .results_view import ResultsView
from .runs import load_run, run_id_for_csv
from .theme import NG_INK, OK_INK

KOREAN_Q, KOREAN_S = "ㅂ", "ㄴ"            # 한글 입력 상태에서 q, s 자리 글자


class AnalysisWorker(QThread):
    """
    작업 스레드: 분석 반복문.
      frame_ready      : 새 화면이 준비됨 (메인 스레드가 latest() 로 가져감. 밀리면 오래된 화면은 건너뜀)
      recorded(list)   : 이번 프레임에 기록을 마친 부품들 (CSV 한 줄과 같은 dict). 빠짐없이 순서대로 보낸다
      saved(str, int, int) : 저장한 폴더, 부품 수, 마지막 frame
      done(object)     : 끝남. AnalysisResult (실패면 Exception)
    """

    frame_ready = pyqtSignal()
    recorded = pyqtSignal(list)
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
                if an.new_records:                            # 부품 기록 완료 → 바로 표·그래프로
                    self.recorded.emit(list(an.new_records))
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
        self.setMinimumSize(480, 260)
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
    """
    실시간 분석 + 실시간 결과 화면. start(...) 로 시작.
      finished(AnalysisResult) : 분석이 끝남 (화면은 그대로 남아 결과를 계속 볼 수 있다)
      back()                   : '시작 화면으로'
    """

    finished = pyqtSignal(object)
    back = pyqtSignal()

    def __init__(self, root, sync=True):
        super().__init__()
        self.root = root
        self.sync = sync
        self.worker = None
        self.run = None                     # 끝난 뒤의 결과(run) — 폴더 열기용
        self.random_mode = False
        self.emit_on_done = True
        self.fps, self.frame_count = 60.0, 0
        self.csv_path = self.frames_dir = None
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_InputMethodEnabled, False)   # 한글 입력기 조합 없이 q·s 키를 바로 받는다

        self.title = QLabel()
        self.title.setObjectName("h2")
        self.progress = QLabel()
        self.progress.setObjectName("muted")
        self.view = VideoView()
        self.view.clicked.connect(self._on_click)
        self.results = ResultsView(self, thumb_w=144, thumb_h=90, chart_min_h=250)

        self.summary = QLabel()
        self.summary.setObjectName("summary")
        self.summary.setTextFormat(Qt.RichText)
        self.paths = QLabel()
        self.paths.setObjectName("small")
        self.paths.setWordWrap(True)
        self.paths.setTextInteractionFlags(Qt.TextSelectableByMouse)

        self.btn_stop = QPushButton("분석 끝내기  (q)")
        self.btn_stop.clicked.connect(self._on_stop_button)
        self.btn_folder = QPushButton("결과 폴더 열기")
        self.btn_folder.clicked.connect(lambda: open_folder(self.run))

        # 무작위 영상 조작판 (트랙바 = 슬라이더)
        self.random_box = QGroupBox("무작위 영상 조정")
        rlay = QVBoxLayout(self.random_box)
        rlay.setSpacing(2)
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
        tip = QLabel("영상 좌클릭: 부스러기 추가 · Speed 0: 벨트 정지")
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

        for b in (self.btn_stop, self.btn_save, self.btn_folder):
            b.setFocusPolicy(Qt.NoFocus)

        # 왼쪽: 영상(위) + 실시간 결과 표(아래). 경계를 끌어서 크기를 바꿀 수 있다
        left = QSplitter(Qt.Vertical)
        left.addWidget(self.view)
        left.addWidget(self.results.table)
        left.setStretchFactor(0, 3)
        left.setStretchFactor(1, 2)
        left.setSizes([470, 320])
        left.setChildrenCollapsible(False)

        # 오른쪽: 요약 + 조건 + 그래프 + (무작위 조작판) + 버튼
        side = QVBoxLayout()
        side.addWidget(self.summary)
        side.addWidget(self.results.filter_bar)
        side.addWidget(self.results.chart, 1)
        side.addWidget(self.results.shown)
        side.addWidget(self.paths)
        side.addWidget(self.random_box)
        btns = QHBoxLayout()
        btns.addWidget(self.btn_folder)
        btns.addStretch(1)
        btns.addWidget(self.btn_stop)
        side.addLayout(btns)
        side_w = QWidget()
        side_w.setLayout(side)
        side_w.setFixedWidth(480)

        head = QHBoxLayout()
        head.addWidget(self.title)
        head.addStretch(1)
        head.addWidget(self.progress)
        body = QHBoxLayout()
        body.addWidget(left, 1)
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
        self.csv_path, self.frames_dir = an.csv_path, an.frames_dir
        self.run = None
        self.title.setText(title)
        self.random_box.setVisible(self.random_mode)
        self.random_box.setEnabled(True)
        self.btn_stop.setText("분석 끝내기  (q)")
        self.btn_folder.setVisible(False)
        self.paths.clear()
        self.view.setCursor(Qt.CrossCursor if self.random_mode else Qt.ArrowCursor)
        self.save_msg.clear()
        self.view.set_frame(None)
        self.results.clear(self.frames_dir)                   # 표·그래프 비우고 (조건 선택은 그대로)
        self._show_counts(an.stats, -1)
        self.emit_on_done = True
        self.worker = AnalysisWorker(an, ctl, conv, sync=self.sync)
        self.worker.frame_ready.connect(self._on_frame)
        self.worker.recorded.connect(self.results.add_rows)  # 부품 하나 기록 완료 → 표 한 줄 + 그래프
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
        '''프레임 담당'''
        if self.worker is None:
            return
        item = self.worker.latest()
        if item is None:
            return
        img, stats, frame_idx = item
        self.view.set_frame(QPixmap.fromImage(img))
        self._show_counts(stats, frame_idx)

    def _show_counts(self, st, frame_idx):
        '''무엇을 분석했는지 표시'''
        self.summary.setText(f"전체 {st['TOTAL']} &nbsp; <span style='color:{OK_INK}'>OK {st['OK']}</span>"
                             f" &nbsp; <span style='color:{NG_INK}'>NG {st['NG']}</span>")
        f = max(frame_idx, 0)
        if self.frame_count:
            self.progress.setText(f"frame {f} / {self.frame_count - 1}   ({f / self.fps:.1f}s)")
        else:
            stopped = self.random_mode and self.sliders[TB_SPEED[0]][0].value() == 0
            self.progress.setText(f"frame {f}   ({f / self.fps:.1f}s)" + ("  · 벨트 정지" if stopped else ""))

    def _on_saved(self, out_dir, n, frame_idx):
        '''저장'''
        self.save_msg.setText(f"저장함: {os.path.basename(out_dir)}  (.mp4 .csv, frame 0~{frame_idx}, {n}개)")

    def _on_done(self, result):
        '''분석 끝'''
        worker, self.worker = self.worker, None
        if worker is not None:
            worker.wait()
        if isinstance(result, Exception):
            QMessageBox.critical(self, "분석 오류", f"분석 중 오류가 났습니다.\n{result}")
        else:
            # 분석 끝: 표·그래프를 CSV 파일로 다시 맞춘다 (화면과 채점용 파일이 같다는 것을 보장. 조건 선택은 유지)
            self.results.set_rows(load_records(self.csv_path), self.frames_dir)
            self.run = load_run(self.root, run_id_for_csv(self.root, self.csv_path))
            self.paths.setText(paths_text(self.root, self.run))
            state = " (중간에 종료)" if result.stopped_by_user and not self.random_mode else ""
            self.title.setText(self.title.text().replace("분석 중", "분석 완료") + state)
        self.random_box.setEnabled(False)
        self.view.setCursor(Qt.ArrowCursor)
        self.btn_stop.setText("시작 화면으로")
        self.btn_folder.setVisible(self.run is not None)
        if self.emit_on_done:
            self.finished.emit(result)

    # -- 조작 (작업 스레드에 명령으로 보냄) -------------------------------------------
    def _on_stop_button(self):
        if self.worker is not None:
            self.stop(user=True)
        else:
            self.back.emit()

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
        wait=True 면 (창을 닫을 때) 끝날 때까지 기다린다.
        """
        if self.worker is None:
            return
        self.worker.send("stop", user)
        if wait:
            self.emit_on_done = False
            worker = self.worker
            worker.wait()
            self.worker = None
