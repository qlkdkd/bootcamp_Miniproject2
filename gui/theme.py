# -*- coding: utf-8 -*-
"""
화면 공통 값 모듈 : 글꼴, 색, 종류·결함의 표시 순서.

[결함 색을 정한 방법]
결함 종류는 '무엇인가(정체)'를 구분하는 색이므로 범주형(categorical) 색을 쓴다.
검증된 기본 범주형 팔레트의 1~4번 슬롯(파랑, 주황, 청록, 노랑)을 고정 순서로 붙였다.
  - 색은 '결함 종류'에 묶여 있고, 조건을 바꿔 막대가 줄어도 남은 막대의 색이 바뀌지 않는다.
  - 색만으로 구분하지 않도록 범례 + 막대 위 숫자 + 마우스 올림 설명 + 표(같은 데이터)를 같이 둔다.
"""

import tkinter.font as tkfont

TYPE_ORDER = ["DISC", "WASHER", "BLOCK", "ROD"]
DEFECT_ORDER = ["NONE", "BROKEN", "NO_HOLE", "OVERSIZE"]     # 누적 막대에서 아래 → 위 순서
ALL = "전체"

# 결함별 막대 색 (범주형 1~4번 슬롯, 고정)
DEFECT_COLORS = {
    "NONE": "#2a78d6",       # 파랑
    "BROKEN": "#eb6834",     # 주황
    "NO_HOLE": "#1baf7a",    # 청록
    "OVERSIZE": "#eda100",   # 노랑
}
# 막대 안에 글자를 쓸 때 글자색 (막대 색의 밝기에 따라 흰색 또는 거의 검정)
DEFECT_INK = {"NONE": "#ffffff", "BROKEN": "#ffffff", "NO_HOLE": "#1a1a19", "OVERSIZE": "#1a1a19"}

SURFACE = "#fcfcfb"          # 그래프·표 바탕
PANEL = "#f3f2ee"            # 바깥 바탕
GRID = "#e4e2dc"             # 눈금선 (흐리게)
TEXT = "#1a1a19"             # 본문 글자
TEXT_2 = "#5c5b55"           # 보조 글자
OK_INK = "#1f7a1f"           # 표의 OK 글자
NG_INK = "#c0392b"           # 표의 NG 글자
ACCENT = "#2a78d6"           # 버튼 강조


def fonts():
    """맑은 고딕을 기본으로 한 글꼴 묶음 (Tk 가 만들어진 뒤에 불러야 한다)."""
    family = "Malgun Gothic" if "Malgun Gothic" in tkfont.families() else "TkDefaultFont"
    return {
        "title": (family, 20, "bold"),
        "h2": (family, 13, "bold"),
        "body": (family, 10),
        "bold": (family, 10, "bold"),
        "small": (family, 9),
        "button": (family, 13, "bold"),
    }
