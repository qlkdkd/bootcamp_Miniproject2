# -*- coding: utf-8 -*-
"""
gui 패키지 : 추가 요구사항의 화면(입력·결과)을 Dash 로 담당한다. (tkinter 판은 v2-gui 브랜치)

  app.py            Dash 앱 — 시작 화면(기본/다른/무작위 영상 분석), 결과 화면(조건 선택 + 표 + 그래프), 콜백
  jobs.py           분석을 별도 프로세스로 띄우고 끝났는지 확인 (JobManager)
  runs.py           results/, random_saves/ 에서 분석 결과(run) 목록 찾기
  charts.py         종류별 막대 + 결함별 세로 누적 막대그래프 (plotly)
  results_data.py   CSV 읽기, 종류·결함 조건으로 거르기, 종류×결함 개수 세기
  theme.py          색·종류/결함 순서 같은 화면 공통 값
  assets/style.css  화면 스타일 (Dash 가 자동으로 불러옴)

영상 처리 자체는 inspector 패키지(기존 모듈 그대로) 와 inspector/pipeline.py 가 한다.
"""
