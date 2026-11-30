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

`main.py` 가 Dash 시작 화면(`gui/app.py`)을 브라우저에 띄운다. 사용자가 영상을 고르면(또는 '무작위 영상 분석'을 누르면)
`JobManager` 가 분석 프로세스를 띄우고, 그 안에서 `run_analysis()` 가 영상(또는 `RandomConveyor` 가 그리는 무작위 영상)을
한 프레임씩 읽는다.
프레임마다 영상 처리 부품들이 차례로 일한다.

1. `BeltLocator` 가 벨트 위치를 찾는다.
2. `MarkerCalibrator` 가 px→mm 비율을 구한다.
3. `PartSegmenter` 가 부품을 찾아 잰다.
4. `CrossingCounter` 가 부품을 추적하다가 기준선을 넘은 부품을 알려 준다.

넘은 부품은 `classify()` 가 판정하고, `CsvLogger` 가 CSV 한 줄로, `save_snapshot()` 이 PNG 로 남긴다.
`Renderer` 는 매 프레임 화면을 그린다. 영상이 끝나면 Dash 결과 화면이 CSV 와 PNG 를 다시 읽어
표·사진·막대그래프로 보여 준다.

> tkinter 판(버전 2)의 구조는 `v2-gui` 브랜치에 있다. 이 문서는 버전 3(Dash + 무작위 영상)을 설명한다.

---

## 2. 세 층 구조

코드는 위에서 아래로만 부르는 **세 층**으로 나뉜다. 아래층은 위층을 모른다.
그래서 영상 처리 부품(맨 아래층)은 GUI 가 있든 없든 똑같이 동작한다.

| 층 | 폴더·파일 | 하는 일 | 비유 |
|---|---|---|---|
| ① 화면 층 | `main.py`, `gui/` (Dash) | 사용자 입력 받기, 분석 프로세스 띄우기, 결과 보여 주기 | 매장 카운터 |
| ② 흐름 층 | `inspector/pipeline.py`, `random_session.py` | 프레임 반복, 부품들을 순서대로 부르기 (무작위 영상은 트랙바·클릭·저장을 끼워 넣음) | 공장 반장 |
| ③ 부품 층 | `inspector/` 의 나머지 (+ `random_video.py`) | 벨트 찾기, 검출, 측정, 판정, 기록, 그리기 (+ 무작위 영상 그리기) | 작업자 한 명 한 명 |

```mermaid
flowchart TB
    subgraph L1["① 화면 층 (main.py, gui/)"]
        MAIN["main.py"]
        GUI["Dash 앱 (gui/app.py)<br/>시작 화면 · 결과 화면"]
        JOB["JobManager<br/>(분석 프로세스)"]
    end
    subgraph L2["② 흐름 층 (inspector/pipeline.py, random_session.py)"]
        RUN["run_analysis()"]
        RND["run_random()<br/>RandomController"]
    end
    subgraph L3["③ 부품 층 (inspector/)"]
        PARTS["BeltLocator · MarkerCalibrator · PartSegmenter<br/>CrossingCounter · classify · CsvLogger<br/>Renderer · save_snapshot"]
        RV["RandomConveyor<br/>(무작위 영상)"]
    end
    FILES[("results/영상이름/ · random_saves/<br/>CSV + frames/*.png (+ mp4)")]

    MAIN --> GUI
    MAIN -->|"--video / --random 실행 인자"| RUN
    GUI --> JOB
    JOB -->|"python main.py --video … / --random"| RUN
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
        +run_analysis(video, csv, frames_dir, show, sync, ...) AnalysisResult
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

### 4-2. 화면 (gui, Dash) 과 무작위 영상

```mermaid
classDiagram
    direction LR

    class app {
        <<module: Dash>>
        +create_app(root, default_video, ...) Dash
        -start_page()
        -results_page(run_id)
        -start_analysis() 콜백
        -poll() 콜백
        -update_results() 콜백
        -files(rel) /files 주소
    }

    class JobManager {
        +job : Job
        +busy() bool
        +start_video(path, run_id, label)
        +start_random(run_id)
    }

    class Job {
        +proc : subprocess.Popen
        +job_id, run_id, label
        +running : bool
        +tail() str
    }

    class runs {
        <<module>>
        +list_runs(root) list~Run~
        +load_run(root, run_id) Run
        +run_id_for_csv(root, csv) str
    }

    class Run {
        <<dataclass>>
        +run_id, label
        +csv_path, frames_dir
        +info : run_info.json
    }

    class charts {
        <<module>>
        +stacked_bar_figure(matrix, types) Figure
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
        +setup(win) 트랙바·마우스
        +on_frame(frame, idx) 영상 기록
        +on_key(key, idx) s 저장
        +decorate(view) 안내 글자
        +save(idx) 폴더 경로
    }

    class SegmentRecorder {
        +write(frame)
        +cut() 조각 목록
        +concat(segments, out_path)
    }

    app *-- JobManager
    JobManager o-- Job
    app ..> runs
    runs ..> Run
    app ..> charts
    app ..> results_data
    RandomController --> RandomConveyor : 트랙바 값 · 부스러기
    RandomController *-- SegmentRecorder
