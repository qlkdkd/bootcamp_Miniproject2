# 코드 구조 안내서 (모듈 동작 설명 + UML)

이 문서는 **"코드를 처음 여는 사람이 어디서부터 읽으면 되는지"** 와 **"모듈들이 서로 무엇을 주고받으며 돌아가는지"** 를
설명한다. 그림(UML)은 GitHub 에서 바로 보이는 Mermaid 로 그렸다.

- 처리 방법을 **왜** 그렇게 골랐는지(교안 근거, 기준값)는 [README.md](../README.md) 에 있다.
- 이 문서는 **어떻게** 돌아가는지(호출 순서, 데이터 흐름)를 다룬다.

---

## 목차

1. [한 문단 요약](#1-한-문단-요약)
2. [세 층 구조](#2-세-층-구조)
3. [모듈 의존 관계도 (패키지 다이어그램)](#3-모듈-의존-관계도-패키지-다이어그램)
4. [클래스 다이어그램](#4-클래스-다이어그램)
5. [프로그램 전체 흐름 (시퀀스 다이어그램)](#5-프로그램-전체-흐름-시퀀스-다이어그램)
6. [한 프레임 처리 (시퀀스 다이어그램)](#6-한-프레임-처리-시퀀스-다이어그램)
7. [부품 검출 내부 (활동 다이어그램)](#7-부품-검출-내부-활동-다이어그램)
8. [부품 추적의 일생 (상태 다이어그램)](#8-부품-추적의-일생-상태-다이어그램)
9. [종류·불량 판정 (활동 다이어그램)](#9-종류불량-판정-활동-다이어그램)
10. [데이터가 바뀌어 가는 모습](#10-데이터가-바뀌어-가는-모습)
11. [모듈별 설명](#11-모듈별-설명)
12. [코드 읽는 순서 추천](#12-코드-읽는-순서-추천)

---

## 1. 한 문단 요약

`main.py` 가 PyQt 메인 창(`MainWindow`)을 띄운다. 사용자가 시작 화면에서 영상을 고르면(또는 '무작위 영상 분석'을 누르면)
`Analyzer` 를 만들고, 분석 화면의 작업 스레드(`AnalysisWorker`)가 `Analyzer.step()` 을 영상 속도에 맞춰 반복해서 부르며
영상(또는 `RandomConveyor` 가 그리는 무작위 영상)을 한 프레임씩 읽는다.
프레임마다 영상 처리 부품들이 차례로 일한다.

1. `BeltLocator` 가 벨트 위치를 찾는다.
2. `MarkerCalibrator` 가 px→mm 비율을 구한다.
3. `PartSegmenter` 가 부품을 찾아 잰다.
4. `CrossingCounter` 가 부품을 추적하다가 기준선을 넘은 부품을 알려 준다.

넘은 부품은 `classify()` 가 판정하고, `CsvLogger` 가 CSV 한 줄로, `save_snapshot()` 이 PNG 로 남긴다.
`Renderer` 는 매 프레임 화면을 그리고, 분석 화면이 그것을 창 안에 보여 준다. 부품 하나의 기록이 끝나면
`Analyzer.new_records` → 작업 스레드의 `recorded` 신호 → `ResultsView.add_rows()` 로 **같은 분석 화면의 표·그래프에 바로** 더한다.
영상이 끝나면(또는 `q`) 표·그래프를 CSV 로 한 번 더 맞추고 그 화면에 그대로 남는다.

> tkinter 판(버전 2)은 `v2-gui`, Dash 판은 `v3-dash`, 결과를 끝난 뒤 보여 주던 PyQt 판은 `v3-qt` 브랜치에 있다.
> 이 문서는 버전 3(PyQt5 + 무작위 영상 + 실시간 시각화)을 설명한다.

---

## 2. 세 층 구조

코드는 위에서 아래로만 부르는 **세 층**으로 나뉜다. 아래층은 위층을 모른다.
그래서 영상 처리 부품(맨 아래층)은 GUI 가 있든 없든 똑같이 동작한다.

| 층 | 폴더·파일 | 하는 일 | 비유 |
|---|---|---|---|
| ① 화면 층 | `main.py`, `gui/` (PyQt5) | 사용자 입력 받기, 분석 화면 재생(작업 스레드), 결과 보여 주기 | 매장 카운터 |
| ② 흐름 층 | `inspector/pipeline.py`, `random_session.py` | 한 프레임 처리(`Analyzer.step`), 부품들을 순서대로 부르기 (무작위 영상은 원본 기록·저장을 끼워 넣음) | 공장 반장 |
| ③ 부품 층 | `inspector/` 의 나머지 (+ `random_video.py`) | 벨트 찾기, 검출, 측정, 판정, 기록, 그리기 (+ 무작위 영상 그리기) | 작업자 한 명 한 명 |

```mermaid
flowchart TB
    subgraph L1["① 화면 층 (main.py, gui/)"]
        MAIN["main.py"]
        GUI["MainWindow<br/>시작 · 분석(실시간 표·그래프) · 지난 결과"]
        WK["AnalysisWorker<br/>(작업 스레드)"]
    end
    subgraph L2["② 흐름 층 (inspector/pipeline.py, random_session.py)"]
        RUN["Analyzer.step()"]
        RND["start_random()<br/>RandomController"]
    end
    subgraph L3["③ 부품 층 (inspector/)"]
        PARTS["BeltLocator · MarkerCalibrator · PartSegmenter<br/>CrossingCounter · classify · CsvLogger<br/>Renderer · save_snapshot"]
        RV["RandomConveyor<br/>(무작위 영상)"]
    end
    FILES[("results/영상이름/ · random_saves/<br/>CSV + frames/*.png (+ mp4)")]

    MAIN --> GUI
    MAIN -->|"--headless: run_analysis()"| RUN
    GUI --> WK
    WK -->|"프레임마다"| RUN
    RUN -.->|"new_records → recorded 신호<br/>(부품마다 표·그래프)"| GUI
    WK -->|"트랙바·클릭·s (프레임 사이)"| RND
    RND -->|"source, controller"| RUN
    RND --> RV
    RUN --> PARTS
    PARTS -->|"쓰기"| FILES
    RND -->|"s: 저장"| FILES
    GUI -->|"분석 끝나면 읽기"| FILES
```

> 화면 층은 분석 중의 내부 상태를 직접 들여다보지 않는다. **분석이 끝난 뒤 파일(CSV, PNG)만 읽는다.**
> 그래서 결과 화면에 보이는 값은 언제나 채점용 CSV 와 같다.

---

## 3. 모듈 의존 관계도 (패키지 다이어그램)

화살표는 "A → B = A 가 B 를 import 해서 쓴다" 이다. 화살표가 한 방향(위 → 아래)으로만 흐르고 되돌아오는 고리가 없다.

```mermaid
flowchart LR
    main["main.py"]

    subgraph gui["gui 패키지"]
        start["start_window"]
        rwin["results_window"]
        table["results_table"]
        chart["bar_chart"]
        rdata["results_data"]
        images["images"]
        theme["theme"]
    end

    subgraph insp["inspector 패키지"]
        pipeline["pipeline"]
        belt["belt"]
        marker["marker"]
        seg["segmenter"]
        counter["counter"]
        clf["classifier"]
        logger["csv_logger"]
        render["renderer"]
        snap["snapshot"]
        geo["geometry"]
        models["models"]
        config["config"]
    end

    main --> start
    main --> pipeline
    start --> pipeline
    start --> rwin
    rwin --> table
    rwin --> chart
    rwin --> rdata
    table --> images
    table --> snap
    images --> snap
    chart --> theme
    rdata --> theme
    rwin --> theme
    start --> theme

    pipeline --> belt
    pipeline --> marker
    pipeline --> seg
    pipeline --> counter
    pipeline --> clf
    pipeline --> logger
    pipeline --> render
    pipeline --> snap
    marker --> geo
    seg --> geo
    seg --> models
    counter --> models
    render --> clf
    belt --> config
    marker --> config
    seg --> config
    counter --> config
    clf --> config
    render --> config
```

**읽는 법**

- `config` 와 `models` 는 거의 모두가 쓰는 **바닥 모듈**이다. 기준값과 데이터 모양이 여기 모여 있다.
- `pipeline` 은 영상 처리 부품을 **전부** 알고 있는 유일한 모듈이다. 부품들끼리는 서로를 거의 모른다.
  예외는 `renderer → classifier`(추적 중 임시 판정 표시용) 하나뿐이다.
- `gui` 는 `inspector` 중에서 `pipeline`(분석 시작)과 `snapshot`(사진 경로·읽기)만 쓴다.

---

## 4. 클래스 다이어그램

### 4-1. 영상 처리 (inspector)

```mermaid
classDiagram
    direction LR

    class Config {
        <<dataclass>>
        +line_x = 320
        +marker_mm = 20.0
        +detect_ratio = 0.40
        +median_ksize / open_ksize / close_ksize
        +min_part_area_mm2 / min_hole_area_mm2
        +merge_area_mm2 / merge_solidity
        +rod_aspect / square_hull_extent
        +washer_diam_mm / broken_solidity / broken_depth_mm
        +rod_oversize_mm
        +max_missed / match_dy_px / match_fwd_px
    }

    class Detection {
        <<dataclass>>
        +cx, cy : 중심
        +contour, box : 그리기용
        +length_px, width_px : 2차 모멘트 치수
        +area_px, hole_area_px
        +solidity, hull_extent, defect_px
        +rect_l, rect_w, enc_d
        +merged : 붙은 덩어리를 나눈 조각인가
        +clipped : 화면 끝에 잘렸는가
    }

    class Track {
        <<dataclass>>
        +tid : 추적 번호
        +cx, cy, vx : 위치와 속도
        +missed : 연속으로 못 찾은 프레임 수
        +counted : 이미 기록했는가
        +samples : list~Detection~
        +last_det : Detection
        +result : dict
    }

    class BeltLocator {
        -tops, bots : deque
        +update(gray)
        +band(h) (y_top, y_bottom)
    }

    class MarkerCalibrator {
        -diams : deque
        +white_level : 흰색 밝기
        +circle : 표시용 원
        +update(gray, belt_top)
        +mm_per_px : property
    }

    class PartSegmenter {
        +last_binary, last_thresh
        +binarize(gray, belt, white_level)
        +detect(gray, belt, white_level, mm_per_px) list~Detection~
        +split_touching(blob) list~mask~
        +measure(smooth, piece, offset, belt_level, px2, merged) Detection
    }

    class CrossingCounter {
        +tracks : list~Track~
        -next_id
        +update(dets) list~Track~ 이번에 기준선을 넘은 것
    }

    class CsvLogger {
        +HEADER
        +count
        +write(frame_idx, fps, res) object_id
        +close()
    }

    class Renderer {
        +flash : 기록 순간 강조 목록
        +draw(frame, belt, marker, seg, counter, stats, ...) image
        +draw_view(...)
        +draw_panel(...)
        +draw_bottom(...)
    }

    class AnalysisResult {
        <<dataclass>>
        +video_path, csv_path, frames_dir
        +total, ok, ng, last_frame
        +stopped_by_user
    }

    class pipeline {
        <<module>>
        +Analyzer(video, csv, frames_dir, source, controller).step() 화면
        +Analyzer.finish(stopped) AnalysisResult
        +run_analysis(video, csv, frames_dir, ...) AnalysisResult
        +output_paths(video, results_root) (csv, frames_dir)
    }

    class classifier {
        <<module>>
        +classify(samples, mm_per_px, cfg) dict
    }

    class geometry {
        <<module>>
        +fit_circle_diameter(contour, roi_shape)
        +moment_size(mask) (L, W)
    }

    class snapshot {
        <<module>>
        +save_snapshot(view, det, res, frames_dir) path
        +snapshot_path(frames_dir, object_id)
        +imwrite_unicode / imread_unicode
    }

    pipeline ..> BeltLocator : 만들고 부름
    pipeline ..> MarkerCalibrator
    pipeline ..> PartSegmenter
    pipeline ..> CrossingCounter
    pipeline ..> CsvLogger
    pipeline ..> Renderer
    pipeline ..> classifier
    pipeline ..> snapshot
    pipeline ..> AnalysisResult : 돌려줌

    PartSegmenter ..> Detection : 만듦
    PartSegmenter ..> geometry
    MarkerCalibrator ..> geometry
    CrossingCounter "1" o-- "*" Track : 관리
    Track "1" o-- "*" Detection : samples
    classifier ..> Detection : 중간값 계산
    Renderer ..> classifier : 임시 판정

    BeltLocator --> Config
    MarkerCalibrator --> Config
    PartSegmenter --> Config
    CrossingCounter --> Config
    Renderer --> Config
```

- **점선 화살표**(`..>`)는 "잠깐 불러 쓴다", **실선**(`-->`)은 "계속 들고 있다"(필드로 `cfg` 를 가짐)를 뜻한다.
- **마름모**(`o--`)는 "여러 개를 모아 관리한다"를 뜻한다.
  - `CrossingCounter` 는 `Track` 여러 개를 관리한다.
  - `Track` 은 프레임마다 받은 `Detection` 을 `samples` 에 모은다.
- `<<module>>` 은 클래스가 아니라 **함수 모음 파일**이다. 이해를 돕기 위해 상자로 그렸다.

### 4-2. 화면 (gui, PyQt5) 과 무작위 영상

```mermaid
classDiagram
    direction LR

    class MainWindow {
        <<QMainWindow>>
        +stack : QStackedWidget
        +analyze_video(path)
        +analyze_random()
        +show_results(run_id)
        +show_start()
        +closeEvent() 분석 중이면 파일 닫고 끝냄
    }

    class StartPage {
        <<QWidget>>
        +video_chosen(path) 신호
        +random_chosen() 신호
        +run_chosen(run_id) 신호
        +choose_video() 파일 고르기
        +refresh() 최근 결과
    }

    class AnalysisPage {
        <<QWidget>>
        +results : ResultsView (실시간)
        +start(title, an, ctl, conv)
        +stop(user, wait)
        +save() s
        +keyPressEvent() q / s
        +finished(AnalysisResult) 신호
        +back() 신호
    }

    class AnalysisWorker {
        <<QThread>>
        +send(명령, 값) 큐에 넣기
        +latest() (화면, 통계, frame)
        +run() 분석 반복문
        +frame_ready / recorded(list) / saved / done 신호
    }

    class VideoView {
        <<QWidget>>
        +set_frame(pixmap)
        +clicked(x, y) 영상 좌표 신호
    }

    class ResultsView {
        +filter_bar, table, chart, shown : 위젯
        +set_rows(rows, frames_dir) 통째로
        +add_rows(rows) 한 줄씩 (실시간)
        +apply_filter()
        +reset_filter()
    }

    class ResultsPage {
        <<QWidget>>
        +view : ResultsView
        +show_run(run_id)
        +open_folder()
        +back() 신호
    }

    class StackedBarChart {
        <<QWidget>>
        +show_data(matrix, types)
        +paintEvent() QPainter 로 그리기
        +mouseMoveEvent() 설명 띄우기
    }

    class runs {
        <<module>>
        +list_runs(root) list~Run~
        +load_run(root, run_id) Run
    }

    class results_data {
        <<module>>
        +load_records(csv_path) list~dict~
        +filter_records(rows, type, defect) list~dict~
        +count_matrix(rows) dict
    }

    class RandomConveyor {
        +noise, blur, speed
        +read() (ok, frame)
        +add_debris(x, y)
        +truth : 정답 목록 (점검용)
    }

    class RandomController {
        +on_frame(frame, idx) 원본 기록
        +save(idx) (폴더, 부품 수)
        +finish()
    }

    class SegmentRecorder {
        +write(frame)
        +cut() 조각 목록
        +concat(segments, out_path)
    }

    MainWindow *-- StartPage
    MainWindow *-- AnalysisPage
    MainWindow *-- ResultsPage
    AnalysisPage *-- VideoView
    AnalysisPage o-- AnalysisWorker
    AnalysisPage *-- ResultsView
    AnalysisWorker ..> ResultsView : recorded → add_rows
    AnalysisWorker --> Analyzer : step()
    AnalysisWorker --> RandomConveyor : 트랙바 값 · 부스러기
    AnalysisWorker --> RandomController : save()
    RandomController *-- SegmentRecorder
    ResultsPage *-- ResultsView
    ResultsView *-- StackedBarChart
    ResultsPage ..> runs
    ResultsView ..> results_data

    class Analyzer {
        <<pipeline>>
    }
```

- 화면끼리는 서로를 직접 부르지 않고 **신호(signal)** 만 보낸다. 예를 들어 `StartPage` 는 "이 영상을 골랐다"(`video_chosen`)만
  알리고, 분석을 시작하는 일은 `MainWindow` 가 한다. 그래서 화면 하나를 고쳐도 다른 화면은 건드리지 않아도 된다.
- `AnalysisWorker` 는 작업 스레드에서 돈다. 메인 스레드(창)와는 **신호와 명령 큐로만** 주고받는다.
  트랙바·클릭·`s`·`q` 는 큐에 들어갔다가 프레임과 프레임 사이에 처리된다.

---

## 5. 프로그램 전체 흐름 (시퀀스 다이어그램)

사용자가 `python main.py` 를 실행해서 결과를 보기까지. 모든 화면은 한 창(`MainWindow`) 안에서 바뀐다.

```mermaid
sequenceDiagram
    actor U as 사용자
    participant S as StartPage
    participant M as MainWindow
    participant A as AnalysisPage (메인 스레드)
    participant W as AnalysisWorker (작업 스레드)
    participant P as Analyzer
    participant F as results/ · random_saves/
    participant V as ResultsView (분석 화면 안)

    U->>M: python main.py
    M-->>U: 시작 화면
    alt 기본 영상 분석
        U->>S: 버튼 클릭
        S->>M: video_chosen(conveyor_practice.mp4)
    else 다른 영상 분석
        U->>S: 버튼 클릭 → 파일 고르는 창에서 선택
        S->>M: video_chosen(고른 영상)
    else 무작위 영상 분석
        U->>S: 버튼 클릭
        S->>M: random_chosen()
        M->>M: start_random() → Analyzer + RandomController + RandomConveyor
    end
    M->>A: start(Analyzer, …) → 분석 화면으로
    A->>W: 작업 스레드 시작
    loop 프레임마다 (6절), 영상 FPS 에 맞춰
        W->>W: 큐에 쌓인 명령 처리 (트랙바, 클릭, s, q)
        W->>P: step()
        P->>F: 부품을 기록할 때 CSV 한 줄 + PNG 한 장
        P-->>W: 화면 이미지 + new_records
        W-->>A: frame_ready → 창에 그리기, 개수 갱신
        opt 이번 프레임에 기록을 마친 부품이 있으면
            W-->>V: recorded(줄들) → 표에 한 줄 + 사진, 그래프 다시 그리기
        end
    end
    opt 무작위 영상
        U->>A: 트랙바 / 영상 좌클릭 / s
        A->>W: 명령 (noise, blur, speed, debris, save)
        W->>F: s → random_saves/무작위영상_{날짜}/ (.mp4 .csv frames/)
    end
    Note over W: 영상 끝 / q / 분석 끝내기
    W->>P: finish() → CSV 닫기, run_info.json
    W-->>A: done(결과)
    A->>F: CSV 다시 읽기
    A->>V: set_rows(CSV) → 화면과 파일이 같게 한 번 더 맞춤
    A->>M: finished(결과) → 화면은 그대로 (제목만 '분석 완료')
    U->>V: type·defect 선택 (분석 도중에도 가능)
    V->>V: apply_filter() → 표·그래프 다시 그리기
    U->>A: '시작 화면으로'
    A->>M: back() → 시작 화면
```

`python main.py --video 영상.mp4` 또는 `--random` 으로 실행하면 시작 화면만 건너뛰고 바로 분석 화면에서 시작한다.
지난 결과는 시작 화면의 '최근 결과'를 두 번 누르면 `ResultsPage` 가 같은 `ResultsView` 로 CSV 를 읽어 보여 준다.
`--headless` 를 붙이면 창 없이 `run_analysis()` 가 `step()` 을 끝까지 반복한다.

**작업 스레드를 쓰는 이유:** PyQt 는 창을 그리고 입력을 받는 이벤트 반복문이 메인 스레드에서 돈다.
여기서 분석 `while` 을 돌리면 창이 멈추고, 타이머로 한 프레임씩 부르면 처리(약 10ms) + 그리기가 겹치지 못해
60fps 를 못 따라간다(실제로 52fps). 작업 스레드에서 분석하고 메인 스레드는 그리기만 하면 둘이 겹쳐서 영상 속도를 따라간다.

---

## 6. 한 프레임 처리 (시퀀스 다이어그램)

`Analyzer.step()` 한 번 = 기존 반복문 한 바퀴. **이 그림이 프로그램의 심장**이다.

```mermaid
sequenceDiagram
    participant P as Analyzer.step()
    participant B as BeltLocator
    participant K as MarkerCalibrator
    participant G as PartSegmenter
    participant C as CrossingCounter
    participant L as classify()
    participant W as CsvLogger
    participant D as Renderer
    participant N as save_snapshot()

    P->>P: cap.read() → 흑백으로
    P->>B: update(gray)
    P->>B: band() 
    B-->>P: 벨트 위·아래 y
    P->>K: update(gray, 벨트 위 y)
    Note right of K: 마커 지름 → mm_per_px<br/>마커 밝기 → white_level
    P->>G: detect(gray, belt, white_level, mm_per_px)
    G-->>P: list[Detection]
    P->>C: update(dets)
    Note right of C: 이전 Track 과 짝짓기<br/>기준선을 왼→오로 넘은 Track 찾기
    C-->>P: crossed: list[Track]

    loop 넘은 Track 마다 (보통 0개, 가끔 1~2개)
        P->>L: classify(track.samples, mm_per_px)
        L-->>P: res {type, length_mm, width_mm, result, defect}
        P->>W: write(frame, fps, res)
        W-->>P: object_id
        P->>P: track.result = res, 누적 개수 갱신
    end

    P->>D: draw(...)
    D-->>P: 화면 이미지 (영상 + 패널 + 아래 띠)
    loop 이번 프레임에 기록한 부품마다
        P->>N: save_snapshot(영상 부분, det, res)
    end
    Note over P: 화면 이미지 + new_records(기록 마친 부품) 를 돌려줌 → 작업 스레드가 창·표·그래프에 넘기고 FPS 맞춰 기다림, 명령(q·s 등) 확인
```

**핵심 포인트**

- **기록은 `CrossingCounter` 가 "넘었다"고 알려 줄 때만 일어난다.**
  나머지 프레임에서는 측정값이 `Track.samples` 에 쌓이기만 한다.
- **판정(`classify`)은 기록하는 순간 딱 한 번**, 그때까지 모은 여러 프레임 측정값의 **중간값**으로 한다.
- **`Renderer` 는 판정 결과를 바꾸지 않는다.** 원본 프레임의 복사본에 그리기만 한다.

---

## 7. 부품 검출 내부 (활동 다이어그램)

`PartSegmenter.detect()` 가 한 프레임에서 `Detection` 목록을 만드는 과정. 괄호 안은 교안 태그다.

```mermaid
flowchart TD
    A["흑백 프레임"] --> B["binarize()<br/>미디언 5 (FILT 2)<br/>기준 = 벨트 + 0.4×(마커−벨트) (THR 1,2)<br/>벨트 밖은 0 (ROI 3)<br/>열기 3 → 닫기 5 (MORPH 4)"]
    B --> C["findContours RETR_CCOMP (CNT 1,3)"]
    C --> D{"바깥 윤곽인가?"}
    D -- "아니오 (구멍)" --> C
    D -- 예 --> E{"면적 ≥ 120 mm² ? (CNT 2)"}
    E -- "아니오: 부스러기·반사" --> C
    E -- 예 --> F{"면적 > 760 mm²<br/>또는 solidity < 0.80 ?"}
    F -- "예: 붙은 덩어리 후보" --> G["split_touching() (CNT 4)<br/>거리 변환 → 씨앗 → watershed"]
    F -- 아니오 --> H["조각 = 덩어리 하나"]
    G --> I["조각 여러 개"]
    H --> J
    I --> J["조각마다 measure()"]
    J --> K["가운데 밝기로 다시 이진화 (THR 2-5, CAM 2)<br/>열기 5 로 붙은 부스러기 떼기"]
    K --> L["치수: moment_size (MEAS 1,2)<br/>구멍 면적, solidity, hull_extent,<br/>파인 깊이, 외접원 지름 (MEAS 4)"]
    L --> M["Detection 하나"]
    M --> N["list[Detection] 반환"]
```

---

## 8. 부품 추적의 일생 (상태 다이어그램)

`Track` 하나가 생겨서 사라질 때까지. **"같은 부품을 두 번 세지 않는 방법"** 이 이 그림에 다 들어 있다.

```mermaid
stateDiagram-v2
    state "추적중 (counted=False)" as Tracking
    state "놓침 (missed > 0)" as Missing
    state "기록됨 (counted=True)" as Recorded
    state "기록제외 (counted=True)" as Excluded
    state check <<choice>>

    [*] --> check : 짝 없는 새 Detection
    check --> Tracking : 중심 x < 320
    check --> Excluded : 중심 x ≥ 320, 넘는 순간을 못 봄

    Tracking --> Tracking : 매 프레임 짝지어짐, samples 에 추가
    Tracking --> Recorded : 직전 x < 320 ≤ 지금 x (상승 엣지) → classify + CSV + PNG
    Tracking --> Missing : 이번 프레임 못 찾음

    Missing --> Tracking : 예측 위치 근처에서 다시 찾음
    Missing --> [*] : missed > 25 프레임

    Recorded --> Recorded : 계속 추적, 기준선에서 떨려도 다시 기록 안 함
    Recorded --> [*] : 화면 밖으로 나가 missed > 25

    Excluded --> Excluded : 계속 추적만
    Excluded --> [*] : missed > 25
```

**상태와 코드의 대응** (`inspector/counter.py`)

| 그림의 상태 | 코드에서 |
|---|---|
| 추적중 | `counted == False`, `missed == 0` |
| 놓침 | `missed > 0` (예측 위치 `cx + vx × (missed+1)` 근처에서 찾음) |
| 기록됨 / 기록제외 | `counted == True` (둘 다 다시 기록되지 않는다) |
| 사라짐 | `missed > max_missed(25)` 이면 `tracks` 목록에서 뺌 |

---

## 9. 종류·불량 판정 (활동 다이어그램)

`classify()` 의 판정 순서. 위에서부터 처음 맞는 칸에서 종류가 정해진다.

```mermaid
flowchart TD
    S["Track.samples<br/>(잘린 프레임 빼고 중간값)"] --> A{"가로세로비 > 2.0 ?"}
    A -- 예 --> ROD["ROD"]
    ROD --> R1{"길이 > 42 mm ?"}
    R1 -- 예 --> RO["NG / OVERSIZE"]
    R1 -- 아니오 --> RN["OK / NONE"]

    A -- 아니오 --> B{"구멍 ≥ 30 mm² ?"}
    B -- 예 --> WOK["WASHER<br/>OK / NONE"]

    B -- 아니오 --> C{"볼록껍질 / 회전사각형 ≥ 0.89 ?<br/>(네모인가)"}
    C -- 예 --> BLK["BLOCK"]
    BLK --> BR1{"깨짐 조건?"}
    BR1 -- 예 --> BB["NG / BROKEN"]
    BR1 -- 아니오 --> BN["OK / NONE"]

    C -- "아니오 (둥근 것)" --> D{"외접원 지름 > 27.5 mm ?"}
    D -- 예 --> WNH["WASHER<br/>NG / NO_HOLE"]
    D -- 아니오 --> DSC["DISC"]
    DSC --> BR2{"깨짐 조건?"}
    BR2 -- 예 --> DB["NG / BROKEN"]
    BR2 -- 아니오 --> DN["OK / NONE"]

    X["깨짐 조건 =<br/>solidity < 0.95 그리고 파인 깊이 ≥ 2.5 mm"] -.- BR1
    X -.- BR2
```

---

## 10. 데이터가 바뀌어 가는 모습

같은 부품 하나가 프로그램 안에서 어떤 모양으로 바뀌어 가는지 따라가 보자.

```mermaid
flowchart TB
    F["프레임<br/>(640×400 흑백 배열)"] -->|PartSegmenter| D["Detection<br/>한 프레임 측정값<br/>(px 단위)"]
    D -->|CrossingCounter| T["Track<br/>samples = [Detection, ...]<br/>여러 프레임 묶음"]
    T -->|"classify (기준선 넘는 순간)"| R["res (dict)<br/>type, length_mm, width_mm,<br/>result, defect (mm 단위)"]
    R -->|CsvLogger| CSV["CSV 한 줄<br/>object_id,frame,time_s,..."]
    R -->|save_snapshot| PNG["obj_00001.png"]
    CSV -->|load_records| ROW["결과 화면 표의 한 행"]
    PNG -->|"load_photo (object_id 로 찾음)"| ROW
```

| 단계 | 모양 | 단위 | 만드는 곳 |
|---|---|---|---|
| 프레임 | numpy 배열 `(400, 640)` | 밝기 0~255 | `cv2.VideoCapture` |
| `Detection` | 데이터클래스 (중심, 치수, 모양 지표) | **px** | `PartSegmenter.measure()` |
| `Track` | 데이터클래스 (`samples` 에 Detection 누적) | px | `CrossingCounter.update()` |
| `res` | 딕셔너리 | **mm** (`mm_per_px` 를 곱함) | `classify()` |
| CSV 한 줄 | 글자 8칸 | mm, 소수점 1자리 | `CsvLogger.write()` |
| PNG | 그린 화면 + 노란 사각형 | - | `save_snapshot()` |
| 표의 한 행 | dict + 축소 사진 | - | `load_records()` + `load_photo()` |

> **px → mm 바꾸기는 `classify()` 에서 딱 한 번만 한다.** 그 전까지는 모두 픽셀 단위다.
> 다만 면적 필터 기준(mm²)은 `PartSegmenter` 안에서 px² 로 바꿔 비교한다.

---

## 11. 모듈별 설명

각 모듈이 **무엇을 받아서(입력) 무엇을 돌려주는지(출력)** 만 알면 내부를 몰라도 전체를 이해할 수 있다.

### inspector (영상 처리)

| 모듈 | 핵심 | 입력 → 출력 | 상태(기억)를 갖나? |
|---|---|---|---|
| `config.py` | `Config`, `LECTURES` | - → 기준값 묶음 | 아니오 (고정값) |
| `models.py` | `Detection`, `Track` | 데이터 모양 정의 | - |
| `geometry.py` | `fit_circle_diameter`, `moment_size` | 윤곽/마스크 → 지름/길이·폭(px) | 아니오 |
| `belt.py` | `BeltLocator` | 흑백 프레임 → 벨트 위·아래 y | **예**: 최근 60프레임 결과의 중간값 |
| `marker.py` | `MarkerCalibrator` | 흑백 프레임 → `mm_per_px`, `white_level` | **예**: 최근 90프레임 지름의 중간값 |
| `segmenter.py` | `PartSegmenter` | 프레임 + 벨트 + 흰색 밝기 + 배율 → `list[Detection]` | 아니오 (프레임마다 새로) |
| `counter.py` | `CrossingCounter` | `list[Detection]` → 이번에 넘은 `list[Track]` | **예**: 살아 있는 Track 목록 |
| `classifier.py` | `classify` | `Track.samples` + 배율 → `res` dict | 아니오 |
| `csv_logger.py` | `CsvLogger` | `res` → CSV 한 줄 (바로 flush) | 예: 열린 파일, 번호 |
| `renderer.py` | `Renderer` | 모든 상태 → 화면 이미지 | 예: 기록 순간 강조 목록 |
| `snapshot.py` | `save_snapshot` 등 | 화면 + Detection + res → PNG 파일 | 아니오 |
| `pipeline.py` | `Analyzer`, `run_analysis` | 영상 경로(또는 source) → 프레임마다 화면 이미지, 끝나면 `AnalysisResult` (+ CSV, PNG) | **예**: 위 부품들을 만들어 들고 있음 |

**"상태를 갖는다"가 왜 중요한가:** 벨트 위치, 마커 배율, 추적은 **여러 프레임을 기억**하기 때문에 한 프레임이
깜빡이거나 흔들려도 결과가 튀지 않는다. 반대로 검출(`PartSegmenter`)과 판정(`classify`)은 기억이 없는 함수처럼
동작하므로 따로 떼어 시험하기 쉽다.

### 무작위 영상 (inspector)

| 모듈 | 핵심 | 입력 → 출력 | 상태(기억)를 갖나? |
|---|---|---|---|
| `random_video.py` | `RandomConveyor` | 트랙바 값·클릭 → 프레임 (VideoCapture 와 같은 `read()`) | **예**: 벨트 위 부품·부스러기 위치 |
| `random_session.py` | `RandomController`, `SegmentRecorder`, `start_random`, `run_random` | 프레임 → 원본 기록, save → 저장 폴더 | 예: 영상 조각 목록, 저장 목록 |

### gui (PyQt5 화면)

| 모듈 | 핵심 | 하는 일 |
|---|---|---|
| `main_window.py` | `MainWindow`, `STYLE` | 세 화면(시작·분석·지난 결과)을 한 창에 겹쳐 두고 신호를 받아 바꿈, 분석 중 창을 닫으면 파일을 닫고 끝냄 |
| `start_page.py` | `StartPage` | 버튼 세 개, 파일 고르기, 최근 결과 목록 |
| `analysis_page.py` | `AnalysisPage`, `AnalysisWorker`, `VideoView` | 작업 스레드로 실시간 분석·재생, 기록 마친 부품을 `recorded` 로 표·그래프에 바로 전달, 트랙바·클릭·`s`·`q` 를 명령으로 전달 |
| `results_view.py` | `ResultsView`, `PhotoDialog` | 조건 선택 + CSV 표(defect 옆 사진) + 그래프 묶음. `set_rows`(통째로) / `add_rows`(실시간 한 줄씩) |
| `results_page.py` | `ResultsPage` | 지난 결과 선택 + 요약 + `ResultsView` |
| `bar_chart.py` | `StackedBarChart` | 종류별 막대, 결함별 세로 누적, 범례, 마우스 올림 설명 (QPainter) |
| `images.py` | `bgr_to_pixmap`, `load_pixmap` | numpy 이미지·PNG → QPixmap |
| `runs.py` | `list_runs`, `load_run`, `Run` | `results/`, `random_saves/` 에서 분석 결과 목록 찾기 |
| `results_data.py` | `load_records`, `filter_records`, `count_matrix` | 화면 없이 데이터만 다룸 (CSV 읽기, 거르기, 세기) — 버전 2 그대로 |
| `theme.py` | 색·글꼴·순서 | 모든 화면이 같은 색과 순서를 쓰게 함 |

`results_data.py` 와 `runs.py` 는 화면 라이브러리를 전혀 쓰지 않는다. **"데이터 다루기"와 "그리기"를 나눈 것**이라,
tkinter → Dash → PyQt 로 화면을 바꿀 때 이 파일들은 고치지 않았다.

---

## 12. 코드 읽는 순서 추천

처음 읽는다면 아래 순서가 가장 덜 헷갈린다. 위의 그림을 옆에 띄워 두고 읽으면 좋다.

1. **`inspector/pipeline.py` 의 `Analyzer.step()`** — 6절 그림과 같이 보면서 한 프레임 처리를 먼저 파악한다.
2. **`inspector/models.py`** — `Detection`, `Track` 에 어떤 값이 들어 있는지 본다 (10절 표).
3. **`inspector/config.py`** — 기준값 이름과 주석을 훑는다. 이후 코드에서 `cfg.xxx` 가 나오면 여기서 찾는다.
4. **`inspector/segmenter.py`** — 7절 그림 순서대로 `binarize → detect → split_touching → measure`.
5. **`inspector/counter.py`** — 8절 상태 그림을 보며 `update()` 를 읽는다. 짝짓기 → 상승 엣지 → missed 처리.
6. **`inspector/classifier.py`** — 9절 판정 그림과 코드의 `if/elif` 가 1:1 로 대응한다.
7. **`inspector/belt.py`, `marker.py`, `geometry.py`** — 짧은 보조 부품들.
8. **`gui/main_window.py` → `gui/start_page.py` → `gui/analysis_page.py` → `gui/results_view.py`** — 5절 그림의 흐름대로.
9. **`inspector/random_video.py` → `inspector/random_session.py`** — 무작위 영상을 그리는 법, 트랙바·클릭·저장.
10. **`inspector/renderer.py`, `gui/bar_chart.py`** — 그리기 코드. 동작 이해에는 필수가 아니다.

**고치고 싶을 때 어디를 보나**

| 하고 싶은 일 | 고칠 곳 |
|---|---|
| 기준값(임계값, 면적, 분류 기준) 바꾸기 | `inspector/config.py` 의 `Config` 만 |
| 새 불량 종류 추가 | `classifier.py` 판정 + `gui/theme.py` 의 `DEFECT_ORDER`, `DEFECT_COLORS` |
| 조회 조건 추가 (예: result 로 거르기) | `results_data.filter_records()` + `gui/results_view.py` 의 선택 상자·`apply_filter()`·`add_rows()` |
| 무작위 영상의 부품 비율·불량 비율 | `inspector/random_video.py` 의 `PART_TYPES`, `DEFECT_PROB` |
| 트랙바 범위·기본값 | `inspector/random_session.py` 의 `TB_NOISE`, `TB_BLUR`, `TB_SPEED` (화면은 `gui/analysis_page.py`) |
| 저장 사진 모양 바꾸기 | `inspector/snapshot.py` 의 `save_snapshot()` |
| 다른 기준선 위치 | `Config.line_x` (문제지는 320 고정) |
