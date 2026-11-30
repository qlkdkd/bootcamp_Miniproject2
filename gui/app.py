# -*- coding: utf-8 -*-
"""
Dash 화면 모듈 — 추가 요구사항(입력·출력 2·3·4) + 추가 요구사항 3(무작위 영상 분석, GUI 를 Dash 로)

  create_app(...) : Dash 앱을 만든다. 브라우저에서 http://127.0.0.1:8050 으로 연다.

[화면]
  /            시작 화면 : '기본 영상 분석', '다른 영상 분석'(파일 올리기 또는 경로 입력), '무작위 영상 분석'
               버튼을 누르면 실시간 분석 창(OpenCV)이 뜨고, 끝나면(영상 끝, q, 창 닫기) 결과 화면으로 넘어간다.
  /results     결과 화면 : 분석 결과(run) 선택 + type·defect 조건 + CSV 표(사진 열은 defect 열 바로 옆)
               + 종류별 결함 누적 막대그래프. 조건을 바꾸면 표와 그래프가 함께 바뀐다.
  /files/...   결과 사진(PNG) 주소. results/ 와 random_saves/ 안의 파일만 보낸다.

tkinter 판(v2-gui 브랜치)의 화면을 같은 구성으로 옮겼다. 데이터 처리(results_data.py)는 그대로 쓴다.
"""

import base64
import os
import re
import time
from urllib.parse import parse_qs, quote, urlencode

import dash
from dash import Input, Output, State, ctx, dcc, html
from flask import abort, send_from_directory

from inspector.pipeline import output_paths
from inspector.random_session import live_paths
from inspector.snapshot import snapshot_path

from .charts import stacked_bar_figure
from .jobs import JobManager
from .results_data import count_matrix, filter_records, load_records
from .runs import RESULT_DIRS, list_runs, load_run, run_id_for_csv
from .theme import ALL, DEFECT_ORDER, TYPE_ORDER

VIDEO_EXT = (".mp4", ".avi", ".mov", ".mkv", ".wmv", ".m4v") # 지원 가능한 영상 확장자
COLUMNS = ["object_id", "frame", "time_s", "type", "length_mm", "width_mm", "result", "defect"]


def _safe_name(name):
    """올린 파일 이름에서 경로·위험 글자를 뺀다 (한글은 그대로)."""
    name = os.path.basename(name or "video.mp4")
    name = re.sub(r'[\\/:*?"<>|]+', "_", name).strip() or "video.mp4"
    return name


