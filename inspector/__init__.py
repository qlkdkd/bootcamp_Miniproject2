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

실행은 프로젝트 폴더의 conveyor_inspector.py (메인 루프) 에서 한다.
"""