```

- `app` 은 클래스가 아니라 **Dash 앱을 만드는 함수와 콜백 모음**이다. 콜백은 "이 입력이 바뀌면 이 출력을 다시 만든다"는 규칙이다.
  예를 들어 `update_results` 는 run·type·defect 선택이 바뀌면 요약·표·그래프를 다시 만든다.
- `RandomController` 는 `run_analysis(controller=…)` 로 들어가 메인 반복문의 정해진 자리(창 만든 직후, 프레임 읽은 직후,
  키 입력, 화면 보여 주기 직전)에서 불린다. 반복문 자체는 영상 파일 분석과 같다.

---

## 5. 프로그램 전체 흐름 (시퀀스 다이어그램)

사용자가 `python main.py` 를 실행해서 결과를 보기까지.

```mermaid
sequenceDiagram
    actor U as 사용자
    participant B as 브라우저 (Dash 화면)
    participant D as Dash 서버 (gui/app.py)
    participant J as 분석 프로세스 (main.py --no-results)
    participant P as run_analysis()
    participant F as results/ · random_saves/

    U->>D: python main.py
    D-->>B: 시작 화면 열기
    alt 기본 영상 분석
        U->>B: 버튼 클릭
    else 다른 영상 분석
        U->>B: 파일 올리기 또는 경로 입력
        B->>D: 파일 내용 → uploads/ 에 저장
    else 무작위 영상 분석
        U->>B: 버튼 클릭
    end
    D->>J: 프로세스 시작 (--video 영상 / --random)
    J->>P: run_analysis(영상 또는 RandomConveyor)
    loop 프레임마다 (6절)
        P->>F: 부품을 기록할 때 CSV 한 줄 + PNG 한 장
        P-->>U: OpenCV 분석 창 갱신
        opt 무작위 영상
            U->>P: 트랙바 / 좌클릭(부스러기) / s(저장)
            P->>F: s → random_saves/무작위영상_{날짜}/ (.mp4 .csv frames/)
        end
    end
    loop 0.8초마다
        B->>D: poll (끝났나?)
    end
    Note over P: 영상 끝 / q / 창 닫기
    P->>F: run_info.json
    J-->>D: 프로세스 종료
    D-->>B: 결과 화면 주소로 이동
    B->>D: update_results(run, type, defect)
    D->>F: CSV 읽기
    D-->>B: 표 + 사진(/files/…) + 막대그래프
    U->>B: type·defect 선택
    B->>D: update_results → 표·그래프 다시 만들기
```

`python main.py --video 영상.mp4` 또는 `--random` 으로 실행하면 시작 화면 없이 같은 프로세스에서 바로 분석하고,
끝나면 Dash 서버를 켜서 결과 화면을 연다.

**poll 이 "끝남"을 계속 알려 주는 이유:** Dash 는 같은 콜백의 응답이 늦게 도착하면 오래된 응답을 버린다.
서버가 "끝남"을 딱 한 번만 알려 주면 그 응답이 버려졌을 때 화면이 "분석 중"에 멈춘다(실제로 겪었다).
그래서 "이 분석은 결과 화면으로 넘겼다"는 표시를 브라우저 쪽(`dcc.Store`)에 두고, 브라우저가 받을 때까지 계속 알려 준다.

---

## 6. 한 프레임 처리 (시퀀스 다이어그램)

`run_analysis()` 의 반복문 한 바퀴. **이 그림이 프로그램의 심장**이다.

```mermaid
sequenceDiagram
    participant P as run_analysis()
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
    P->>P: imshow + waitKey (FPS 맞춰 기다림, q 확인)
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
| `pipeline.py` | `run_analysis` | 영상 경로 → `AnalysisResult` (+ CSV, PNG) | 함수 안에서 위 부품들을 만들고 버림 |

**"상태를 갖는다"가 왜 중요한가:** 벨트 위치, 마커 배율, 추적은 **여러 프레임을 기억**하기 때문에 한 프레임이
깜빡이거나 흔들려도 결과가 튀지 않는다. 반대로 검출(`PartSegmenter`)과 판정(`classify`)은 기억이 없는 함수처럼
동작하므로 따로 떼어 시험하기 쉽다.

