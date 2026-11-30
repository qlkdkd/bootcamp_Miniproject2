# -*- coding: utf-8 -*-
"""
inspector 패키지 : 컨베이어 실시간 검사·계수 프로그램의 기능별 모듈 모음.

  config.py      설정값(Config)과 교안 태그 표(LECTURES)
  models.py      데이터 구조(Detection, Track)
  geometry.py    측정 보조 함수(원 맞춤, 2차 모멘트 치수)
  belt.py        벨트 영역 찾기(BeltLocator)
  marker.py      기준 마커로 px→mm(MarkerCalibrator)
  segmenter.py   부품 검출·분리·측정(PartSegmenter)
  classifier.py  분류와 판정(classify)
  counter.py     추적과 기준선 통과 계수(CrossingCounter)
  csv_logger.py  CSV 기록(CsvLogger)
  renderer.py    화면 표시(Renderer)
  pipeline.py    메인 반복문 run_analysis() (영상 파일·무작위 영상 공통)
  snapshot.py    기록한 프레임 PNG 저장
  random_video.py    무작위 컨베이어 영상 그리기(RandomConveyor)  — 추가 요구사항 3
  random_session.py  트랙바·마우스·s 저장(RandomController), run_random() — 추가 요구사항 3

실행은 프로젝트 폴더의 main.py 에서 한다.
"""