def create_app(root, default_video, results_root, save_root, main_py, no_sync=False):
    """Dash 앱을 만든다. root = 프로젝트 폴더."""
    jobs = JobManager(main_py, root, no_sync=no_sync)
    upload_dir = os.path.join(root, "uploads")

    app = dash.Dash(__name__, title="컨베이어 실시간 검사·계수",
                    assets_folder=os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"),
                    suppress_callback_exceptions=True)
    server = app.server

    # -- 사진 파일 보내기 --------------------------------------------------------
    @server.route("/files/<path:rel>")
    def files(rel):
        parts = rel.replace("\\", "/").split("/")
        if parts[0] not in RESULT_DIRS or ".." in parts:   # results/, random_saves/ 안의 파일만 (../ 로 빠져나가기 금지)
            abort(404)
        return send_from_directory(root, "/".join(parts))

    def file_url(path):
        rel = os.path.relpath(path, root).replace("\\", "/")
        v = int(os.path.getmtime(path)) if os.path.exists(path) else 0
        return f"/files/{quote(rel)}?v={v}"            # 다시 분석하면 사진이 바뀌므로 수정 시각을 붙여 캐시 무효화

    # -- 레이아웃 ----------------------------------------------------------------
    app.layout = html.Div([
        dcc.Location(id="url", refresh="callback-nav"),
        dcc.Interval(id="poll", interval=800, disabled=False),
        dcc.Store(id="handled-job", storage_type="session"),     # 결과 화면으로 넘긴 마지막 분석 (브라우저 쪽에 기억)
        html.Header([
            html.Div([html.Span("컨베이어 실시간 검사·계수", className="brand"),
                      html.Nav([dcc.Link("시작 화면", href="/", className="nav"),
                                dcc.Link("결과 보기", href="/results", className="nav")])],
                     className="header-inner"),
        ]),
        html.Div(id="status-bar", className="status-bar hidden"),
        html.Main(id="page"),
        html.Div(id="dummy", style={"display": "none"}),
    ])

    # -- 시작 화면 -----------------------------------------------------------------
    def start_page():
        exists = os.path.exists(default_video)
        recent = list_runs(root)[:6]
        return html.Div([
            html.H1("컨베이어 실시간 검사·계수"),
            html.P("부품을 세고 종류·치수를 재서 OK/NG 를 판정합니다. 분석은 OpenCV 창에서 실시간으로 진행됩니다.",
                   className="sub"),
            html.Div([
                html.Div([
                    html.H3("기본 영상 분석"),
                    html.P(os.path.basename(default_video) if exists else "기본 영상을 찾을 수 없습니다",
                           className="muted" if exists else "error"),
                    html.Button("기본 영상 분석", id="btn-default", className="big", disabled=not exists),
                ], className="card"),
                html.Div([
                    html.H3("다른 영상 분석"),
                    html.P("파일을 올리거나 경로를 넣으면 같은 방법으로 분석합니다.", className="muted"),
                    dcc.Upload(id="upload", children=html.Div(["영상 파일을 끌어다 놓거나 ", html.B("눌러서 고르기")]),
                               className="upload", accept="video/*", multiple=False),
                    html.Div([
                        dcc.Input(id="path-input", type="text", placeholder=r"또는 경로 입력  예) C:\videos\test.mp4",
                                  className="path-input", debounce=False),
                        html.Button("경로로 분석", id="btn-path", className="small"),
                    ], className="row"),
                ], className="card"),
                html.Div([
                    html.H3("무작위 영상 분석"),
                    html.P("OpenCV 로 그린 무작위 컨베이어 영상을 실시간 분석합니다.", className="muted"),
                    html.Button("무작위 영상 분석", id="btn-random", className="big"),
                    html.Ul([
                        html.Li("트랙바: Noise(노이즈), Blur(블러), Speed(벨트 속도, 0 = 정지)"),
                        html.Li("영상 좌클릭: 그 자리에 부스러기 추가"),
                        html.Li(["s : 지금까지의 영상·분석 저장 → random_saves/무작위영상_{날짜}/"]),
                    ], className="hints"),
                ], className="card"),
            ], className="cards"),
            html.P("분석 창에서 q 를 누르거나 창을 닫으면 그때까지의 결과 화면으로 넘어갑니다.", className="accent"),
            html.Div([
                html.H3("최근 결과"),
                html.Ul([html.Li(dcc.Link(f"{r.label}  —  {time.strftime('%m-%d %H:%M', time.localtime(r.mtime))}",
                                          href="/results?" + urlencode({"run": r.run_id}))) for r in recent])
                if recent else html.P("아직 분석한 결과가 없습니다.", className="muted"),
            ], className="recent"),
        ], className="start")

    # -- 결과 화면 -----------------------------------------------------------------
    def results_page(run_id):
        runs = list_runs(root)
        if not runs:
            return html.Div([html.H2("아직 분석한 결과가 없습니다."), dcc.Link("시작 화면으로", href="/")],
                            className="start")
        ids = [r.run_id for r in runs]
        value = run_id if run_id in ids else ids[0]
        opt = lambda vals: [{"label": v, "value": v} for v in [ALL] + vals]
        return html.Div([
            html.Div([
                dcc.Dropdown(id="run-select", options=[{"label": r.label, "value": r.run_id} for r in runs],
                             value=value, clearable=False, className="run-select"),
                html.Div(id="summary", className="summary"),
                html.Div([
                    html.Label("type", className="flabel"),
                    dcc.Dropdown(id="type-select", options=opt(TYPE_ORDER), value=ALL, clearable=False,
                                 searchable=False, className="filter"),
                    html.Label("defect", className="flabel"),
                    dcc.Dropdown(id="defect-select", options=opt(DEFECT_ORDER), value=ALL, clearable=False,
                                 searchable=False, className="filter"),
                    html.Button("조건 초기화", id="btn-reset", className="small"),
                ], className="filters"),
            ], className="topbar"),
            html.Div([
                html.Div(id="table-wrap", className="table-wrap"),
                html.Div([
                    dcc.Graph(id="chart", config={"displayModeBar": False}),
                    html.Div(id="shown", className="shown"),
                    html.Div(id="paths", className="paths"),
                    html.Div([html.Button("결과 폴더 열기", id="btn-folder", className="small"),
                              dcc.Link(html.Button("시작 화면으로", className="small"), href="/")],
                             className="row between"),
                ], className="side"),
            ], className="body"),
        ], className="results")

    @app.callback(Output("page", "children"), Input("url", "pathname"), Input("url", "search"))
    def render_page(pathname, search):
        if pathname == "/results":
            q = parse_qs((search or "").lstrip("?"))
            return results_page(q.get("run", [None])[0])
        return start_page()

    # -- 분석 시작 ---------------------------------------------------------------
    def status(text, kind="info"):
        return text, f"status-bar {kind}"

    @app.callback(
        Output("status-bar", "children", allow_duplicate=True),
        Output("status-bar", "className", allow_duplicate=True),
        Output("poll", "disabled", allow_duplicate=True),
        Input("btn-default", "n_clicks"), Input("upload", "contents"), Input("btn-path", "n_clicks"),
        Input("btn-random", "n_clicks"),
        State("upload", "filename"), State("path-input", "value"),
        prevent_initial_call=True,
    )
    def start_analysis(_d, contents, _p, _r, filename, path_value):
        trig = ctx.triggered_id
        if trig is None or (trig != "upload" and not ctx.triggered[0]["value"]):
            raise dash.exceptions.PreventUpdate
        if jobs.busy():
            return *status(f"이미 분석 중입니다: {jobs.job.label} — 분석 창에서 q 를 누르거나 창을 닫으세요.", "warn"), False
        if trig == "btn-random":
            csv_path, _ = live_paths(results_root)
            jobs.start_random(run_id_for_csv(root, csv_path))
            return *status("무작위 영상 분석 창을 띄웠습니다. 트랙바로 조정하고, 좌클릭으로 부스러기 추가, "
                           "s 로 저장, q 로 끝냅니다."), False
        if trig == "btn-default":
            video = default_video
        elif trig == "upload":
            if not contents:
                raise dash.exceptions.PreventUpdate
            name = _safe_name(filename)
            if not name.lower().endswith(VIDEO_EXT):
                return *status(f"영상 파일이 아닙니다: {name}", "error"), True
            os.makedirs(upload_dir, exist_ok=True)
            video = os.path.join(upload_dir, name)
            with open(video, "wb") as f:
                f.write(base64.b64decode(contents.split(",", 1)[1]))
        else:
            video = (path_value or "").strip().strip('"')
            if not video:
                return *status("영상 경로를 입력하세요.", "warn"), True
            if not os.path.isfile(video):
                return *status(f"파일을 찾을 수 없습니다: {video}", "error"), True
        csv_path, _ = output_paths(video, results_root)
        jobs.start_video(video, run_id_for_csv(root, csv_path), os.path.basename(video))
        return *status(f"분석 창을 띄웠습니다: {os.path.basename(video)} — q 또는 창 닫기로 끝냅니다."), False

    # -- 분석 진행 확인 → 끝나면 결과 화면으로 -----------------------------------------
    # '이 분석은 이미 결과 화면으로 넘겼다'는 표시를 서버가 아니라 브라우저(handled-job)에 둔다.
    # Dash 는 같은 콜백의 응답이 늦게 오면 오래된 응답을 버리므로, 서버에서 한 번만 '끝남'을 알려 주면
    # 그 응답이 버려졌을 때 화면이 '분석 중'에 멈춘다. 브라우저가 받을 때까지 계속 '끝남'을 알려 주면 안전하다.
    @app.callback(
        Output("status-bar", "children", allow_duplicate=True),
        Output("status-bar", "className", allow_duplicate=True),
        Output("poll", "disabled"),
        Output("url", "href"),
        Output("handled-job", "data"),
        Input("poll", "n_intervals"),
        State("handled-job", "data"),
        prevent_initial_call=True,
    )
    def poll(_n, handled):
        job = jobs.job
        nu = dash.no_update
        if job is None or handled == job.job_id:
            return nu, nu, True, nu, nu
        if job.running:
            sec = int(time.time() - job.started)
            text = f"분석 중 ({sec}초): {job.label} — OpenCV 창에서 q 를 누르거나 창을 닫으면 결과 화면으로 넘어갑니다."
            return text, "status-bar info", False, nu, nu
        job.close()
        if job.returncode != 0 or load_run(root, job.run_id) is None:
            text = f"분석이 비정상 종료되었습니다 (코드 {job.returncode}).\n{job.tail()}"
            return text, "status-bar error", True, nu, job.job_id
        href = "/results?" + urlencode({"run": job.run_id})
        return f"분석 완료: {job.label}", "status-bar ok", True, href, job.job_id

    # -- 결과 화면 갱신 -------------------------------------------------------------
    @app.callback(
        Output("summary", "children"), Output("table-wrap", "children"), Output("chart", "figure"),
        Output("shown", "children"), Output("paths", "children"),
        Input("run-select", "value"), Input("type-select", "value"), Input("defect-select", "value"),
    )
    def update_results(run_id, t, d):
        run = load_run(root, run_id)
        if run is None:
            raise dash.exceptions.PreventUpdate
        all_rows = load_records(run.csv_path)
        rows = filter_records(all_rows, t, d)
        ok_all = sum(1 for r in all_rows if r["result"] == "OK")
        info = run.info
        summary = [html.Span(run.label.split("] ", 1)[-1], className="name"),
                   html.Span(f"전체 {len(all_rows)}", className="num"),
                   html.Span(f"OK {ok_all}", className="num ok"),
                   html.Span(f"NG {len(all_rows) - ok_all}", className="num ng")]
        if info.get("stopped_by_user"):
            summary.append(html.Span("(중간에 종료)", className="muted"))
        if info.get("saved_at_frame") is not None:
            summary.append(html.Span(f"(frame 0~{info['saved_at_frame']} 저장)", className="muted"))

        types = TYPE_ORDER if t == ALL else [t]
        fig = stacked_bar_figure(count_matrix(rows), types)
        ok = sum(1 for r in rows if r["result"] == "OK")
        cond = "조건 없음" if t == ALL and d == ALL else f"type={t}, defect={d}"
        shown = [html.Div(f"조회 조건 : {cond}"),
                 html.Div(f"표시 {len(rows)}개  (OK {ok}, NG {len(rows) - ok})  /  전체 {len(all_rows)}개")]
        rel = lambda p: os.path.relpath(p, root).replace("\\", "/")
        paths = [html.Div(f"CSV : {rel(run.csv_path)}"), html.Div(f"사진 : {rel(run.frames_dir)}")]
        if run.video_path and os.path.exists(run.video_path):
            paths.append(html.Div(f"영상 : {rel(run.video_path)}"))
        return summary, _table(rows, run), fig, shown, paths

    def _table(rows, run):
        """CSV 8개 열 + defect 열 바로 옆 picture 열. 사진을 누르면 새 탭에서 원래 크기로 본다."""
        head = html.Thead(html.Tr([html.Th(c) for c in COLUMNS] + [html.Th("picture (누르면 크게)")]))
        if not rows:
            body = html.Tbody(html.Tr(html.Td("조건에 맞는 부품이 없습니다.", colSpan=len(COLUMNS) + 1,
                                              className="empty")))
            return html.Table([head, body], className="grid")
        trs = []
        for r in rows:
            ng = r["result"] == "NG"
            cells = []
            for c in COLUMNS:
                cls = "num" if c in ("object_id", "frame", "time_s", "length_mm", "width_mm") else ""
                if c == "result":
                    cls += " ok" if not ng else " ng"
                if ng and c in ("result", "defect"):
                    cls += " bold"
                cells.append(html.Td(str(r[c]), className=cls.strip()))
            img = snapshot_path(run.frames_dir, r["object_id"])
            if os.path.exists(img):
                url = file_url(img)
                pic = html.A(html.Img(src=url, className="thumb", alt=f"obj {r['object_id']}"), href=url, target="_blank",
                             title=os.path.basename(img))
            else:
                pic = html.Span("(사진 없음)", className="muted")
            cells.append(html.Td(pic, className="pic"))
            trs.append(html.Tr(cells, className="ngrow" if ng else ""))
        return html.Table([head, html.Tbody(trs)], className="grid")

    @app.callback(Output("type-select", "value"), Output("defect-select", "value"),
                  Input("btn-reset", "n_clicks"), prevent_initial_call=True)
    def reset_filter(_n):
        return ALL, ALL

    @app.callback(Output("dummy", "children"), Input("btn-folder", "n_clicks"), State("run-select", "value"),
                  prevent_initial_call=True)
    def open_folder(_n, run_id):
        """CSV 와 사진이 있는 폴더를 파일 탐색기로 연다 (이 프로그램은 내 컴퓨터에서 돌므로 서버 = 내 PC)."""
        run = load_run(root, run_id)
        if run is not None and hasattr(os, "startfile"):
            os.startfile(os.path.dirname(os.path.abspath(run.csv_path)))
        return ""

    return app