### 무작위 영상 (inspector)

| 모듈 | 핵심 | 입력 → 출력 | 상태(기억)를 갖나? |
|---|---|---|---|
| `random_video.py` | `RandomConveyor` | 트랙바 값·클릭 → 프레임 (VideoCapture 와 같은 `read()`) | **예**: 벨트 위 부품·부스러기 위치 |
| `random_session.py` | `RandomController`, `SegmentRecorder`, `run_random` | 키·마우스·프레임 → 저장 폴더 | 예: 영상 조각 목록, 저장 목록 |

### gui (Dash 화면)

| 모듈 | 핵심 | 하는 일 |
|---|---|---|
| `app.py` | `create_app` | 시작 화면·결과 화면 레이아웃, 콜백(분석 시작, 진행 확인, 결과 갱신, 조건 초기화, 폴더 열기), 사진 주소 |
| `jobs.py` | `JobManager`, `Job` | 분석을 별도 프로세스로 띄우고, 끝났는지·성공했는지 알려 줌 |
| `runs.py` | `list_runs`, `load_run`, `Run` | `results/`, `random_saves/` 에서 분석 결과 목록 찾기 |
| `charts.py` | `stacked_bar_figure` | 종류별 막대, 결함별 세로 누적, 범례, 마우스 올림 설명 (plotly) |
| `results_data.py` | `load_records`, `filter_records`, `count_matrix` | 화면 없이 데이터만 다룸 (CSV 읽기, 거르기, 세기) — 버전 2 그대로 |
| `theme.py` | 색·순서 | 모든 화면이 같은 색과 순서를 쓰게 함 |

`results_data.py` 는 화면 라이브러리를 전혀 쓰지 않는다. **"데이터 다루기"와 "그리기"를 나눈 것**이라,
tkinter 에서 Dash 로 바꿀 때 이 파일은 한 줄도 고치지 않았다.

---

## 12. 코드 읽는 순서 추천

처음 읽는다면 아래 순서가 가장 덜 헷갈린다. 위의 그림을 옆에 띄워 두고 읽으면 좋다.

1. **`inspector/pipeline.py` 의 `run_analysis()`** — 6절 그림과 같이 보면서 전체 반복문을 먼저 파악한다.
2. **`inspector/models.py`** — `Detection`, `Track` 에 어떤 값이 들어 있는지 본다 (10절 표).
3. **`inspector/config.py`** — 기준값 이름과 주석을 훑는다. 이후 코드에서 `cfg.xxx` 가 나오면 여기서 찾는다.
4. **`inspector/segmenter.py`** — 7절 그림 순서대로 `binarize → detect → split_touching → measure`.
5. **`inspector/counter.py`** — 8절 상태 그림을 보며 `update()` 를 읽는다. 짝짓기 → 상승 엣지 → missed 처리.
6. **`inspector/classifier.py`** — 9절 판정 그림과 코드의 `if/elif` 가 1:1 로 대응한다.
7. **`inspector/belt.py`, `marker.py`, `geometry.py`** — 짧은 보조 부품들.
8. **`gui/app.py` → `gui/jobs.py` → `gui/runs.py`** — 5절 그림의 흐름대로.
9. **`inspector/random_video.py` → `inspector/random_session.py`** — 무작위 영상을 그리는 법, 트랙바·클릭·저장.
10. **`inspector/renderer.py`, `gui/charts.py`** — 그리기 코드. 동작 이해에는 필수가 아니다.

**고치고 싶을 때 어디를 보나**

| 하고 싶은 일 | 고칠 곳 |
|---|---|
| 기준값(임계값, 면적, 분류 기준) 바꾸기 | `inspector/config.py` 의 `Config` 만 |
| 새 불량 종류 추가 | `classifier.py` 판정 + `gui/theme.py` 의 `DEFECT_ORDER`, `DEFECT_COLORS` |
| 조회 조건 추가 (예: result 로 거르기) | `results_data.filter_records()` + `gui/app.py` 의 `results_page()`·`update_results()` |
| 무작위 영상의 부품 비율·불량 비율 | `inspector/random_video.py` 의 `PART_TYPES`, `DEFECT_PROB` |
| 트랙바 범위·기본값 | `inspector/random_session.py` 의 `TB_NOISE`, `TB_BLUR`, `TB_SPEED` |
| 저장 사진 모양 바꾸기 | `inspector/snapshot.py` 의 `save_snapshot()` |
| 다른 기준선 위치 | `Config.line_x` (문제지는 320 고정) |
