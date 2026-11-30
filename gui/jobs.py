# -*- coding: utf-8 -*-
"""
분석 작업 실행 모듈 : Dash 화면의 버튼을 누르면 실시간 분석(OpenCV 창)을 '별도 프로세스'로 띄운다.

왜 별도 프로세스인가
  - Dash(웹 서버)는 요청을 여러 스레드에서 처리한다. OpenCV 창(imshow·트랙바·마우스)은
    창을 만든 스레드에서 계속 돌려야 안전하므로, 분석은 main.py 를 한 번 더 실행해 그 프로세스의
    메인 스레드에서 돌린다. 영상 처리 과정은 실행 인자(--video)로 분석할 때와 완전히 같다.
  - 분석이 끝나면(영상 끝, q, 창 닫기) 프로세스가 끝나고, 화면은 그 결과(run)로 넘어간다.

한 번에 하나의 분석만 돌린다 (영상 창이 여러 개 뜨지 않게).
"""

import os
import subprocess
import sys
import threading
import time


class Job:
    def __init__(self, kind, label, cmd, run_id, cwd):
        self.kind, self.label, self.run_id = kind, label, run_id
        self.started = time.time()
        self.job_id = f"{kind}-{self.started:.3f}"
        self.log_path = os.path.join(cwd, "results", "_last_job.log")
        os.makedirs(os.path.dirname(self.log_path), exist_ok=True)
        self._log = open(self.log_path, "w", encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        self.proc = subprocess.Popen(cmd, cwd=cwd, stdout=self._log, stderr=subprocess.STDOUT, env=env)

    @property
    def running(self):
        return self.proc.poll() is None

    @property
    def returncode(self):
        return self.proc.poll()

    def tail(self, n=6):
        self._log.flush()
        try:
            with open(self.log_path, encoding="utf-8", errors="replace") as f:
                return "".join(f.readlines()[-n:])
        except OSError:
            return ""

    def close(self):
        if not self._log.closed:
            self._log.close()


class JobManager:
    """지금 돌고 있는(또는 마지막으로 끝난) 분석 하나를 관리한다."""

    def __init__(self, main_py, root, no_sync=False):
        self.main_py, self.root, self.no_sync = main_py, root, no_sync
        self.job = None
        self.lock = threading.Lock()

    def busy(self):
        return self.job is not None and self.job.running

    def start_video(self, video_path, run_id, label):
        args = ["--video", video_path]
        return self._start("video", label, args, run_id)

    def start_random(self, run_id):
        return self._start("random", "무작위 영상", ["--random"], run_id)

    def _start(self, kind, label, args, run_id):
        with self.lock:
            if self.busy():
                return None
            if self.job is not None:
                self.job.close()
            cmd = [sys.executable, self.main_py, *args, "--no-results"]
            if self.no_sync:
                cmd.append("--no-sync")
            self.job = Job(kind, label, cmd, run_id, self.root)
            return self.job
