# -*- coding: utf-8 -*-
"""
gui 패키지 : 추가 요구사항의 화면(입력·분석·결과)을 PyQt5 로 담당한다.
(tkinter 판은 v2-gui 브랜치, Dash 판은 v3-dash 브랜치)

  main_window.py    메인 창 — 한 창 안에서 시작 → 분석 → 결과 화면을 바꿔 가며 보여 줌 (MainWindow, STYLE)
  start_page.py     시작 화면 ('기본 영상 분석' / '다른 영상 분석' / '무작위 영상 분석', 최근 결과)
  analysis_page.py  분석 화면 — 타이머로 Analyzer.step() 을 불러 실시간 재생, 무작위 영상 트랙바·클릭·저장
  results_page.py   결과 화면 (결과 선택 + 조건 선택 + CSV 표·사진 + 그래프)
  bar_chart.py      종류별 막대 + 결함별 세로 누적 막대그래프 (StackedBarChart, QPainter)
  images.py         numpy 이미지·PNG → QPixmap
  runs.py           results/, random_saves/ 에서 분석 결과(run) 목록 찾기
  results_data.py   CSV 읽기, 종류·결함 조건으로 거르기, 종류×결함 개수 세기
  theme.py          색·글꼴·종류/결함 순서 같은 화면 공통 값

영상 처리 자체는 inspector 패키지(기존 모듈 그대로) 와 inspector/pipeline.py 가 한다.
"""
