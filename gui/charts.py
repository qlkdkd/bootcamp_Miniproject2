# -*- coding: utf-8 -*-
"""
막대그래프 모듈 — 추가 요구사항(출력 4), plotly 로 그린다
  - stacked_bar_figure : 종류(type)마다 막대 하나, 막대 하나는 결함(defect)별로 세로로 쌓은 누적 막대그래프.

[그리는 규칙] (tkinter 판과 같음)
  - y 축은 개수 하나뿐. 눈금은 1·2·5 단위의 깔끔한 숫자로, 눈금선은 흐리게.
  - 쌓인 조각 사이에는 바탕색 틈을 둬서 조각끼리 구분한다(테두리선 대신).
  - 막대 맨 위에 합계, 조각 안에는 0 이 아닌 조각의 개수를 쓴다.
  - 범례는 위에 표시하고, 마우스를 조각에 올리면 '종류 · 결함: 개수' 설명이 뜬다.
  - 종류를 하나만 골랐으면 그 종류의 막대만, '전체'면 네 종류를 모두 그린다(0 개도 자리 유지).
  - 색은 결함 종류에 고정 (조건을 바꿔도 같은 결함은 같은 색).
"""

import math

import plotly.graph_objects as go

from .theme import DEFECT_COLORS, DEFECT_INK, DEFECT_ORDER, FONT_FAMILY, GRID, SURFACE, TEXT, TEXT_2


def nice_step(max_value, target_ticks=5):
    """최댓값을 보고 1·2·5·10… 중 눈금 간격을 고른다."""
    if max_value <= 0:
        return 1
    raw = max_value / target_ticks
    mag = 1
    while mag * 10 <= raw:
        mag *= 10
    for m in (1, 2, 5, 10):
        if m * mag >= raw:
            return m * mag
    return 10 * mag


def stacked_bar_figure(matrix, types, title="종류별 개수 (결함별 누적)"):
    """matrix = {종류: {결함: 개수}} 로 누적 막대그래프 Figure 를 만든다."""
    fig = go.Figure()
    for d in DEFECT_ORDER:
        vals = [matrix[t][d] for t in types]
        fig.add_bar(
            name=d, x=types, y=vals, marker=dict(color=DEFECT_COLORS[d], line=dict(color=SURFACE, width=2)),
            text=[str(v) if v else "" for v in vals], textposition="inside", insidetextanchor="middle",
            textfont=dict(color=DEFECT_INK[d], size=12),
            customdata=[d] * len(types),
            hovertemplate="%{x} · %{customdata}: %{y}개<extra></extra>",
        )
    totals = [sum(matrix[t].values()) for t in types]
    top = max(totals) if totals else 0
    step = nice_step(top)
    y_max = max(step, math.ceil(top * 1.12 / step) * step)          # 맨 위 합계 글자가 들어갈 여유
    if y_max - top < step * 0.3:
        y_max += step
    for t, total in zip(types, totals):                                    # 막대 맨 위 합계
        fig.add_annotation(x=t, y=total, text=f"<b>{total}</b>", showarrow=False, yshift=10,
                           font=dict(color=TEXT, size=13))
    fig.update_layout(
        title=dict(text=title, x=0, xanchor="left", font=dict(size=15, color=TEXT)),
        barmode="stack", bargap=0.38, plot_bgcolor=SURFACE, paper_bgcolor=SURFACE,
        font=dict(family=FONT_FAMILY, color=TEXT, size=12),
        legend=dict(orientation="h", x=0, xanchor="left", y=1.02, yanchor="bottom", traceorder="normal",
                    title=dict(text="defect ", font=dict(color=TEXT_2))),
        margin=dict(l=48, r=16, t=96, b=40), height=440,
        hoverlabel=dict(bgcolor="#1a1a19", font=dict(color="#ffffff", family=FONT_FAMILY)),
        uniformtext=dict(minsize=10, mode="hide"),
    )
    fig.update_xaxes(categoryorder="array", categoryarray=types, showgrid=False, linecolor=GRID,
                     tickfont=dict(size=13))
    fig.update_yaxes(range=[0, y_max], dtick=step, gridcolor=GRID, zeroline=True, zerolinecolor=GRID,
                     title=dict(text="개수", font=dict(color=TEXT_2)), rangemode="tozero")
    return fig
