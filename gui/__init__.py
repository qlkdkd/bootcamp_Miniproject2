# -*- coding: utf-8 -*-
"""
gui 패키지 : 추가 요구사항(GUI 입력·결과 화면)을 담당한다. 표준 라이브러리 tkinter 만 쓴다.

  theme.py          글꼴·색·종류/결함 순서 같은 화면 공통 값
  results_data.py   CSV 읽기, 종류·결함 조건으로 거르기, 종류×결함 개수 세기
  images.py         저장한 PNG 를 tkinter 에 띄울 수 있는 크기로 줄이기
  bar_chart.py      종류별 막대 + 결함별 세로 누적 막대그래프 (StackedBarChart)
  results_table.py  CSV 표 + defect 열 옆 사진 열 (ResultsTable)
  results_window.py 결과 화면 (조건 선택 + 표 + 그래프, ResultsWindow)
  start_window.py   시작 화면 ('기본 영상 분석' / '다른 영상 분석', StartWindow)

영상 처리 자체는 inspector 패키지(기존 모듈 그대로) 와 inspector/pipeline.py 가 한다.
"""
