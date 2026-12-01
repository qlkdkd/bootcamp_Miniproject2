# -*- coding: utf-8 -*-
"""
gui 패키지 : 추가 요구사항의 화면(입력·분석·결과)을 PyQt5 로 담당한다.
(tkinter 판은 v2-gui, Dash 판은 v3-dash, 결과를 끝난 뒤 보여 주던 PyQt 판은 v3-qt 브랜치)

  main_window.py    메인 창 — 한 창 안에서 시작 → 분석(실시간 표·그래프) / 지난 결과 화면을 바꿔 가며 보여 줌
  start_page.py     시작 화면 ('기본 영상 분석' / '다른 영상 분석' / '무작위 영상 분석', 최근 결과)
  analysis_page.py  분석 화면 — 작업 스레드로 Analyzer.step() 실시간 재생, 기록 마친 부품을 바로 표·그래프에, 트랙바·클릭·저장
  results_view.py   조건 선택 + CSV 표·사진 + 그래프 묶음 — 분석 화면(부품마다 add_rows)과 지난 결과 화면이 같이 씀
  results_page.py   지난 결과 화면 (결과 선택 + 요약 + ResultsView)
  bar_chart.py      종류별 막대 + 결함별 세로 누적 막대그래프 (StackedBarChart, QPainter)
  images.py         numpy 이미지·PNG → QPixmap
  runs.py           results/, random_saves/ 에서 분석 결과(run) 목록 찾기
  results_data.py   CSV 읽기, 종류·결함 조건으로 거르기, 종류×결함 개수 세기
  theme.py          색·글꼴·종류/결함 순서 같은 화면 공통 값

영상 처리 자체는 inspector 패키지(기존 모듈 그대로) 와 inspector/pipeline.py 가 한다.
"""
