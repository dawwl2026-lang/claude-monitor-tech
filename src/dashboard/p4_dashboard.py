"""
P4 Dashboard — 增强版（四主标签 + 系统信息子菜单 + 变化追踪）
Tab 1: 当前快照    — 含轴说明、标注 + 变化追踪横幅
Tab 2: 周度趋势    — 时间序列变化追踪
Tab 3: 信号分析    — 机会评分 + 四象限 + 分析报告（合并原 Tab 3 + Tab 5）
Tab 4: BTC 周期    — BTC 价格 + 减半周期阶段 + Dev/TVL 历史时序
系统信息（下拉菜单）:
  - 数据校验    — 多源交叉验证 + 人工核实指引
  - 信号评价    — 信号置信度 + 独立性分析 + 区分度 + 周期适用性
  - 风险提示    — 方法论局限性 + 认知偏差警示 + 历史教训
  - 数据接口    — JSON API 文档 + Agent 提示词 + 多面板架构蓝图
"""

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.config import ROOT, DIST_DIR, SCHEDULE_FILE

OUT_FILE = DIST_DIR / "p4_dashboard.html"
SCHEDULE = SCHEDULE_FILE

from src.dashboard.p4_analysis import run_analysis


# ── 工具 ──────────────────────────────────────────────────────

def get_schedule_str() -> tuple:
    if SCHEDULE.exists():
        info = json.loads(SCHEDULE.read_text())
        last = info.get("last_run", "尚未运行")
        nxt  = info.get("next_run", "未知")
    else:
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        next_run = now.replace(hour=8, minute=0, second=0, microsecond=0)
        if now.hour >= 8:
            next_run += timedelta(days=1)
        nxt = next_run.strftime("%Y-%m-%d %H:%M")
        last = now.strftime("%Y-%m-%d %H:%M")
    return last, nxt


AXIS_NOTE  = dict(title_font=dict(color="#aaa", size=12))
H_SPACING  = 0.12
V_SPACING  = 0.20

DARK = dict(
    paper_bgcolor="#0d1117",
    plot_bgcolor="#161b22",
    font=dict(color="#c9d1d9", size=13),
)

COLOR_UP   = "#3fb950"
COLOR_DOWN = "#f85149"
COLOR_BLUE = "#58a6ff"
COLOR_PURP = "#bc8cff"
COLOR_GOLD = "#e3b341"


def _add_caption(fig, col_idx: int, row_idx: int, text: str):
    """
    在对应子图下方添加'注：'说明，左对齐。
    自动从 figure layout 获取实际 vertical_spacing。
    """
    # 尝试读取实际的 vertical_spacing（make_subplots 不直接存储，从 yaxis domain 推算）
    vs = V_SPACING
    y1_domain = getattr(fig.layout, 'yaxis', None)
    y3_domain = getattr(fig.layout, 'yaxis3', None)
    if y1_domain and y3_domain:
        d1 = y1_domain.domain
        d3 = y3_domain.domain
        if d1 and d3:
            vs = d1[0] - d3[1]  # gap between row1 bottom and row2 top

    row_h = (1 - vs) / 2
    if row_idx == 1:
        y_paper = row_h + vs * 0.5
    else:
        y_paper = -0.06

    x_paper = 0.02 if col_idx == 1 else 0.55

    fig.add_annotation(
        x=x_paper, y=y_paper,
        xref="paper", yref="paper",
        text=f"注：{text}",
        showarrow=False,
        font=dict(color="#8b949e", size=10),
        xanchor="left",
        align="left",
    )


# ── Tab 1: 当前快照 ───────────────────────────────────────────

def build_tab1(gh_snap: pd.DataFrame, tvl_snap: pd.DataFrame, pro_snap: pd.DataFrame) -> str:
    """
    返回 HTML 字符串（4 个独立 go.Figure 用 CSS grid 拼成 2×2）。
    独立 figure 避免混合 Bar+Scatter 时 Plotly.js 对散点轴类型的错误推断。
    """
    DARK_BG = "#0d1117"

    def _apply_dark(fig, title, h=520):
        fig.update_layout(
            **DARK,
            height=h,
            showlegend=False,
            margin=dict(l=10, r=10, t=50, b=60),
            title=dict(text=title, font=dict(size=13, color="#c9d1d9")),
        )
        fig.update_xaxes(showgrid=True, gridcolor="#21262d",
                         tickfont=dict(size=11), title_font=dict(color="#aaa", size=11))
        fig.update_yaxes(showgrid=False,
                         tickfont=dict(size=11), title_font=dict(color="#aaa", size=11))

    def _html(fig):
        return fig.to_html(full_html=False, include_plotlyjs=False,
                           config={"responsive": True})

    def fmt_chg(v):
        return f"{v:+.1f}%" if pd.notna(v) else "N/A"

    # ── 图1: GitHub 提交量 ──────────────────────────────────────
    colors = [COLOR_UP if c >= 100 else COLOR_DOWN if c < 30 else COLOR_GOLD
              for c in gh_snap["commits_4w"].fillna(0)]
    fig1 = go.Figure(go.Bar(
        x=gh_snap["commits_4w"],
        y=gh_snap["repo_name"],
        orientation="h",
        marker_color=colors,
        text=[f"  {v:.0f}" for v in gh_snap["commits_4w"].fillna(0)],
        textposition="outside",
        textfont=dict(size=11),
        hovertemplate=(
            "<b>%{y}</b><br>近4周提交: <b>%{x}</b> 次<br>"
            "<i>越高说明开发团队越活跃，通常领先 TVL 变化 4~8 周</i><extra></extra>"
        ),
    ))
    fig1.update_xaxes(title_text="提交次数 | 绿色≥100次为高活跃")
    fig1.update_yaxes(title_text="协议")
    _apply_dark(fig1, "🔧 协议近4周提交量（代码开发活跃度）")

    # ── 图2: 链 TVL ─────────────────────────────────────────────
    tvl_snap = tvl_snap.sort_values("tvl_b", ascending=True).reset_index(drop=True)
    tvl_colors = [COLOR_UP if (d or 0) >= 0 else COLOR_DOWN
                  for d in tvl_snap["change_1d"].fillna(0)]
    tvl_hover = [
        (f"<b>{r['chain']}</b><br>TVL: ${r['tvl_b']:.2f}B<br>"
         f"24h变化: {fmt_chg(r.get('change_1d'))}<br>7d变化: {fmt_chg(r.get('change_7d'))}")
        for _, r in tvl_snap.iterrows()
    ]
    fig2 = go.Figure(go.Bar(
        x=tvl_snap["tvl_b"],
        y=tvl_snap["chain"],
        orientation="h",
        marker_color=tvl_colors,
        text=[f"  ${v:.1f}B ({fmt_chg(d)})"
              for v, d in zip(tvl_snap["tvl_b"], tvl_snap["change_1d"])],
        textposition="outside",
        textfont=dict(size=11),
        hovertext=tvl_hover,
        hoverinfo="text",
    ))
    fig2.update_xaxes(title_text="TVL（十亿美元）| 颜色：绿=24h上涨 红=下跌")
    fig2.update_yaxes(title_text="区块链")
    _apply_dark(fig2, "💰 各链 TVL（单位：十亿美元）")

    # ── 图3: 效率矩阵散点（Chart.js）──
    import json as _json
    gh_merged = gh_snap.copy()
    # 自动匹配：repo_name → TVL chain（名称一致的直接匹配）
    tvl_chains = set(tvl_snap["chain"].tolist())
    tvl_dict = tvl_snap.set_index("chain")["tvl_b"].to_dict()

    def _match_tvl(repo_name):
        # 直接名称匹配
        if repo_name in tvl_chains:
            return tvl_dict[repo_name]
        return None  # 无对应链级 TVL（如 Bitcoin/Aptos）

    gh_merged["tvl_b"] = gh_merged["repo_name"].apply(_match_tvl)
    gh_merged["has_tvl"] = gh_merged["tvl_b"].notna()
    gh_merged["tvl_b"] = gh_merged["tvl_b"].fillna(0)
    gh_data = gh_merged.reset_index(drop=True)
    _pal = ["#58a6ff","#3fb950","#e3b341","#bc8cff","#f85149",
            "#79c0ff","#56d364","#ffa657"]
    sc_x     = [float(v) for v in gh_data["contributors_total"].fillna(0)]
    sc_y     = [int(v)   for v in gh_data["commits_4w"].fillna(0)]
    sc_text  = gh_data["repo_name"].tolist()
    sc_color = [_pal[i % len(_pal)] for i in range(len(gh_data))]
    sc_size  = [float(max(10, min(40, v / 20))) for v in gh_data["contributors_total"].fillna(10)]
    sc_tvl   = [float(v) for v in gh_data["tvl_b"]]
    sc_has_tvl = gh_data["has_tvl"].tolist()
    import statistics as _stat
    med_x = _stat.median(sc_x)
    med_y = _stat.median(sc_y)
    x_pad = max((max(sc_x) - min(sc_x)) * 0.15, 60)
    y_pad = max((max(sc_y) - min(sc_y)) * 0.15, 25)
    x_min = round(min(sc_x) - x_pad, 1)
    x_max = round(max(sc_x) + x_pad, 1)
    y_min = round(max(0, min(sc_y) - y_pad), 1)
    y_max = round(max(sc_y) + y_pad, 1)
    # 构建每个点的数据 JSON
    _pts = [{"x": sc_x[i], "y": sc_y[i], "label": sc_text[i],
             "color": sc_color[i], "r": sc_size[i],
             "tvl": sc_tvl[i], "hasTvl": sc_has_tvl[i]}
            for i in range(len(sc_x))]
    scatter_html = f"""
<div class="cell" style="padding:8px 10px 4px;">
  <div style="color:#e6edf3;font-size:13px;font-weight:600;padding:2px 0 6px;">
    📊 开发活跃度 vs 贡献者规模（效率矩阵）
  </div>
  <div style="position:relative;height:455px;">
    <canvas id="scatter3_canvas"></canvas>
  </div>
  <script>
  (function(){{
    var pts = {_json.dumps(_pts)};
    var med_x = {med_x:.2f}, med_y = {med_y:.2f};
    var x_min = {x_min}, x_max = {x_max}, y_min = {y_min}, y_max = {y_max};

    var quadPlugin = {{
      id: 'quadBg',
      beforeDraw: function(chart) {{
        var ctx = chart.ctx;
        var ca = chart.chartArea;
        var sx = chart.scales.x, sy = chart.scales.y;
        var mx = sx.getPixelForValue(med_x);
        var my = sy.getPixelForValue(med_y);
        ctx.save();
        ctx.globalAlpha = 0.06;
        ctx.fillStyle = '#3fb950'; ctx.fillRect(mx, ca.top, ca.right-mx, my-ca.top);
        ctx.fillStyle = '#58a6ff'; ctx.fillRect(ca.left, ca.top, mx-ca.left, my-ca.top);
        ctx.fillStyle = '#e3b341'; ctx.fillRect(mx, my, ca.right-mx, ca.bottom-my);
        ctx.fillStyle = '#f85149'; ctx.fillRect(ca.left, my, mx-ca.left, ca.bottom-my);
        ctx.restore();
        ctx.save();
        ctx.setLineDash([5,5]); ctx.strokeStyle='#555'; ctx.lineWidth=1.5;
        ctx.beginPath(); ctx.moveTo(mx,ca.top); ctx.lineTo(mx,ca.bottom); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(ca.left,my); ctx.lineTo(ca.right,my); ctx.stroke();
        ctx.restore();
        ctx.save(); ctx.font='bold 11px sans-serif'; ctx.textBaseline='top';
        ctx.fillStyle='#3fb950'; ctx.textAlign='right';  ctx.fillText('高活跃',  ca.right-5,  ca.top+5);
        ctx.fillStyle='#58a6ff'; ctx.textAlign='left';   ctx.fillText('价值洼地', ca.left+5,  ca.top+5);
        ctx.fillStyle='#e3b341'; ctx.textAlign='right';  ctx.fillText('资本驱动', ca.right-5, my+5);
        ctx.fillStyle='#f85149'; ctx.textAlign='left';   ctx.fillText('观望',    ca.left+5,  my+5);
        ctx.restore();
      }}
    }};

    var labelPlugin = {{
      id: 'ptLabels',
      afterDraw: function(chart) {{
        var ctx = chart.ctx;
        chart.data.datasets.forEach(function(ds, di) {{
          var meta = chart.getDatasetMeta(di);
          if (meta.hidden) return;
          meta.data.forEach(function(pt) {{
            ctx.save();
            ctx.fillStyle = '#e6edf3';
            ctx.font = '11px sans-serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'bottom';
            ctx.fillText(ds.label, pt.x, pt.y - ds.pointRadius - 4);
            ctx.restore();
          }});
        }});
      }}
    }};

    var canvas = document.getElementById('scatter3_canvas');
    new Chart(canvas, {{
      type: 'scatter',
      data: {{
        datasets: pts.map(function(p) {{
          return {{
            label: p.label,
            data: [{{x: p.x, y: p.y}}],
            backgroundColor: p.color + 'cc',
            borderColor: '#30363d',
            borderWidth: 1,
            pointRadius: p.r,
            pointHoverRadius: p.r + 3,
          }};
        }})
      }},
      options: {{
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        plugins: {{
          legend: {{display: false}},
          tooltip: {{
            callbacks: {{
              title: function(items) {{ return items[0].dataset.label; }},
              label: function(item) {{
                var p = pts[item.datasetIndex];
                var tvlStr = p.hasTvl ? ('TVL: $' + p.tvl.toFixed(2) + 'B') : 'TVL: 无链级DeFi TVL';
                return ['贡献者总数: ' + p.x, '近4周提交: ' + p.y, tvlStr];
              }}
            }}
          }}
        }},
        scales: {{
          x: {{
            type: 'linear', min: x_min, max: x_max,
            grid: {{color: '#21262d'}},
            ticks: {{color: '#c9d1d9', font: {{size: 10}}}},
            title: {{display: true, text: '历史贡献者总数（生态积累深度）', color: '#aaa', font: {{size: 10}}}}
          }},
          y: {{
            type: 'linear', min: y_min, max: y_max,
            grid: {{color: '#21262d'}},
            ticks: {{color: '#c9d1d9', font: {{size: 10}}}},
            title: {{display: true, text: '近4周提交次数（当前开发强度）', color: '#aaa', font: {{size: 10}}}}
          }}
        }}
      }},
      plugins: [quadPlugin, labelPlugin]
    }});
  }})();
  </script>
  <div class="chart-caption">注：右上=贡献者多且活跃，属最优基本面 | 中位线分割四象限</div>
</div>"""

    # ── 图4: Top20协议TVL ────────────────────────────────────────
    if pro_snap.empty or "tvl_b" not in pro_snap.columns:
        fig4 = go.Figure()
        fig4.add_annotation(
            text="协议数据尚未采集<br>请先运行数据采集",
            xref="paper", yref="paper", x=0.5, y=0.5,
            showarrow=False, font=dict(size=16, color="#8b949e"),
        )
        _apply_dark(fig4, "🏆 Top 20 协议 TVL 排名", h=400)
    else:
        pro_snap = pro_snap.head(20).sort_values("tvl_b", ascending=True).reset_index(drop=True)
        fig4_h = max(400, len(pro_snap) * 28 + 80)
        pro_colors = [COLOR_UP if (d or 0) >= 0 else COLOR_DOWN
                      for d in pro_snap["change_1d"].fillna(0)]
        pro_hover = [
            (f"<b>{r['protocol']}</b><br>TVL: ${r['tvl_b']:.2f}B<br>"
             f"24h变化: {fmt_chg(r.get('change_1d'))}<br>类别: {r.get('category','')}")
            for _, r in pro_snap.iterrows()
        ]
        fig4 = go.Figure(go.Bar(
            x=pro_snap["tvl_b"],
            y=pro_snap["protocol"],
            orientation="h",
            marker_color=pro_colors,
            text=[f"  ${v:.1f}B" for v in pro_snap["tvl_b"]],
            textposition="outside",
            textfont=dict(size=11),
            hovertext=pro_hover,
            hoverinfo="text",
        ))
        fig4.update_xaxes(title_text="TVL（十亿美元）| 协议TVL反映各DeFi产品资本分布")
        fig4.update_yaxes(title_text="")
        _apply_dark(fig4, "🏆 Top 20 协议 TVL 排名", h=fig4_h)
        fig4.update_layout(margin=dict(l=130, r=10, t=50, b=60))

    # ── 组合成完整 HTML ──────────────────────────────────────────
    # 从 Plotly 自身 to_html 提取正确的 CDN script 标签（Python 包版本 ≠ JS 版本）
    import re as _re
    _cdn_html = go.Figure().to_html(include_plotlyjs="cdn", full_html=True)
    _script_m = _re.search(r'<script[^>]+src="https://cdn\.plot\.ly/[^"]+"[^>]*></script>', _cdn_html)
    plotly_js = _script_m.group() if _script_m else '<script src="https://cdn.plot.ly/plotly-latest.min.js"></script>'
    return f"""<!DOCTYPE html>
<html lang="zh"><head><meta charset="UTF-8">
{plotly_js}
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
body{{margin:0;background:{DARK_BG};font-family:'Segoe UI',system-ui,sans-serif;}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px;padding:16px 20px;}}
.cell{{background:#161b22;border-radius:8px;overflow:hidden;border:1px solid #30363d;
       box-shadow:0 1px 3px rgba(0,0,0,0.3);transition:box-shadow 0.25s ease,transform 0.25s ease;}}
.cell:hover{{box-shadow:0 4px 12px rgba(0,0,0,0.4);transform:translateY(-1px);}}
.chart-caption{{font-size:11px;color:#8b949e;padding:6px 10px 8px;border-top:1px solid #21262d;background:rgba(22,27,34,0.5);}}
@media (max-width:900px){{.grid{{grid-template-columns:1fr;}}}}
</style></head>
<body>
<div style="text-align:center;padding:14px 0 4px;">
  <div style="color:#e6edf3;font-size:16px;font-weight:700;letter-spacing:-0.3px;">📡 P4 当前快照 — 开发者活动 &amp; TVL</div>
  <div style="color:#6e7681;font-size:11px;margin-top:3px;">数据来源：GitHub API + DeFiLlama + CoinGecko｜每日 08:00 UTC 更新</div>
</div>
<div class="grid">
  <div class="cell">{_html(fig1)}<div class="chart-caption">注：绿色≥100次为高活跃，通常领先TVL 4~8周</div></div>
  <div class="cell">{_html(fig2)}<div class="chart-caption">注：数值越大代表该链锁定的资本总量越多</div></div>
  {scatter_html}
  <div class="cell">{_html(fig4)}<div class="chart-caption">注：颜色绿=24h上涨，红=下跌</div></div>
</div>
</body></html>"""


# ── Tab 2: 周度趋势 ───────────────────────────────────────────

def build_tab2(gh_hist: pd.DataFrame, tvl_hist: pd.DataFrame) -> go.Figure:
    # 去重：每条链/协议每天只保留最新一条，避免同日多次采集导致折线回折
    tvl_plot = tvl_hist.copy()
    tvl_plot["date"] = tvl_plot["ts"].dt.date
    tvl_plot = tvl_plot.sort_values("ts").groupby(["chain", "date"]).last().reset_index()

    gh_plot = gh_hist.copy()
    gh_plot["date"] = gh_plot["ts"].dt.date
    gh_plot = gh_plot.sort_values("ts").groupby(["repo_name", "date"]).last().reset_index()

    chains    = tvl_plot["chain"].unique().tolist()
    protocols = gh_plot["repo_name"].unique().tolist()

    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=[
            "📈 各链 TVL 历史趋势（变化指数，初始=100）",
            "🔧 协议开发活跃度历史趋势（变化指数，初始=100）",
            "📊 TVL 周度变化率（%）",
            "📉 开发活跃度周度绝对变化量",
        ],
        vertical_spacing=V_SPACING,
        horizontal_spacing=H_SPACING,
    )

    palette = ["#58a6ff","#3fb950","#e3b341","#bc8cff","#f85149",
               "#79c0ff","#56d364","#ffa657","#d2a8ff","#ff7b72"]

    for i, chain in enumerate(chains):
        sub = tvl_plot[tvl_plot["chain"] == chain].sort_values("ts")
        if len(sub) < 1:
            continue
        base = sub["tvl_b"].iloc[0]
        y_idx = (sub["tvl_b"] / base * 100) if base > 0 else sub["tvl_b"]
        fig.add_trace(go.Scatter(
            x=sub["ts"], y=y_idx,
            name=chain,
            legendgroup=f"tvl_{chain}",
            line=dict(color=palette[i % len(palette)], width=2),
            mode="lines+markers",
            customdata=sub[["tvl_b"]].values,
            hovertemplate=(
                f"<b>{chain}</b><br>"
                "日期: %{x|%m-%d}<br>"
                "TVL指数: %{y:.1f}<br>"
                "实际TVL: $%{customdata[0]:.2f}B"
                "<extra></extra>"
            ),
        ), row=1, col=1)
    fig.update_xaxes(title_text="", row=1, col=1, **AXIS_NOTE)
    # 固定 Y 轴范围使各链小幅涨跌清晰可见（不被拉平）
    all_idx = []
    for chain in chains:
        sub = tvl_plot[tvl_plot["chain"] == chain]
        base = sub["tvl_b"].iloc[0]
        if base > 0:
            all_idx.extend((sub["tvl_b"] / base * 100).tolist())
    if all_idx:
        y_min = max(0, min(all_idx) - 5)
        y_max = max(all_idx) + 5
    else:
        y_min, y_max = 70, 130
    fig.update_yaxes(
        title_text="TVL变化指数（初始=100）| 各链涨跌幅对比",
        range=[y_min, y_max], row=1, col=1, **AXIS_NOTE,
    )
    fig.add_hline(y=100, line_dash="dot", line_color="#555", row=1, col=1)

    # GitHub 图：用对数轴+绝对提交量，避免 Solana 大幅波动压缩其他协议
    for i, proto in enumerate(protocols):
        sub = gh_plot[gh_plot["repo_name"] == proto].sort_values("ts")
        if len(sub) < 1:
            continue
        # 0 值替换为 NaN（对数轴不支持 0）
        y_raw = sub["commits_4w"].replace(0, float("nan"))
        fig.add_trace(go.Scatter(
            x=sub["ts"], y=y_raw,
            name=proto,
            legendgroup=f"gh_{proto}",
            showlegend=False,          # 颜色与 TVL 图一致，图例只显示一份
            line=dict(color=palette[i % len(palette)], width=2),
            mode="lines+markers",
            hovertemplate=(
                f"<b>{proto}</b><br>"
                "日期: %{x|%m-%d}<br>"
                "近4周提交: %{y:.0f}次"
                "<extra></extra>"
            ),
        ), row=1, col=2)
    fig.update_xaxes(title_text="", row=1, col=2, **AXIS_NOTE)
    fig.update_yaxes(
        title_text="近4周提交次数（对数轴）| 各协议趋势可对比",
        type="log", row=1, col=2, **AXIS_NOTE,
    )

    # 用去重后的日线数据（tvl_plot/gh_plot）重算周差，避免同天多条记录导致差值为0
    def day_delta_tvl(grp):
        grp = grp.sort_values("date")
        if len(grp) >= 2:
            curr, prev = grp["tvl_b"].iloc[-1], grp["tvl_b"].iloc[-2]
            pct = (curr - prev) / abs(prev) * 100 if prev else 0
        else:
            pct = float("nan")
        return pd.Series({"chain": grp["chain"].iloc[-1], "delta_pct": round(pct, 2)})

    tvl_bar = tvl_plot.groupby("chain", group_keys=False).apply(day_delta_tvl).reset_index(drop=True)
    bar_colors = [COLOR_UP if (v or 0) >= 0 else COLOR_DOWN
                  for v in tvl_bar["delta_pct"].fillna(0)]
    fig.add_trace(go.Bar(
        x=tvl_bar["chain"],
        y=tvl_bar["delta_pct"],
        marker_color=bar_colors,
        showlegend=False,
        text=[f"{v:+.2f}%" if pd.notna(v) else "首次" for v in tvl_bar["delta_pct"]],
        textposition="outside",
        textfont=dict(size=12),
        hovertemplate="<b>%{x}</b><br>TVL周度变化率: %{y:.2f}%<extra></extra>",
    ), row=2, col=1)
    fig.update_xaxes(title_text="区块链 | 正值=TVL增长 负值=TVL下降", row=2, col=1, **AXIS_NOTE)
    fig.update_yaxes(title_text="周度变化率（%）", row=2, col=1, **AXIS_NOTE)
    fig.add_hline(y=0, line_dash="dash", line_color="#444", row=2, col=1)

    def day_delta_gh(grp):
        grp = grp.sort_values("date")
        if len(grp) >= 2:
            curr, prev = grp["commits_4w"].iloc[-1], grp["commits_4w"].iloc[-2]
            delta = int(curr) - int(prev)
        else:
            delta = float("nan")
        return pd.Series({"repo_name": grp["repo_name"].iloc[-1], "delta_abs": delta,
                          "commits_4w": grp["commits_4w"].iloc[-1]})

    gh_bar = gh_plot.groupby("repo_name", group_keys=False).apply(day_delta_gh).reset_index(drop=True)
    gh_colors = [COLOR_UP if (v or 0) >= 0 else COLOR_DOWN
                 for v in gh_bar["delta_abs"].fillna(0)]
    fig.add_trace(go.Bar(
        x=gh_bar["repo_name"],
        y=gh_bar["delta_abs"],
        marker_color=gh_colors,
        showlegend=False,
        text=[f"{v:+.0f}" if pd.notna(v) else "首次" for v in gh_bar["delta_abs"]],
        textposition="outside",
        textfont=dict(size=12),
        hovertemplate="<b>%{x}</b><br>提交量变化: %{y:+.0f}<extra></extra>",
    ), row=2, col=2)
    fig.update_xaxes(title_text="协议 | 正值=开发加速 负值=降温", row=2, col=2, **AXIS_NOTE)
    fig.update_yaxes(title_text="近4周提交量 vs 上周（绝对变化）", row=2, col=2, **AXIS_NOTE)
    fig.add_hline(y=0, line_dash="dash", line_color="#444", row=2, col=2)

    fig.update_layout(
        **DARK,
        height=1100,
        showlegend=True,
        legend=dict(
            bgcolor="#161b22", bordercolor="#30363d", borderwidth=1, font_size=11,
            orientation="h", x=0.5, xanchor="center", y=0.535, yanchor="top",
            itemwidth=80, traceorder="normal", entrywidth=100, entrywidthmode="pixels",
        ),
        margin=dict(t=60),
        title=dict(text="📈 P4 周度趋势 — 时序变化追踪", font=dict(size=16)),
    )
    fig.update_annotations(font_size=14)
    fig.update_xaxes(showgrid=True, gridcolor="#21262d", tickfont=dict(size=12))
    fig.update_yaxes(showgrid=True, gridcolor="#21262d", tickfont=dict(size=12))

    _add_caption(fig, 1, 1, "各链以初始TVL为100，Y轴压缩放大，小涨跌清晰可见")
    _add_caption(fig, 2, 1, "对数轴使高低活跃协议均可见，0提交记录显示为断点")
    _add_caption(fig, 1, 2, "正值=本周TVL增长，负值=资本流出")
    _add_caption(fig, 2, 2, "正值=开发提速，负值=开发降温")
    # 图1/图2 注释下移到 y=0.44，避免与图例（y≈0.575~0.53）重叠
    fig.for_each_annotation(
        lambda a: a.update(y=0.43) if a.yref == "paper" and abs(a.y - 0.50) < 0.02 else None
    )
    return fig


# ── Tab 3: 投资信号 ───────────────────────────────────────────

def build_tab3(scores: pd.DataFrame, report: str) -> go.Figure:
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=[
            "🎯 综合机会评分",
            "🔲 四象限分析：开发动量 vs TVL动量",
            "⚡ 先导信号层级",
            "📋 分项评分拆解（Top 6）",
        ],
        vertical_spacing=0.24,  # 比全局 V_SPACING 更大，给标题更多空间
        horizontal_spacing=H_SPACING,
    )

    # --- 图1: 机会评分条形图 ---
    score_colors = [
        COLOR_UP if s >= 60 else COLOR_GOLD if s >= 40 else COLOR_DOWN
        for s in scores["opportunity_score"]
    ]
    fig.add_trace(go.Bar(
        x=scores["opportunity_score"],
        y=scores["name"],
        orientation="h",
        marker_color=score_colors,
        text=[f" {s:.0f}分 {q}" for s, q in zip(scores["opportunity_score"], scores["quadrant"])],
        textposition="outside",
        textfont=dict(size=11),
        cliponaxis=False,
        hovertemplate=(
            "<b>%{y}</b><br>综合评分: %{x:.0f}/100<br>"
            "计算方式: TVL动量×40% + 开发活跃度×30% + 资本效率×30%<extra></extra>"
        ),
    ), row=1, col=1)
    fig.update_xaxes(
        title_text="综合评分 | 绿色≥60优先关注 黄色40~59次要关注",
        range=[0, 120], row=1, col=1, **AXIS_NOTE,
    )
    fig.update_yaxes(title_text="", row=1, col=1, **AXIS_NOTE)
    for xv, color, dash, label in [
        (60, COLOR_UP,   "dash", "优先线(60)"),
        (40, COLOR_GOLD, "dot",  "关注线(40)"),
    ]:
        fig.add_shape(
            type="line", x0=xv, x1=xv, y0=0, y1=1,
            xref="x", yref="y domain",
            line=dict(dash=dash, color=color, width=1.5),
        )
        fig.add_annotation(
            x=xv, y=1.0, xref="x", yref="y domain",
            text=label, font=dict(color=color, size=10),
            showarrow=False, xanchor="center", yanchor="bottom",
        )

    # --- 图2: 四象限散点 ---
    # 使用归一化坐标（0-100百分位），避免极端值导致分布失真
    x_raw = scores["change_7d"].fillna(0)
    y_raw = scores["commits_4w"].fillna(0)
    med_x_raw = float(x_raw.median())
    med_y_raw = float(y_raw.median())

    # 归一化到 0-100 范围，保持相对位置但均匀分布
    x_rank = x_raw.rank(method="average")
    y_rank = y_raw.rank(method="average")
    n = len(scores)
    x_norm = (x_rank - 1) / max(n - 1, 1) * 100
    y_norm = (y_rank - 1) / max(n - 1, 1) * 100
    med_x_norm = 50.0  # 归一化后中位线固定在 50
    med_y_norm = 50.0

    # 着色：基于原始数据的象限判定（与 p4_analysis 一致）
    def _quad_color(x_raw_val, y_raw_val):
        if x_raw_val >= med_x_raw and y_raw_val >= med_y_raw: return COLOR_UP
        if x_raw_val <  med_x_raw and y_raw_val >= med_y_raw: return COLOR_BLUE
        if x_raw_val >= med_x_raw and y_raw_val <  med_y_raw: return COLOR_GOLD
        return COLOR_DOWN
    point_colors = [_quad_color(x, y) for x, y in zip(x_raw, y_raw)]

    # 构建 hover 文字显示原始值
    hover_texts = [
        f"<b>{name}</b><br>"
        f"TVL 7d变化: {x:+.1f}%<br>"
        f"近4周提交: {int(y)}<br>"
        f"象限: {q}<extra></extra>"
        for name, x, y, q in zip(scores["name"], x_raw, y_raw, scores["quadrant"])
    ]

    fig.add_trace(go.Scatter(
        x=x_norm,
        y=y_norm,
        mode="markers+text",
        name="各链分布",
        marker=dict(
            size=22,
            color=point_colors,
            opacity=0.9,
            line=dict(width=2, color="#ffffff"),
        ),
        text=scores["name"],
        textposition="top center",
        textfont=dict(size=11, color="#e6edf3"),
        hovertemplate="%{customdata}<extra></extra>",
        customdata=hover_texts,
    ), row=1, col=2)

    # 象限分割线（固定在50）
    fig.add_shape(
        type="line", x0=50, x1=50, y0=-5, y1=105,
        xref="x2", yref="y2",
        line=dict(dash="dash", color="#555", width=1.5),
    )
    fig.add_shape(
        type="line", x0=-5, x1=105, y0=50, y1=50,
        xref="x2", yref="y2",
        line=dict(dash="dash", color="#555", width=1.5),
    )

    # 四个象限背景色块（半透明）
    quad_bg = [
        (50, 100, 50, 100, COLOR_UP,   "🟢 强势增长"),   # 右上
        (0,  50,  50, 100, COLOR_BLUE,  "🔵 价值洼地"),   # 左上
        (50, 100, 0,  50,  COLOR_GOLD,  "🟡 资本驱动"),   # 右下
        (0,  50,  0,  50,  COLOR_DOWN,  "🔴 观望区间"),   # 左下
    ]
    for x0, x1, y0, y1, color, label in quad_bg:
        fig.add_shape(
            type="rect", x0=x0, x1=x1, y0=y0, y1=y1,
            xref="x2", yref="y2",
            fillcolor=color, opacity=0.06,
            line=dict(width=0),
        )
        # 象限标签放在角落，避免覆盖数据点
        lx = x0 + 4 if x0 == 0 else x1 - 4
        ly = y1 - 3 if y1 == 100 else y0 + 3
        xa = "left" if x0 == 0 else "right"
        ya = "top" if y1 == 100 else "bottom"
        chains_in_q = scores[scores["quadrant"] == label]["name"].tolist()
        chain_str = "、".join(chains_in_q) if chains_in_q else "—"
        fig.add_annotation(
            x=lx, y=ly, xref="x2", yref="y2",
            text=f"<b>{label}</b><br><span style='font-size:10px'>{chain_str}</span>",
            showarrow=False,
            font=dict(color=color, size=11),
            bgcolor="rgba(13,17,23,0.8)",
            borderpad=5,
            xanchor=xa, yanchor=ya,
        )

    fig.update_xaxes(
        title_text="← TVL 下降 | TVL 7日变化率（百分位） | TVL 上升 →",
        range=[-8, 108], row=1, col=2, showticklabels=False, **AXIS_NOTE,
    )
    fig.update_yaxes(
        title_text="← 低开发 | 近4周提交量（百分位） | 高开发 →",
        range=[-8, 108], row=1, col=2, showticklabels=False, **AXIS_NOTE,
    )

    # --- 图3: 先导信号链路漏斗图 ---
    funnel_labels = [
        "开发者活动（P4）",
        "TVL变化（P4/P1）",
        "链上资金流（P1）",
        "衍生品定价（P2）",
        "搜索/情绪（P3）",
        "代币价格",
    ]
    funnel_weights = [100, 80, 65, 50, 35, 20]
    funnel_lead = ["领先 6~12 周", "领先 2~4 周", "领先 1~2 周", "领先 0~1 周", "同步/滞后", "结果"]
    fig.add_trace(go.Funnel(
        y=funnel_labels,
        x=funnel_weights,
        textinfo="text",
        text=[
            f"<b>{lbl}</b>  —  权重 {w}%  |  {lead}"
            for lbl, w, lead in zip(funnel_labels, funnel_weights, funnel_lead)
        ],
        textposition="inside",
        textfont=dict(size=12, color="#ffffff"),
        hovertemplate=(
            "<b>%{label}</b><br>"
            "信号权重: %{x}%<br>"
            "<i>漏斗越宽=越上游=领先时间越长</i><extra></extra>"
        ),
        marker=dict(color=[COLOR_UP, COLOR_BLUE, COLOR_PURP, COLOR_GOLD, "#f0883e", COLOR_DOWN]),
    ), row=2, col=1)
    fig.update_xaxes(title_text="相对先导权重（越宽=越早期信号）", row=2, col=1, **AXIS_NOTE)

    # --- 图4: 分项评分条形 ---
    score_detail = scores.head(6).copy()
    metrics  = ["tvl_momentum", "dev_score", "efficiency_score"]
    labels   = ["TVL动量（40%）", "开发活跃度（30%）", "资本效率（30%）"]
    colors_d = [COLOR_UP, COLOR_BLUE, COLOR_PURP]
    for col, label, color in zip(metrics, labels, colors_d):
        fig.add_trace(go.Bar(
            x=score_detail["name"],
            y=score_detail[col],
            name=label,
            marker_color=color,
            opacity=0.8,
            hovertemplate=f"<b>%{{x}}</b><br>{label}: %{{y:.1f}}<extra></extra>",
        ), row=2, col=2)
    fig.update_xaxes(title_text="协议/链 | 每链三柱对应三个评分维度", row=2, col=2, **AXIS_NOTE)
    fig.update_yaxes(title_text="分项得分（0-100）", row=2, col=2, **AXIS_NOTE)

    fig.update_layout(
        **DARK,
        barmode="group",
        height=1100,
        showlegend=True,
        legend=dict(bgcolor="#161b22", bordercolor="#30363d", borderwidth=1, font_size=11),
        title=dict(text="📊 P4 信号分析 — 先导指标与链上活跃度评分",
                   font=dict(size=16), y=0.98, yanchor="top"),
        margin=dict(t=80),
    )
    # 只调整子图标题大小（subplot_titles 由 make_subplots 创建，yref="paper"）
    for ann in fig.layout.annotations:
        if ann.yref == "paper" and not ann.text.startswith("注："):
            ann.font.size = 13
    fig.update_xaxes(showgrid=True, gridcolor="#21262d", tickfont=dict(size=11))
    fig.update_yaxes(showgrid=True, gridcolor="#21262d", tickfont=dict(size=11))

    _add_caption(fig, 1, 1, "绿≥60分为优先布局目标")
    _add_caption(fig, 2, 1, "归一化百分位坐标，中线=中位数，颜色=象限")
    _add_caption(fig, 1, 2, "漏斗越宽代表该信号领先市场时间越长")
    _add_caption(fig, 2, 2, "三色柱拆解综合评分的三个维度得分（0-100）")
    return fig


# ── Tab 4: BTC 周期 + Dev/TVL 历史时序 ─────────────────────────

def build_tab4(cycle_info: dict) -> go.Figure:
    """
    BTC 减半周期页面：3 行布局
    Row 1: BTC 价格历史（对数轴）+ 减半竖线 + 周期阶段色带
    Row 2: 开发者活跃度历史 + TVL 历史（双 Y 轴）
    Row 3: 周期进度指示器
    """
    from src.dashboard.btc_cycle import (
        load_btc_monthly_history, load_dev_monthly_history,
        load_tvl_monthly_history, HALVING_DATES, CYCLE_PHASES,
        get_adjusted_weights, get_phase_date_ranges,
    )
    import numpy as np

    # load_* 已内置自动校准 + 会话缓存，直接调用即可
    btc_hist = load_btc_monthly_history()
    dev_hist = load_dev_monthly_history()
    tvl_hist = load_tvl_monthly_history()

    fig = make_subplots(
        rows=3, cols=1,
        row_heights=[0.45, 0.35, 0.20],
        subplot_titles=[
            "₿ BTC 价格历史（对数轴）— 减半周期标注",
            "👨‍💻 开发者活跃度 & 💰 DeFi TVL 历史趋势",
            "📊 当前周期进度",
        ],
        vertical_spacing=0.10,
        specs=[[{"secondary_y": False}],
               [{"secondary_y": True}],
               [{"secondary_y": False}]],
    )

    # ── Row 1: BTC 价格 ──
    fig.add_trace(go.Scatter(
        x=btc_hist["ts"], y=btc_hist["price_usd"],
        mode="lines",
        name="BTC/USD",
        line=dict(color="#f7931a", width=2),
        hovertemplate="日期: %{x|%Y-%m}<br>价格: $%{y:,.0f}<extra></extra>",
    ), row=1, col=1)

    # 减半竖线
    halving_labels = ["1st 减半", "2nd 减半", "3rd 减半", "4th 减半"]
    halving_colors = ["#58a6ff", "#3fb950", "#e3b341", "#f85149"]
    for i, hd in enumerate(HALVING_DATES):
        hd_naive = hd.replace(tzinfo=None)
        fig.add_vline(
            x=hd_naive, line_dash="dash",
            line_color=halving_colors[i], line_width=1.5,
            row=1, col=1,
        )
        fig.add_annotation(
            x=hd_naive, y=1.02, yref="y domain",
            text=f"{halving_labels[i]}<br>{hd.strftime('%Y.%m')}",
            showarrow=False,
            font=dict(color=halving_colors[i], size=10),
            xanchor="center",
            row=1, col=1,
        )

    fig.update_yaxes(type="log", title_text="BTC 价格（USD，对数轴）", row=1, col=1, **AXIS_NOTE)
    fig.update_xaxes(title_text="", row=1, col=1, **AXIS_NOTE)

    # ── Row 2: Dev + TVL 双 Y 轴 ──
    fig.add_trace(go.Scatter(
        x=dev_hist["ts"], y=dev_hist["monthly_active_devs"],
        mode="lines+markers",
        name="月活开发者",
        line=dict(color=COLOR_BLUE, width=2),
        marker=dict(size=3),
        hovertemplate="日期: %{x|%Y-%m}<br>月活开发者: %{y:,}<extra></extra>",
    ), row=2, col=1, secondary_y=False)

    fig.add_trace(go.Scatter(
        x=tvl_hist["ts"], y=tvl_hist["tvl_billion"],
        mode="lines+markers",
        name="DeFi TVL ($B)",
        line=dict(color=COLOR_UP, width=2),
        marker=dict(size=3),
        hovertemplate="日期: %{x|%Y-%m}<br>TVL: $%{y:.1f}B<extra></extra>",
    ), row=2, col=1, secondary_y=True)

    # 减半竖线（Row 2）
    for i, hd in enumerate(HALVING_DATES):
        hd_naive = hd.replace(tzinfo=None)
        fig.add_vline(
            x=hd_naive, line_dash="dot",
            line_color=halving_colors[i], line_width=1, opacity=0.5,
            row=2, col=1,
        )

    fig.update_yaxes(title_text="月活开发者数", row=2, col=1, secondary_y=False, **AXIS_NOTE)
    fig.update_yaxes(title_text="DeFi TVL（十亿美元）", row=2, col=1, secondary_y=True, **AXIS_NOTE)
    fig.update_xaxes(title_text="", row=2, col=1, **AXIS_NOTE)

    # ── Row 3: 周期进度指示器 ──
    progress = cycle_info["progress_pct"]
    phase_colors = {
        "Post-Halving Buildup": "#3fb950",
        "Main Bull Run": "#58a6ff",
        "Distribution & Correction": "#e3b341",
        "Bear Market Bottom": "#f85149",
        "Recovery & Accumulation": "#bc8cff",
        "Pre-Halving Rally": "#6e7681",
    }

    # 画每个阶段色块（附带日期区间）
    phase_dates = get_phase_date_ranges(cycle_info)
    for pd_info in phase_dates:
        start_pct = pd_info["start_pct"]
        end_pct = pd_info["end_pct"]
        phase_en = pd_info["phase_en"]
        phase_cn = pd_info["phase_cn"]
        s_date = pd_info["start_date"].strftime("%Y-%m-%d")
        e_date = pd_info["end_date"].strftime("%Y-%m-%d")
        hover = (
            f"{phase_cn} ({start_pct*100:.0f}%~{end_pct*100:.0f}%)<br>"
            f"{s_date} ~ {e_date}"
            f"<extra></extra>"
        )
        # 色块内文字：阶段名 + 简短日期
        s_short = pd_info["start_date"].strftime("%y.%m")
        e_short = pd_info["end_date"].strftime("%y.%m")
        bar_text = f"{phase_cn}<br>{s_short}~{e_short}" if (end_pct - start_pct) >= 0.14 else phase_cn if (end_pct - start_pct) >= 0.12 else ""
        fig.add_trace(go.Bar(
            x=[end_pct - start_pct],
            y=["周期进度"],
            orientation="h",
            base=start_pct,
            marker_color=phase_colors.get(phase_en, "#555"),
            opacity=0.7,
            name=phase_cn,
            showlegend=False,
            hovertemplate=hover,
            text=bar_text,
            textposition="inside",
            textfont=dict(size=10, color="#fff"),
        ), row=3, col=1)

    # 当前位置标记（附带日期）
    current_pd = next((p for p in phase_dates if p["is_current"]), None)
    current_end_str = current_pd["end_date"].strftime("%m-%d") if current_pd else ""
    fig.add_vline(
        x=progress, line_color="#fff", line_width=3,
        row=3, col=1,
    )
    fig.add_annotation(
        x=progress, y=1.3, yref="y3 domain",
        text=f"▼ 当前 {progress*100:.1f}%<br>{cycle_info['phase_cn']}（至{current_end_str}）",
        showarrow=False,
        font=dict(color="#fff", size=12, family="monospace"),
        xanchor="center",
        row=3, col=1,
    )

    fig.update_xaxes(
        range=[0, 1], tickformat=".0%",
        title_text="周期进度（0%=减半 → 100%=下次减半）",
        row=3, col=1, **AXIS_NOTE,
    )
    fig.update_yaxes(showticklabels=False, row=3, col=1)

    # 权重信息
    weights = get_adjusted_weights(cycle_info)
    weight_text = (
        f"当前阶段权重调整 — "
        f"TVL: {weights['tvl_weight']*100:.0f}%  "
        f"Dev: {weights['dev_weight']*100:.0f}%  "
        f"Eff: {weights['efficiency_weight']*100:.0f}%"
    )

    fig.update_layout(
        **DARK,
        height=1100,
        showlegend=True,
        legend=dict(
            bgcolor="#161b22", bordercolor="#30363d", borderwidth=1,
            font_size=11, orientation="h",
            x=0.5, xanchor="center", y=-0.02,
        ),
        title=dict(
            text=(
                f"₿ BTC 减半周期分析 — 第{cycle_info['cycle_number']}轮 | "
                f"{cycle_info['phase_cn']} ({progress*100:.1f}%) | {weight_text}"
            ),
            font=dict(size=14),
        ),
        barmode="stack",
    )
    fig.update_annotations(font_size=13)
    fig.update_xaxes(showgrid=True, gridcolor="#21262d", tickfont=dict(size=11))
    fig.update_yaxes(showgrid=True, gridcolor="#21262d", tickfont=dict(size=11))

    return fig


# ── 组装完整 HTML ─────────────────────────────────────────────

from src.config import STATIC_DEPLOY

if STATIC_DEPLOY:
    REFRESH_JS = ""
else:
    REFRESH_JS = """
async function runRefresh() {
  const btn = document.getElementById('refreshBtn');
  const status = document.getElementById('refreshStatus');
  btn.disabled = true;
  btn.textContent = '⏳ 采集中...';
  status.textContent = '';
  try {
    const resp = await fetch('/refresh', {method: 'POST', signal: AbortSignal.timeout(120000)});
    const data = await resp.json();
    if (data.status === 'ok') {
      status.style.color = '#3fb950';
      status.textContent = '✅ 采集完成，即将刷新...';
      setTimeout(() => location.reload(), 1500);
    } else {
      status.style.color = '#f85149';
      status.textContent = '❌ 采集出错: ' + data.message;
      btn.disabled = false; btn.textContent = '🔄 立即采集';
    }
  } catch(e) {
    status.style.color = '#e3b341';
    status.innerHTML = '⚠️ 请在终端运行：<br><code style="font-size:11px;background:#0d1117;padding:3px 6px;border-radius:3px;">python -m src.schedulers.p4_collect && python -m src.dashboard.p4_dashboard</code>';
    btn.disabled = false; btn.textContent = '🔄 立即采集';
  }
}
"""


def build_risk_disclaimer_html(cycle_info: dict = None, scores: pd.DataFrame = None,
                                signal_eval: dict = None) -> str:
    """生成风险提示页面 HTML — 动态关联当前数据 + 方法论攻击性分析"""

    # ── 动态风险摘要（基于当前数据） ──
    dynamic_alerts = []

    if cycle_info:
        phase_cn = cycle_info.get("phase_cn", "")
        progress = cycle_info.get("progress_pct", 0) * 100

        # 周期阶段特定风险
        phase_risks = {
            "冲顶回落": ("极高", "#f85149",
                      f"当前处于冲顶回落阶段（进度 {progress:.0f}%），"
                      f"历史上此阶段回撤幅度 -50% 至 -80%。"
                      f"本面板所有评分在此阶段可信度大幅下降 — 市场情绪主导价格，基本面信号失效。"),
            "深熊筑底": ("高", "#e3b341",
                      f"当前处于深熊筑底阶段（进度 {progress:.0f}%），"
                      f"市场可能继续下探。此阶段评分排名仍有参考价值，但绝对估值仍可能下跌。"),
            "主升浪": ("中高", "#e3b341",
                     f"当前处于主升浪阶段（进度 {progress:.0f}%），"
                     f"市场情绪高涨可能掩盖风险。此时 TVL 增长可能包含大量投机资金（TVL 挖矿、空投预期），"
                     f"开发指标可能被非有机增长稀释。"),
            "减半蓄力": ("中低", "#3fb950",
                      f"当前处于减半蓄力阶段（进度 {progress:.0f}%），"
                      f"历史上此阶段波动相对较小，信号可信度较高。但注意：N=3 的历史样本不保证本轮重演。"),
            "复苏积累": ("中低", "#3fb950",
                      f"当前处于复苏积累阶段（进度 {progress:.0f}%），"
                      f"市场从底部回升。开发者活跃度此时是最可靠的信号。"),
            "减半预热": ("中", "#58a6ff",
                      f"当前处于减半预热阶段（进度 {progress:.0f}%），"
                      f"预期升温可能导致前置交易（front-running），实际减半效果可能低于预期。"),
        }
        if phase_cn in phase_risks:
            level, color, desc = phase_risks[phase_cn]
            dynamic_alerts.append((level, color, desc))

    if signal_eval:
        eff = signal_eval.get("effective_independent_signals", 0)
        confidence = signal_eval.get("overall_confidence", 0)
        if eff < 2.0:
            dynamic_alerts.append(("高", "#e3b341",
                f"有效独立信号数仅 {eff:.1f}，综合评分的多因子交叉验证能力不足。"
                f"评分结果更多反映单一维度（TVL 动量）而非真正的多维综合判断。"))
        if confidence < 50:
            dynamic_alerts.append(("高", "#e3b341",
                f"信号总体置信度仅 {confidence}%，低于建议的 50% 阈值。"
                f"当前数据的参考价值有限，不宜作为关键决策依据。"))

    if scores is not None and not scores.empty:
        # 检查评分集中度
        score_range = scores["opportunity_score"].max() - scores["opportunity_score"].min()
        if score_range < 15:
            dynamic_alerts.append(("中", "#58a6ff",
                f"当前各链评分极度集中（极差仅 {score_range:.1f} 分），"
                f"区分度不足，排名可能因微小数据波动剧烈变化。"))

    # 构建动态摘要 HTML
    dynamic_html = ""
    if dynamic_alerts:
        alert_items = ""
        for level, color, desc in dynamic_alerts:
            alert_items += f"""
        <div style="border-left:3px solid {color};padding:8px 14px;margin-bottom:8px;background:#0d1117;">
          <span style="color:{color};font-weight:600;font-size:12px;">风险等级：{level}</span><br>
          <span style="color:#c9d1d9;font-size:13px;line-height:1.7;">{desc}</span>
        </div>"""
        dynamic_html = f"""
    <div style="background:#1c0e0e;border:1px solid #f85149;border-radius:8px;padding:16px 20px;margin-bottom:20px;">
      <div style="color:#f85149;font-weight:600;font-size:14px;margin-bottom:10px;">
        🔴 基于当前数据的实时风险评估
      </div>
      {alert_items}
    </div>"""

    header = f"""
    <h2 style="color:#f85149;">⚠️ 风险提示与方法论局限</h2>
    {dynamic_html}
    <div style="background:#1c0e0e;border:2px solid #f85149;border-radius:8px;padding:16px 20px;margin-bottom:20px;">
      <strong style="color:#f85149;font-size:15px;">
        本面板仅供研究参考，不构成任何投资建议。以下列出本面板方法论的已知缺陷、前提假设的脆弱性，
        以及历史上最聪明的人在类似问题上犯过的错误。使用前请务必完整阅读。
      </strong>
    </div>"""

    static_body = """
    <!-- ═══════════════ 1. 致命级：小样本问题 ═══════════════ -->
    <h3 class="section-title" style="color:#f85149;border-left-color:#f85149;">
      1. 致命缺陷：N=3 的小样本陷阱
    </h3>
    <div style="color:#c9d1d9;line-height:1.9;margin-bottom:16px;">
      BTC 减半周期分析的<strong style="color:#f85149;">全部历史样本只有 3 轮完整周期</strong>（2012、2016、2020）。
      当前第 4 轮（2024）尚未完成。
    </div>
    <table>
      <tr><th>统计学问题</th><th>影响</th></tr>
      <tr>
        <td><strong>3 个数据点无法建立统计显著性</strong></td>
        <td>峰值位置 28%、39%、37% — 方差极大，"平均 34%" 的置信区间宽到没有预测意义</td>
      </tr>
      <tr>
        <td><strong>过拟合风险 (Overfitting)</strong></td>
        <td>阶段边界（14%/36%/55%/70%/88%）是根据 3 个点<strong>反向拟合</strong>的，不是独立验证的预测模型</td>
      </tr>
      <tr>
        <td><strong>幸存者偏差</strong></td>
        <td>分析假设 BTC 继续存在并遵循减半周期。无数失败的加密资产也曾有"周期规律"</td>
      </tr>
      <tr>
        <td><strong>无法做假设检验</strong></td>
        <td>N=3 时 p-value 无意义。任何"规律"都可能是随机巧合</td>
      </tr>
    </table>
    <div class="card" style="background:#21262d;margin:12px 0;color:#8b949e;font-size:13px;">
      <strong style="color:#e3b341;">📖 历史教训 — 长期资本管理公司 (LTCM, 1998)：</strong><br>
      两位诺贝尔经济学奖得主（Merton & Scholes）用精密数学模型做债券套利，模型基于
      大量历史数据拟合。但 1998 年俄罗斯债务危机创造了历史上从未出现的极端场景 — 模型认为
      "十万年一遇"的事件在几天内发生。LTCM 亏损 46 亿美元，几乎引发全球金融危机。<br>
      <strong style="color:#f0f6fc;">教训：过去的规律不等于未来的必然，尤其是样本量有限时。</strong>
    </div>

    <!-- ═══════════════ 2. 周期理论的前提假设 ═══════════════ -->
    <h3 class="section-title" style="color:#e3b341;border-left-color:#e3b341;">
      2. 周期理论的脆弱前提
    </h3>
    <div style="color:#c9d1d9;line-height:1.9;margin-bottom:8px;">
      本面板的核心假设是 <strong>"BTC 减半驱动价格周期"</strong>。以下逐一攻击这个前提：
    </div>
    <table>
      <tr><th>假设</th><th>攻击</th><th>反例</th></tr>
      <tr>
        <td>减半→供应减少→价格上涨</td>
        <td>当前每日新增 BTC 仅占流通量的 0.05%，供应冲击越来越弱。
            矿工收入已从"几乎全靠区块奖励"转向"手续费占比提升"</td>
        <td>Litecoin 多次减半后并无对应牛市</td>
      </tr>
      <tr>
        <td>每轮周期约 4 年</td>
        <td>实际 1320 / 1432 / 1449 天 — 有 <strong>±7% 波动</strong>，
            映射到阶段划分会偏移 ±100 天（3个月以上）</td>
        <td>如果 Cycle 4 是 1550 天，所有阶段时间窗口都错位</td>
      </tr>
      <tr>
        <td>历史规律会重演</td>
        <td>每轮周期的<strong>驱动力完全不同</strong>：<br>
            Cycle 1: 极客发现期 → Cycle 2: ICO 泡沫 →<br>
            Cycle 3: DeFi/NFT → Cycle 4: ETF + AI<br>
            归因于"减半"是<strong>因果倒置</strong>（可能只是巧合）</td>
        <td>Cycle 3 的 DeFi Summer 与减半无直接关系</td>
      </tr>
      <tr>
        <td>周期阶段可预测</td>
        <td>阶段划分是<strong>事后标注</strong>。实时判断 "当前是冲顶回落还是主升浪中期调整" 是不可能的</td>
        <td>2021年5月-50%被认为是"熊市开始"，实际11月创新高</td>
      </tr>
    </table>
    <div class="card" style="background:#21262d;margin:12px 0;color:#8b949e;font-size:13px;">
      <strong style="color:#e3b341;">📖 历史教训 — 超级波浪理论 (Elliott Wave)：</strong><br>
      Ralph Nelson Elliott 在 1930 年代提出股市遵循 5+3 浪的固定模式。几十年来无数分析师
      声称能预测市场走向。实证研究（Poser 2003, Batchelor & Ramyar 2006）表明
      Elliott Wave 的预测准确率<strong>不高于随机猜测</strong>。<br>
      <strong style="color:#f0f6fc;">教训：人类大脑擅长在随机数据中"发现"模式（Apophenia），但模式不等于因果。</strong>
    </div>

    <!-- ═══════════════ 3. 评分模型的陷阱 ═══════════════ -->
    <h3 class="section-title" style="color:#e3b341;border-left-color:#e3b341;">
      3. 评分模型的方法论缺陷
    </h3>
    <table>
      <tr><th>问题</th><th>具体表现</th><th>用户误导风险</th></tr>
      <tr>
        <td><strong>相对排名 ≠ 绝对信号</strong></td>
        <td>0-100 分是 min-max 归一化的结果：<br>
            监控 6 条链时，<strong>总有一个链得 100 分，一个得 0 分</strong>，
            即使所有链都在下跌</td>
        <td style="color:#f85149;">用户可能以为 80 分 = "强力推荐"，<br>
            实际只是 "6 个差生中的第一名"</td>
      </tr>
      <tr>
        <td><strong>评分不稳定</strong></td>
        <td>新增或删除一条监控链，其他所有链的评分<strong>全部变化</strong>
            （因为归一化基准改变）</td>
        <td style="color:#f85149;">上周 Solana 60 分，本周删了一条冷链后变成 45 分 —
            实际 Solana 本身没有任何变化</td>
      </tr>
      <tr>
        <td><strong>权重无依据</strong></td>
        <td>TVL 40% / Dev 30% / 效率 30% — 这些比例是<strong>拍脑袋定的</strong>，
            没有回测数据支撑。周期阶段的乘数（1.4x / 0.6x 等）同样无实证基础</td>
        <td style="color:#f85149;">把权重从 40/30/30 改成 30/40/30，
            排名可能完全颠倒</td>
      </tr>
      <tr>
        <td><strong>"价值洼地" 逻辑不严</strong></td>
        <td>面板称 "开发活跃但 TVL 低 = 被低估"。<br>
            同样的数据也可能说明：<strong>开发了半天没人用 = 产品失败</strong></td>
        <td style="color:#f85149;">把 "没人用" 包装成 "被低估" 是危险的叙事</td>
      </tr>
      <tr>
        <td><strong>Dev 代码量 ≠ 价值</strong></td>
        <td>GitHub commits 衡量的是<strong>代码变更频次</strong>，不是代码质量。<br>
            一次 commit 可以是修复关键漏洞，也可以是改了一行注释</td>
        <td style="color:#f85149;">高 commits 可能是频繁救火（负面信号）<br>
            低 commits 可能是产品已稳定（正面信号）</td>
      </tr>
    </table>

    <!-- ═══════════════ 4. 数据源的盲区 ═══════════════ -->
    <h3 class="section-title" style="color:#e3b341;border-left-color:#e3b341;">
      4. 数据源的盲区与偏差
    </h3>
    <table>
      <tr><th>数据源</th><th>盲区</th><th>影响</th></tr>
      <tr>
        <td><strong>BTC 价格</strong><br>(Binance)</td>
        <td>仅覆盖 USDT 交易对，不反映场外交易、灰度溢价等。
            校准容差 ±10%，意味着 $100K BTC 允许 $10K 偏差</td>
        <td>极端行情（如黑天鹅）时数据可能严重滞后</td>
      </tr>
      <tr>
        <td><strong>TVL</strong><br>(DeFiLlama)</td>
        <td>• 同一笔资金在多个协议间循环抵押会被<strong>重复计算</strong><br>
            • 稳定币停放 ≠ 真实 DeFi 活动<br>
            • 项目可通过激励短期注入 TVL（TVL 挖矿）</td>
        <td>TVL 指标可能<strong>高估</strong>实际经济活动 2-3 倍</td>
      </tr>
      <tr>
        <td><strong>开发者数</strong><br>(Electric Capital)</td>
        <td>• 只统计 GitHub 公开仓库，不含企业内部开发<br>
            • "月活开发者" = 至少 1 次 commit，包括机器人和自动化脚本<br>
            • 多链开发者被计入每条链，存在重复统计</td>
        <td>开发者数可能比真实人数<strong>高 30-50%</strong></td>
      </tr>
      <tr>
        <td><strong>GitHub Commits</strong><br>(参与度 API)</td>
        <td>• 只监控 6-8 个头部链的单一仓库<br>
            • 忽略了数千个子仓库和生态项目<br>
            • 52 周滚动窗口意味着 4 周切片的<strong>边界效应</strong>不稳定</td>
        <td>小仓库的几次 commit 波动可被放大为"趋势变化"</td>
      </tr>
      <tr>
        <td><strong>硬编码回退数据</strong></td>
        <td>当 API 不可用时，系统<strong>静默回退到硬编码数据</strong>，
            用户无法区分是实时数据还是历史估算</td>
        <td style="color:#f85149;">你看到的可能不是真实市场，而是预设的剧本</td>
      </tr>
    </table>

    <!-- ═══════════════ 5. 认知偏差警示 ═══════════════ -->
    <h3 class="section-title" style="color:#bc8cff;border-left-color:#bc8cff;">
      5. 你正在面对的认知偏差
    </h3>
    <div style="color:#c9d1d9;line-height:1.9;margin-bottom:8px;">
      使用本面板时，你的大脑会不自觉地掉入以下陷阱：
    </div>
    <table>
      <tr><th style="width:22%;">偏差</th><th style="width:38%;">如何发生</th><th style="width:40%;">对策</th></tr>
      <tr>
        <td><strong style="color:#bc8cff;">确认偏差</strong><br>(Confirmation Bias)</td>
        <td>如果你已经看多 BTC，你会<strong>只看到</strong>"冲顶回落即将结束" 的证据，
            而忽视 "本轮周期可能没有传统主升浪" 的可能性</td>
        <td>主动寻找反对你立场的证据。如果找不到反对理由，说明你还没看够</td>
      </tr>
      <tr>
        <td><strong style="color:#bc8cff;">锚定效应</strong><br>(Anchoring)</td>
        <td>面板显示 "历史同阶段平均收益 -53%"，你的大脑会以此为锚。
            但历史平均值对单次事件<strong>没有约束力</strong></td>
        <td>忽略 "平均值"，只关注<strong>最差情况</strong>（-81%）是否可承受</td>
      </tr>
      <tr>
        <td><strong style="color:#bc8cff;">叙事谬误</strong><br>(Narrative Fallacy)</td>
        <td>"减半→供给冲击→牛市" 是一个<strong>令人信服的故事</strong>，
            但 Nassim Taleb 指出：人类把随机事件编成故事后就信以为真</td>
        <td>问自己：如果没有这个故事框架，纯看价格图表，你会得出相同结论吗？</td>
      </tr>
      <tr>
        <td><strong style="color:#bc8cff;">权威偏差</strong><br>(Authority Bias)</td>
        <td>面板引用 Electric Capital、DeFiLlama 等"权威数据源"，
            让你觉得结论更可靠。但<strong>数据准确 ≠ 结论正确</strong></td>
        <td>区分 "数据是什么" 和 "数据意味着什么" — 后者是主观解读</td>
      </tr>
      <tr>
        <td><strong style="color:#bc8cff;">后视偏差</strong><br>(Hindsight Bias)</td>
        <td>历史周期图表让一切看起来 "显而易见"：<br>
            "当然会在 34% 见顶，这不是很明显吗？" — 但这是<strong>事后诸葛亮</strong></td>
        <td>问自己：在 2021 年 11 月 $69K 时，你知道那是顶部吗？</td>
      </tr>
      <tr>
        <td><strong style="color:#bc8cff;">损失厌恶</strong><br>(Loss Aversion)</td>
        <td>面板标红的 "冲顶回落 -50%" 会让你<strong>过度恐慌</strong>。
            但如果你的时间框架是 4 年，中间波动可能无关紧要</td>
        <td>在看面板<strong>之前</strong>写下你的投资逻辑和时间框架，然后坚持执行</td>
      </tr>
    </table>

    <!-- ═══════════════ 6. 历史上聪明人的错误 ═══════════════ -->
    <h3 class="section-title" style="color:#bc8cff;border-left-color:#bc8cff;">
      6. 历史上最聪明的人在类似问题上犯过的错误
    </h3>

    <div style="background:#21262d;border-radius:6px;padding:14px 18px;margin:12px 0;line-height:1.9;">
      <strong style="color:#58a6ff;">🎓 Isaac Newton 与南海泡沫 (1720)</strong><br>
      <span style="color:#c9d1d9;">
        牛顿是人类历史上最伟大的科学家之一。他在南海公司股票的第一波上涨中获利 £7,000（约今天 $150 万），
        理性地卖出了。但<strong>看到别人继续赚钱后</strong>，他在更高价位重新买入 —
        最终亏损 £20,000（约今天 $430 万）。<br>
        他说：<em style="color:#e3b341;">"I can calculate the motion of heavenly bodies,
        but not the madness of people."</em><br>
        <strong style="color:#f0f6fc;">教训：即使你的分析模型完全正确，市场参与者的非理性行为
        也能让你亏损。模型不能预测疯狂。</strong>
      </span>
    </div>

    <div style="background:#21262d;border-radius:6px;padding:14px 18px;margin:12px 0;line-height:1.9;">
      <strong style="color:#58a6ff;">🏦 Irving Fisher 与 1929 大崩盘</strong><br>
      <span style="color:#c9d1d9;">
        Fisher 是 20 世纪最有影响力的经济学家之一。1929 年 10 月，股市崩盘前几天，
        他公开宣布 <em style="color:#e3b341;">"Stock prices have reached what looks like
        a permanently high plateau."</em>（股价已达到永久性高位平台）。<br>
        随后道琼斯指数跌去 89%，Fisher 个人损失约 1,000 万美元（约今天 $1.7 亿）。<br>
        <strong style="color:#f0f6fc;">教训：专家共识不等于正确。越是"所有聪明人都认同"的时候，越需要警惕。</strong>
      </span>
    </div>

    <div style="background:#21262d;border-radius:6px;padding:14px 18px;margin:12px 0;line-height:1.9;">
      <strong style="color:#58a6ff;">📊 Nassim Taleb 的 "火鸡问题"</strong><br>
      <span style="color:#c9d1d9;">
        一只火鸡被喂养了 1000 天。每一天，它都"确认"了 "人类对我很好" 的假说。
        基于 1000 个数据点的统计分析，火鸡的置信度为 99.9%。<br>
        <strong style="color:#f85149;">第 1001 天是感恩节。</strong><br>
        BTC 减半周期重复了 3 次 ≈ 火鸡被喂了 3 天。本面板的全部分析基础就是这 3 天的经验。<br>
        <strong style="color:#f0f6fc;">教训：归纳法的样本量永远不够。你不知道自己不知道什么。</strong>
      </span>
    </div>

    <div style="background:#21262d;border-radius:6px;padding:14px 18px;margin:12px 0;line-height:1.9;">
      <strong style="color:#58a6ff;">🔗 "This Time Is Different" — Reinhart & Rogoff (2009)</strong><br>
      <span style="color:#c9d1d9;">
        两位哈佛教授研究了 800 年的金融危机历史，发现每次泡沫前都有人说 "这次不一样"。<br>
        BTC 减半周期的信徒说：<em style="color:#e3b341;">"历史会重演"</em>。<br>
        但 <strong>反过来的信徒</strong>也在每次泡沫前说："这次 BTC 有 ETF/机构/国家采用，所以不会崩盘"。<br>
        <strong style="color:#f0f6fc;">教训："历史会重演"和"这次不一样"都可能是错的。
        唯一确定的是不确定性本身。</strong>
      </span>
    </div>

    <!-- ═══════════════ 7. 面板承诺 ═══════════════ -->
    <h3 class="section-title" style="color:#3fb950;border-left-color:#3fb950;">
      7. 本面板能做什么 / 不能做什么
    </h3>
    <table>
      <tr>
        <th style="background:#0d2818;color:#3fb950;width:50%;">✅ 能做</th>
        <th style="background:#2d0b0b;color:#f85149;width:50%;">❌ 不能做</th>
      </tr>
      <tr>
        <td>提供多链开发活跃度和 TVL 的<strong>结构化对比视图</strong></td>
        <td>预测任何链或 BTC 的未来价格</td>
      </tr>
      <tr>
        <td>基于历史减半周期提供<strong>参考性的时间框架</strong></td>
        <td>保证周期规律在未来重演</td>
      </tr>
      <tr>
        <td>用多数据源交叉验证，<strong>降低单一数据源误差</strong></td>
        <td>消除所有数据源共有的系统性偏差</td>
      </tr>
      <tr>
        <td>量化当前市场状态相对于历史的<strong>位置参照</strong></td>
        <td>告诉你应该买入、卖出还是持有</td>
      </tr>
      <tr>
        <td>提醒你注意<strong>自己的认知偏差</strong>（就像本页正在做的）</td>
        <td>替你做投资决策或风险管理</td>
      </tr>
    </table>

    <div class="card" style="background:#0d2818;border-color:#3fb950;margin-top:20px;">
      <strong style="color:#3fb950;font-size:14px;">最终建议</strong>
      <div style="color:#c9d1d9;line-height:1.9;margin-top:8px;">
        1. <strong>永远不要基于单一信号做决策</strong> — 本面板是众多参考之一，不是唯一依据<br>
        2. <strong>先确定你能承受的最大亏损</strong>，再决定仓位 — 不是反过来<br>
        3. <strong>写下你的投资逻辑</strong>，定期回顾 — 避免被市场情绪带走<br>
        4. <strong>小样本 + 高波动 = 极大不确定性</strong> — 所有看起来确定的结论都可疑<br>
        5. <strong>如果你发现自己只看到支持自己观点的数据</strong> — 停下来，这是危险信号
      </div>
    </div>
    """
    return header + static_body


def build_api_doc_html() -> str:
    """生成数据接口文档页面 HTML"""
    return """
    <h2 style="color:#58a6ff;">🔌 数据接口（API）</h2>
    <div class="card" style="background:#0d1b2a;border-color:#58a6ff;margin-bottom:20px;line-height:1.8;">
      <strong style="color:#58a6ff;">设计目标</strong><br>
      <span style="color:#c9d1d9;">
        提供结构化 JSON 接口，使 AI Agent 能自动采集本面板的全量信号数据。<br>
        未来多个监控面板（宏观利率、链上活动、社交情绪、衍生品持仓等）均可暴露同构接口，<br>
        由 Agent 统一聚合、交叉验证、生成综合决策报告。
      </span>
    </div>

    <!-- ═══════════════ 接口总览 ═══════════════ -->
    <h3 class="section-title" style="color:#3fb950;border-left-color:#3fb950;">接口总览</h3>
    <table>
      <tr><th>端点</th><th>方法</th><th>说明</th><th>用途</th></tr>
      <tr>
        <td><code style="color:#79c0ff;">/api/signals</code></td>
        <td>GET</td>
        <td>返回全量结构化信号 JSON</td>
        <td>Agent 消费主接口</td>
      </tr>
      <tr>
        <td><code style="color:#79c0ff;">/refresh</code></td>
        <td>POST</td>
        <td>触发数据采集 + Dashboard 重新生成</td>
        <td>Agent 调度刷新</td>
      </tr>
    </table>

    <!-- ═══════════════ 数据 Schema ═══════════════ -->
    <h3 class="section-title" style="color:#3fb950;border-left-color:#3fb950;">
      /api/signals 返回结构
    </h3>
    <div style="color:#8b949e;font-size:12px;margin-bottom:8px;">
      schema_version: 1.2.0 — 字段变更时递增版本号，Agent 可据此判断兼容性
    </div>
    <table>
      <tr><th style="width:28%;">字段路径</th><th style="width:12%;">类型</th><th>说明</th></tr>
      <tr><td colspan="3" style="background:#161b22;color:#58a6ff;font-weight:600;">
        signals.chain_scores[] — 链级评分信号
      </td></tr>
      <tr><td><code>.name</code></td><td>string</td><td>链名（Ethereum / Solana / Arbitrum ...）</td></tr>
      <tr><td><code>.opportunity_score</code></td><td>float</td><td>综合机会评分 0-100（相对排名，非绝对信号）</td></tr>
      <tr><td><code>.quadrant</code></td><td>string</td><td>象限分类：强势增长 / 价值洼地 / 资本驱动 / 观察区</td></tr>
      <tr><td><code>.tvl_b</code></td><td>float</td><td>TVL（十亿美元）</td></tr>
      <tr><td><code>.tvl_change_7d_pct</code></td><td>float</td><td>TVL 7天变化率 %</td></tr>
      <tr><td><code>.commits_4w</code></td><td>int</td><td>GitHub 4周提交数</td></tr>
      <tr><td><code>.commits_1w</code></td><td>int</td><td>GitHub 1周提交数</td></tr>
      <tr><td><code>.tvl_momentum</code></td><td>float</td><td>TVL 动量分 0-100</td></tr>
      <tr><td><code>.dev_score</code></td><td>float</td><td>开发活跃度分 0-100</td></tr>
      <tr><td><code>.efficiency_score</code></td><td>float</td><td>资本效率分 0-100</td></tr>

      <tr><td colspan="3" style="background:#161b22;color:#58a6ff;font-weight:600;">
        signals.btc_cycle — BTC 减半周期信号
      </td></tr>
      <tr><td><code>.progress_pct</code></td><td>float</td><td>周期进度 0-100%</td></tr>
      <tr><td><code>.current_phase_cn</code></td><td>string</td><td>当前阶段中文名</td></tr>
      <tr><td><code>.current_phase_en</code></td><td>string</td><td>当前阶段英文名</td></tr>
      <tr><td><code>.btc_latest_price</code></td><td>float</td><td>BTC 最新价格</td></tr>
      <tr><td><code>.btc_return_from_halving_pct</code></td><td>float</td><td>减半至今涨跌幅 %</td></tr>
      <tr><td><code>.historical_same_phase_avg_return</code></td><td>float</td><td>历史同阶段平均收益 %</td></tr>
      <tr><td><code>.days_since_halving</code></td><td>int</td><td>距上次减半天数</td></tr>
      <tr><td><code>.days_until_next</code></td><td>int</td><td>距下次减半天数</td></tr>
      <tr><td><code>.weight_adjustments</code></td><td>object</td><td>当前阶段的评分权重乘数</td></tr>
      <tr><td><code>.phase_timeline[]</code></td><td>array</td><td>全部 6 阶段的时间窗口</td></tr>

      <tr><td colspan="3" style="background:#161b22;color:#58a6ff;font-weight:600;">
        signals.dev_ecosystem — 全生态开发者信号
      </td></tr>
      <tr><td><code>.monthly_active_devs</code></td><td>int</td><td>最新月活开发者数</td></tr>
      <tr><td><code>.mom_change_pct</code></td><td>float</td><td>环比变化 %</td></tr>
      <tr><td><code>.source</code></td><td>string</td><td>数据源标识</td></tr>

      <tr><td colspan="3" style="background:#161b22;color:#58a6ff;font-weight:600;">
        signals.data_quality — 数据质量信号
      </td></tr>
      <tr><td><code>.verify_time</code></td><td>string</td><td>校验时间</td></tr>
      <tr><td><code>.conclusions[]</code></td><td>array</td><td>各项校验结论（item / status / detail）</td></tr>

      <tr><td colspan="3" style="background:#161b22;color:#58a6ff;font-weight:600;">
        signals.signal_evaluation — 信号质量评估 <span style="color:#3fb950;font-size:11px;">v1.1.0 新增</span>
      </td></tr>
      <tr><td><code>.overall_confidence</code></td><td>int</td><td>总体置信度 0-100（越高越可信）</td></tr>
      <tr><td><code>.effective_independent_signals</code></td><td>float</td><td>有效独立信号数（信息论估算，≤ 名义信号数）</td></tr>
      <tr><td><code>.current_phase_note</code></td><td>string</td><td>当前周期阶段的信号使用建议</td></tr>
      <tr><td><code>.per_signal.{key}.confidence</code></td><td>int</td><td>该信号的综合置信度 0-100</td></tr>
      <tr><td><code>.per_signal.{key}.data_quality</code></td><td>int</td><td>数据质量分（新鲜度+覆盖率+来源可靠性）</td></tr>
      <tr><td><code>.per_signal.{key}.discrimination</code></td><td>int</td><td>区分度分（变异系数 CV 映射）</td></tr>
      <tr><td><code>.per_signal.{key}.phase_relevance</code></td><td>int</td><td>当前周期阶段适用性 0-100</td></tr>
      <tr><td><code>.per_signal.{key}.temporal</code></td><td>string</td><td>时效性：领先 / 同步 / 滞后</td></tr>
      <tr><td><code>.per_signal.{key}.note</code></td><td>string</td><td>当前阶段下该信号的使用说明</td></tr>

      <tr><td colspan="3" style="background:#161b22;color:#58a6ff;font-weight:600;">
        signals.change_tracking — 变化追踪 <span style="color:#3fb950;font-size:11px;">v1.2.0 新增</span>
      </td></tr>
      <tr><td><code>.previous_update</code></td><td>string</td><td>上次更新时间</td></tr>
      <tr><td><code>.total_tvl_change</code></td><td>object|null</td><td>总 TVL 变化（prev/curr/delta/pct）</td></tr>
      <tr><td><code>.score_changes[]</code></td><td>array</td><td>评分变化列表（name/prev/curr/delta）</td></tr>
      <tr><td><code>.quadrant_migrations[]</code></td><td>array</td><td>象限迁移列表（name/from/to）</td></tr>
      <tr><td><code>.ranking_changes[]</code></td><td>array</td><td>排名变化列表（name/from/to/delta）</td></tr>
      <tr><td><code>.cycle_change</code></td><td>object|null</td><td>周期阶段变化（prev_phase/curr_phase/progress）</td></tr>

      <tr><td colspan="3" style="background:#161b22;color:#58a6ff;font-weight:600;">
        顶层元数据
      </td></tr>
      <tr><td><code>schema_version</code></td><td>string</td><td>接口版本号（语义化版本）</td></tr>
      <tr><td><code>generated_at</code></td><td>string</td><td>ISO 8601 生成时间</td></tr>
      <tr><td><code>caveats[]</code></td><td>array</td><td>数据使用注意事项</td></tr>
    </table>

    <!-- ═══════════════ 实时测试 ═══════════════ -->
    <h3 class="section-title" style="color:#3fb950;border-left-color:#3fb950;">实时测试</h3>
    <div style="margin-bottom:12px;">
      <button onclick="testApi()" id="apiTestBtn"
        style="background:#58a6ff;color:#fff;border:none;padding:8px 18px;border-radius:6px;
               cursor:pointer;font-size:13px;font-weight:600;transition:background 0.15s,box-shadow 0.15s;"
        onmouseover="this.style.background='#79c0ff';this.style.boxShadow='0 0 0 3px rgba(88,166,255,0.3)'"
        onmouseout="this.style.background='#58a6ff';this.style.boxShadow='none'">
        🔍 调用 /api/signals
      </button>
      <span id="apiTestStatus" style="margin-left:12px;font-size:12px;color:#8b949e;"></span>
    </div>
    <pre id="apiTestResult" style="background:#0d1117;border:1px solid #30363d;border-radius:6px;
         padding:16px;max-height:500px;overflow:auto;font-size:12px;color:#c9d1d9;
         white-space:pre-wrap;display:none;"></pre>
    <script>
    async function testApi() {
      const btn = document.getElementById('apiTestBtn');
      const status = document.getElementById('apiTestStatus');
      const result = document.getElementById('apiTestResult');
      btn.disabled = true;
      status.textContent = '请求中...';
      status.style.color = '#e3b341';
      try {
        const t0 = Date.now();
        const resp = await fetch('/api/signals');
        const data = await resp.json();
        const ms = Date.now() - t0;
        status.style.color = '#3fb950';
        status.textContent = '✅ ' + ms + 'ms | ' + JSON.stringify(data).length + ' bytes';
        result.style.display = 'block';
        result.textContent = JSON.stringify(data, null, 2);
      } catch(e) {
        status.style.color = '#f85149';
        status.textContent = '❌ ' + e.message;
        result.style.display = 'block';
        result.textContent = '请确认服务器已启动: .venv/bin/python server.py';
      }
      btn.disabled = false;
    }
    </script>

    <!-- ═══════════════ Agent 提示词建议 ═══════════════ -->
    <h3 class="section-title" style="color:#e3b341;border-left-color:#e3b341;">
      Agent 综合决策：提示词建议
    </h3>
    <div style="color:#c9d1d9;line-height:1.8;margin-bottom:12px;">
      以下为 Agent 消费多个监控面板数据接口时的推荐提示词结构。<br>
      核心原则：<strong>Agent 应做综合分析，而非替人做决策。</strong>
    </div>

    <div style="background:#0d1117;border:1px solid #30363d;border-radius:6px;padding:16px;margin-bottom:16px;">
      <div style="color:#e3b341;font-weight:600;margin-bottom:8px;">提示词模板 — 多源信号综合分析</div>
      <pre style="color:#c9d1d9;font-size:12px;white-space:pre-wrap;margin:0;line-height:1.7;">你是一个 Crypto 市场多因子分析 Agent。你的任务是从多个独立监控面板采集结构化数据，进行交叉验证和综合分析。

## 数据源
依次调用以下 API 并读取返回的 JSON：
1. P4 先导信号面板: GET http://127.0.0.1:19527/api/signals
   — 包含：链级评分、BTC周期定位、开发者全生态趋势、数据质量校验、信号质量评估
2. [未来] 宏观经济面板: GET http://&lt;macro-panel&gt;/api/signals
   — 包含：美联储利率预期、美元指数、全球 M2 流动性
3. [未来] 链上行为面板: GET http://&lt;onchain-panel&gt;/api/signals
   — 包含：交易所净流入/流出、巨鲸地址变动、MVRV 比率
4. [未来] 社交情绪面板: GET http://&lt;sentiment-panel&gt;/api/signals
   — 包含：Fear &amp; Greed 指数、社交媒体提及量、搜索趋势

## 分析框架
对每个数据源，按以下步骤处理：

### Step 1: 数据质量 &amp; 信号可信度检查
- 检查 schema_version 是否与预期一致（当前 P4 面板为 1.2.0）
- 检查 generated_at 是否在合理时间范围内（&lt;24h）
- 检查 caveats 中是否有新增警告
- 如果 data_quality.conclusions 中有失败项，标记该数据源为"降级可信度"
- 读取 signal_evaluation.overall_confidence 判断信号整体可信度
- 读取 signal_evaluation.per_signal 中每个信号的 confidence 和 phase_relevance，
  对低置信度信号（&lt;50）降权处理
- 读取 signal_evaluation.effective_independent_signals 了解有效独立维度数

### Step 2: 单源信号提取（加权）
从每个面板提取关键信号，结合 signal_evaluation 中的置信度加权，标准化为：
  {source, signal_name, value, direction(看多/中性/看空), confidence(来自signal_evaluation), caveat}

### Step 3: 多源交叉验证
- 信号一致性：如果 ≥3 个独立数据源指向同一方向 → 信号增强
- 信号矛盾：如果数据源之间存在矛盾 → 重点标注，不要强行统一
- 信号缺失：如果某维度只有 1 个数据源 → 标记为"低置信度"

### Step 4: 综合报告
输出格式：
1. **市场状态摘要**（1-2 句话）
2. **多因子信号矩阵**（表格：信号名 | 方向 | 来源 | 置信度）
3. **信号冲突分析**（如有矛盾，分析可能的原因）
4. **关键不确定性**（哪些因素可能让分析失效）
5. **下次关注点**（什么数据变化会改变当前判断）

## 约束
- 你是分析师，不是交易员。输出分析，不输出买卖指令
- 明确标注每个结论的置信度和依据来源
- 对 N=3 小样本的周期分析保持高度怀疑
- 当信号矛盾时，诚实说"不确定"，不要强行给出方向
- 每次分析都以"本分析可能错误的原因"结尾</pre>
    </div>

    <div style="background:#0d1117;border:1px solid #30363d;border-radius:6px;padding:16px;margin-bottom:16px;">
      <div style="color:#e3b341;font-weight:600;margin-bottom:8px;">提示词模板 — 单次快速摘要</div>
      <pre style="color:#c9d1d9;font-size:12px;white-space:pre-wrap;margin:0;line-height:1.7;">调用 GET http://127.0.0.1:19527/api/signals 获取 JSON 数据。

基于返回数据，用 5-6 个要点概括当前市场状态：
1. BTC 周期位置和含义
2. 各链评分排名和值得关注的变化
3. 开发者生态健康度
4. 变化追踪：与上次相比哪些指标发生了显著变化（引用 signals.change_tracking）
5. 信号质量评估：总体置信度、有效独立信号数、当前阶段哪些信号最可靠/最需谨慎
   （引用 signals.signal_evaluation 中的具体数值）
6. 数据质量是否可靠
7. 最大的不确定性是什么

要求：每个要点引用具体数值，标注数据来源字段路径。
注意：signal_evaluation.per_signal 中置信度低于 50 的信号应标注为"低可信度"。</pre>
    </div>

    <!-- ═══════════════ 多面板架构蓝图 ═══════════════ -->
    <h3 class="section-title" style="color:#e3b341;border-left-color:#e3b341;">
      多面板架构蓝图
    </h3>
    <table>
      <tr><th>面板</th><th>信号维度</th><th>数据源</th><th>与本面板关系</th></tr>
      <tr>
        <td><strong style="color:#3fb950;">P4 先导信号</strong><br>(当前)</td>
        <td>Dev 活跃度、TVL 动量、<br>BTC 周期、资本效率</td>
        <td>GitHub API、DeFiLlama、<br>Binance、Electric Capital</td>
        <td>基础面板，已有 /api/signals</td>
      </tr>
      <tr>
        <td><strong style="color:#8b949e;">宏观经济面板</strong><br>(规划中)</td>
        <td>美联储利率预期、美元指数 DXY、<br>全球 M2、VIX 恐慌指数</td>
        <td>FRED API (免费)、<br>Yahoo Finance</td>
        <td>BTC 与宏观流动性高度相关，<br>本面板无此维度</td>
      </tr>
      <tr>
        <td><strong style="color:#8b949e;">链上行为面板</strong><br>(规划中)</td>
        <td>交易所净流入/流出、MVRV 比率、<br>巨鲸地址变动、矿工持仓</td>
        <td>Glassnode (免费 tier)、<br>CryptoQuant</td>
        <td>链上数据是资金流向的直接证据，<br>与 TVL 信号形成补充</td>
      </tr>
      <tr>
        <td><strong style="color:#8b949e;">社交情绪面板</strong><br>(规划中)</td>
        <td>Fear &amp; Greed 指数、<br>社交媒体提及量、Google 趋势</td>
        <td>Alternative.me (免费)、<br>LunarCrush</td>
        <td>情绪是逆向指标，<br>与本面板的基本面信号形成对冲</td>
      </tr>
      <tr>
        <td><strong style="color:#8b949e;">衍生品持仓面板</strong><br>(规划中)</td>
        <td>资金费率、期货持仓量、<br>期权隐含波动率、多空比</td>
        <td>Binance Futures API (免费)、<br>Deribit</td>
        <td>杠杆数据反映市场结构性风险，<br>是本面板完全缺失的维度</td>
      </tr>
    </table>
    <div style="color:#8b949e;font-size:13px;margin-top:12px;line-height:1.8;">
      <strong>统一接口约定：</strong>所有面板的 <code>/api/signals</code> 均返回相同顶层结构：<br>
      <code style="color:#79c0ff;">{ schema_version, generated_at, dashboard, signals: {...}, caveats: [...] }</code><br>
      Agent 可通过 <code>dashboard</code> 字段区分不同面板，通过 <code>schema_version</code> 判断兼容性。
    </div>
    """


def build_dashboard():
    data   = run_analysis()
    last, nxt = get_schedule_str()
    cycle_info = data.get("cycle_info")

    pro_hist = data["pro_hist"]
    if not pro_hist.empty:
        pro_snap = pro_hist[pro_hist["ts"] == pro_hist["ts"].max()]
    else:
        pro_snap = pd.DataFrame()
    fig1 = build_tab1(data["gh_snap"], data["tvl_snap"], pro_snap)
    fig2 = build_tab2(data["gh_hist"], data["tvl_hist"])
    fig3 = build_tab3(data["scores"],  data["report"])

    # Tab 4: BTC 周期图表
    fig4 = build_tab4(cycle_info) if cycle_info else None

    # Tab 1 直接返回 HTML 字符串（4 个独立 figure），Tab 2/3/4 为 go.Figure
    DARK_BG = "#0d1117"
    def _make_tab_html(fig):
        h = fig.to_html(full_html=True, include_plotlyjs="cdn",
                        config={"responsive": True},
                        default_width="100%", default_height="1100px")
        return h.replace("<body>", f'<body style="margin:0;background:{DARK_BG};">')

    tab1_html = fig1          # build_tab1 已返回完整 HTML 字符串
    tab2_html = _make_tab_html(fig2)
    tab3_html = _make_tab_html(fig3)
    tab4_html = _make_tab_html(fig4) if fig4 else ""

    import time as _time, html as _html
    _ver = int(_time.time())
    # Tab1 用 srcdoc 直接嵌入，彻底消除浏览器 iframe 文件缓存问题
    tab1_srcdoc = _html.escape(tab1_html, quote=True)

    TAB1_FILE = OUT_FILE.parent / "p4_tab1.html"
    TAB2_FILE = OUT_FILE.parent / "p4_tab2.html"
    TAB3_FILE = OUT_FILE.parent / "p4_tab3.html"
    TAB4_FILE = OUT_FILE.parent / "p4_tab4.html"
    TAB1_FILE.write_text(tab1_html, encoding="utf-8")
    TAB2_FILE.write_text(tab2_html, encoding="utf-8")
    TAB3_FILE.write_text(tab3_html, encoding="utf-8")
    if tab4_html:
        TAB4_FILE.write_text(tab4_html, encoding="utf-8")

    import re
    report_md = data["report"]

    def _md_to_html(text):
        """将 Markdown 报告转换为紧凑 HTML，避免多余空行"""
        lines = text.split('\n')
        html_parts = []
        in_table = False
        in_list = False
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()

            # 空行：结束列表，不输出多余 <br>
            if not stripped:
                if in_list:
                    html_parts.append('</ul>')
                    in_list = False
                i += 1
                continue

            # 水平线 ---
            if stripped == '---':
                if in_list:
                    html_parts.append('</ul>')
                    in_list = False
                html_parts.append('<hr style="border:none;border-top:1px solid #30363d;margin:16px 0;">')
                i += 1
                continue

            # 表格行
            if stripped.startswith('|') and stripped.endswith('|'):
                if in_list:
                    html_parts.append('</ul>')
                    in_list = False
                cells = [c.strip() for c in stripped.split('|')[1:-1]]
                # 跳过分隔行
                if all(set(c) <= set('-: ') for c in cells):
                    i += 1
                    continue
                if not in_table:
                    html_parts.append('<table>')
                    html_parts.append('<tr>' + ''.join(f'<th>{_inline(c)}</th>' for c in cells) + '</tr>')
                    in_table = True
                else:
                    html_parts.append('<tr>' + ''.join(f'<td>{_inline(c)}</td>' for c in cells) + '</tr>')
                i += 1
                continue
            else:
                if in_table:
                    html_parts.append('</table>')
                    in_table = False

            # 标题
            m = re.match(r'^(#{1,5})\s+(.+)$', stripped)
            if m:
                if in_list:
                    html_parts.append('</ul>')
                    in_list = False
                level = len(m.group(1))
                tag_map = {1: 'h2', 2: 'h3', 3: 'h4', 4: 'h5', 5: 'h5'}
                tag = tag_map.get(level, 'h5')
                html_parts.append(f'<{tag}>{_inline(m.group(2))}</{tag}>')
                i += 1
                continue

            # 列表项（- xxx 或 数字. xxx）
            m_li = re.match(r'^[-*]\s+(.+)$', stripped) or re.match(r'^\d+\.\s+(.+)$', stripped)
            if m_li:
                if not in_list:
                    html_parts.append('<ul style="padding-left:20px;margin:4px 0;">')
                    in_list = True
                html_parts.append(f'<li>{_inline(m_li.group(1))}</li>')
                i += 1
                continue

            # 普通段落
            if in_list:
                html_parts.append('</ul>')
                in_list = False
            html_parts.append(f'<p style="margin:6px 0;">{_inline(stripped)}</p>')
            i += 1

        if in_table:
            html_parts.append('</table>')
        if in_list:
            html_parts.append('</ul>')
        return '\n'.join(html_parts)

    def _inline(text):
        """处理行内 Markdown：**bold**、*italic*、`code`"""
        text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
        text = re.sub(r'`(.+?)`', r'<code>\1</code>', text)
        # 单 * italic（排除 emoji 和列表标记）
        text = re.sub(r'(?<!\*)\*([^*]+?)\*(?!\*)', r'<em style="color:#8b949e;">\1</em>', text)
        return text

    report_html = _md_to_html(report_md)

    # 周期徽章
    cycle_badge = ""
    if cycle_info:
        phase_cn = cycle_info["phase_cn"]
        progress_pct = cycle_info["progress_pct"] * 100
        badge_colors = {
            "减半蓄力": "#3fb950", "主升浪": "#58a6ff", "冲顶回落": "#e3b341",
            "深熊筑底": "#f85149", "复苏积累": "#bc8cff", "减半预热": "#6e7681",
        }
        badge_color = badge_colors.get(phase_cn, "#8b949e")
        cycle_badge = (
            f'<span style="background:{badge_color}22;color:{badge_color};'
            f'border:1px solid {badge_color};border-radius:12px;padding:2px 10px;'
            f'font-size:12px;font-weight:600;margin-left:12px;">'
            f'₿ {phase_cn} {progress_pct:.0f}%</span>'
        )

    # Tab 4 面板
    tab4_panel = ""
    tab4_tab = ""
    if tab4_html:
        tab4_tab = '<div class="tab" data-idx="3" onclick="switchTab(3)">₿ BTC周期</div>'
        tab4_panel = f'''<div class="panel" id="panel3">
    <iframe class="chart-iframe" src="p4_tab4.html?v={_ver}" loading="lazy"></iframe>
  </div>'''

    # ── Tab 6: 数据校验 ──
    from src.dashboard.data_verify import run_verification, format_verify_html
    from src.dashboard.btc_cycle import BTC_MONTHLY_HISTORY

    # 准备校验所需的系统数据
    verify_system_data = {
        "btc_history": BTC_MONTHLY_HISTORY,
    }
    # TVL 最新值
    tvl_snap = data.get("tvl_snap")
    if tvl_snap is not None and not tvl_snap.empty:
        total_tvl_b = tvl_snap["tvl_usd"].sum() / 1e9
        verify_system_data["tvl_latest"] = round(total_tvl_b, 2)
    # GitHub 快照
    gh_snap = data.get("gh_snap")
    if gh_snap is not None and not gh_snap.empty:
        verify_system_data["github_snap"] = gh_snap.to_dict("records")

    print("  [Tab6] 执行数据交叉校验...")
    verify_results = run_verification(verify_system_data)
    verify_html = format_verify_html(verify_results)

    # ── 变化追踪 ──
    from src.dashboard.change_tracker import compute_changes, format_changes_html, save_snapshot
    print("  [变化追踪] 对比上次快照...")
    change_result = compute_changes(data["scores"], cycle_info)
    change_banner_html = format_changes_html(change_result)
    # 保存当前快照（供下次对比）
    save_snapshot(data["scores"], cycle_info)

    # ── Tab 7: 信号评价 ──
    from src.dashboard.signal_evaluation import evaluate_signals, format_signal_eval_html
    print("  [Tab7] 执行信号质量评估...")
    signal_eval_result = evaluate_signals(data["scores"], cycle_info)
    signal_eval_html = format_signal_eval_html(signal_eval_result)

    # ── Tab 8: 风险提示（动态关联当前数据） ──
    risk_html = build_risk_disclaimer_html(
        cycle_info=cycle_info,
        scores=data["scores"],
        signal_eval=signal_eval_result,
    )

    # ── Tab 9: 数据接口 ──
    api_doc_html = build_api_doc_html()

    # Tab 索引（合并后：快照0 趋势1 信号分析2 BTC周期3 | 系统信息子菜单）
    sys_base_idx = 4 if tab4_html else 3
    verify_idx = sys_base_idx
    eval_idx = sys_base_idx + 1
    risk_idx = sys_base_idx + 2
    api_idx = sys_base_idx + 3

    full_html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<title>P4 监控面板 — Crypto 先导信号</title>
<style>
  /* ── 设计令牌 ── */
  :root {{
    --bg-canvas: #0d1117;  --bg-surface: #161b22;
    --bg-overlay: #1c2128; --bg-inset: #21262d;
    --border-default: #30363d; --border-muted: #21262d;
    --text-primary: #e6edf3; --text-secondary: #c9d1d9;
    --text-muted: #8b949e;   --text-faint: #6e7681;
    --color-accent: #58a6ff; --color-success: #3fb950;
    --color-warning: #d29922; --color-danger: #f85149;
    --color-purple: #bc8cff; --color-gold: #e3b341;
    --radius-sm: 6px; --radius-md: 8px; --radius-lg: 12px;
    --shadow-card: 0 1px 3px rgba(0,0,0,0.3);
    --shadow-elevated: 0 4px 12px rgba(0,0,0,0.4);
    --transition-fast: 0.15s ease; --transition-normal: 0.25s ease;
  }}

  /* ── 基础 ── */
  body   {{ margin:0; background:var(--bg-canvas); color:var(--text-secondary); font-family:'Segoe UI',system-ui,sans-serif; }}

  /* ── Header ── */
  .header {{ background:var(--bg-surface); padding:16px 24px; border-bottom:1px solid var(--border-default);
             display:flex; justify-content:space-between; align-items:center; gap:16px; }}
  .header h1 {{ margin:0; font-size:20px; font-weight:700; color:var(--color-accent); flex-shrink:0; letter-spacing:-0.3px; }}
  .schedule {{ font-size:13px; color:var(--text-muted); text-align:right; flex:1; line-height:1.5; }}
  .refresh-area {{ display:flex; flex-direction:column; align-items:flex-end; gap:4px; }}
  #refreshBtn {{ background:var(--color-accent); color:#fff; border:none; padding:7px 16px; border-radius:var(--radius-sm);
                 cursor:pointer; font-size:13px; font-weight:600; white-space:nowrap;
                 transition:background var(--transition-fast), box-shadow var(--transition-fast); }}
  #refreshBtn:hover:not(:disabled) {{ background:#79c0ff; box-shadow:0 0 0 3px rgba(88,166,255,0.3); }}
  #refreshBtn:disabled {{ opacity:0.6; cursor:default; }}
  #refreshStatus {{ font-size:11px; color:var(--text-muted); max-width:400px; text-align:right; line-height:1.4; }}

  /* ── Tab 导航 ── */
  .tabs    {{ display:flex; background:var(--bg-surface); border-bottom:1px solid var(--border-default); padding:0 24px; }}
  .tab     {{ padding:12px 18px; cursor:pointer; color:var(--text-muted); border-bottom:2px solid transparent;
              font-size:13px; white-space:nowrap; flex-shrink:0;
              transition:color var(--transition-fast), background var(--transition-fast); }}
  .tab:hover {{ color:var(--text-secondary); background:rgba(88,166,255,0.04); }}
  .tab.active {{ color:var(--color-accent); border-bottom-color:var(--color-accent); }}
  .sys-dropdown {{ position:relative; display:inline-block; flex-shrink:0; }}
  .sys-dropdown .tab {{ display:inline-block; }}
  .sys-menu {{ position:absolute; right:0; top:100%; background:var(--bg-surface); border:1px solid var(--border-default);
               border-radius:0 0 var(--radius-sm) var(--radius-sm); min-width:160px; z-index:100;
               box-shadow:var(--shadow-elevated);
               opacity:0; transform:translateY(-4px); pointer-events:none;
               transition:opacity var(--transition-normal), transform var(--transition-normal); }}
  .sys-menu.show {{ opacity:1; transform:translateY(0); pointer-events:auto; }}
  .sys-menu-item {{ padding:10px 16px; color:var(--text-muted); cursor:pointer; font-size:13px;
                    white-space:nowrap; border-bottom:1px solid var(--border-muted);
                    transition:background var(--transition-fast), color var(--transition-fast); }}
  .sys-menu-item:hover {{ background:var(--bg-inset); color:var(--text-secondary); }}
  .sys-menu-item:last-child {{ border-bottom:none; }}
  .sys-menu-item.active {{ color:var(--color-accent); }}

  /* ── 内容区 ── */
  .content {{ padding:16px; }}
  .panel   {{ display:none; }}
  .panel.active {{ display:block; animation:fadeIn 0.25s ease; }}
  @keyframes fadeIn {{ from {{ opacity:0; transform:translateY(4px); }} to {{ opacity:1; transform:translateY(0); }} }}
  .chart-iframe {{ width:100%; height:1130px; border:none; display:block; }}

  /* ── Report 排版 ── */
  .report  {{ background:var(--bg-surface); border:1px solid var(--border-default); border-radius:var(--radius-md);
              padding:24px 32px; margin:16px auto 0; line-height:1.8; font-size:14px; max-width:960px; }}
  .report h2 {{ color:var(--color-accent); margin:20px 0 10px; padding-bottom:8px; border-bottom:1px solid var(--border-muted); }}
  .report h2:first-child {{ margin-top:0; }}
  .report h3 {{ color:var(--color-gold); border-left:3px solid var(--color-gold); padding-left:12px; margin:16px 0 8px; font-size:15px; }}
  .report h4 {{ color:var(--color-success); margin:12px 0 6px; }}
  .report h5 {{ color:#79c0ff; margin:10px 0 6px; }}
  .report p  {{ margin:6px 0; }}
  .report ul {{ padding-left:20px; margin:4px 0 8px; }}
  .report li {{ margin:2px 0; }}
  .report hr {{ border:none; border-top:1px solid var(--border-default); margin:16px 0; }}
  .report code {{ background:var(--bg-canvas); padding:2px 6px; border-radius:3px; color:#79c0ff; font-size:13px;
                  border:1px solid var(--border-muted); }}
  .report strong {{ color:#f0f6fc; }}

  /* ── 表格 ── */
  table  {{ border-collapse:collapse; width:100%; margin:12px 0; }}
  th,td  {{ padding:10px 14px; text-align:left; border:1px solid var(--border-default); font-size:13px;
            transition:background var(--transition-fast); }}
  th     {{ background:var(--bg-inset); color:var(--color-accent); }}
  tr:nth-child(even) {{ background:var(--bg-overlay); }}
  tr:hover {{ background:var(--bg-inset); }}
  table {{ display:block; overflow-x:auto; }}
  thead, tbody, tr {{ display:table; width:100%; table-layout:fixed; }}

  /* ── 公共组件 ── */
  .card {{ background:var(--bg-surface); border:1px solid var(--border-default); border-radius:var(--radius-md);
           padding:16px 20px; box-shadow:var(--shadow-card);
           transition:box-shadow var(--transition-normal), transform var(--transition-normal); }}
  .card:hover {{ box-shadow:var(--shadow-elevated); transform:translateY(-1px); }}
  .metric-card {{ background:var(--bg-surface); border:1px solid var(--border-default); border-radius:var(--radius-lg);
                  padding:20px 28px; text-align:center; min-width:180px;
                  transition:box-shadow var(--transition-normal), transform var(--transition-normal); }}
  .metric-card:hover {{ box-shadow:var(--shadow-elevated); transform:translateY(-2px); }}
  .metric-value {{ font-size:42px; font-weight:700; }}
  .metric-label {{ color:var(--text-muted); font-size:13px; margin-top:4px; }}
  .metric-sub {{ color:var(--text-faint); font-size:11px; }}
  .progress-bar {{ background:var(--bg-inset); border-radius:4px; height:18px; position:relative; }}
  .progress-fill {{ height:100%; border-radius:4px; transition:width 0.5s ease; }}
  .banner {{ background:var(--bg-surface); border:1px solid var(--border-default); border-radius:var(--radius-sm);
             padding:10px 16px; margin-bottom:12px; font-size:13px; color:var(--text-secondary);
             display:flex; align-items:center; flex-wrap:wrap; gap:6px; }}
  .section-title {{ color:var(--color-gold); border-left:3px solid var(--color-gold); padding-left:12px;
                    margin:16px 0 8px; font-size:15px; font-weight:600; }}
  .chart-caption {{ font-size:11px; color:var(--text-muted); padding:6px 10px 8px;
                    border-top:1px solid var(--border-muted); background:rgba(22,27,34,0.5); }}
  .divider {{ height:1px; margin:16px 0; background:linear-gradient(90deg, transparent, var(--border-default), transparent); }}
  .table-primary th {{ background:#1a2332; font-size:14px; }}
  .table-secondary {{ font-size:12px; opacity:0.9; }}
  .toc-link {{ display:inline-block; padding:4px 10px; margin:2px; border-radius:var(--radius-sm);
               background:var(--bg-overlay); color:var(--text-muted); text-decoration:none; font-size:12px;
               transition:background var(--transition-fast), color var(--transition-fast); }}
  .toc-link:hover {{ background:var(--bg-inset); color:var(--color-accent); }}

  /* ── 响应式 ── */
  @media (max-width:900px) {{
    .header {{ flex-wrap:wrap; padding:12px 16px; }}
    .header h1 {{ font-size:17px; }}
    .schedule {{ text-align:left; flex:unset; width:100%; }}
    .report {{ padding:16px 18px; font-size:13px; }}
    .chart-iframe {{ height:900px; }}
  }}
  @media (max-width:600px) {{
    .tabs {{ overflow-x:auto; }}
    .tab {{ padding:10px 12px; font-size:12px; }}
    .chart-iframe {{ height:600px; }}
    .report {{ padding:12px 14px; font-size:13px; }}
    .header h1 {{ font-size:16px; }}
    .metric-card {{ min-width:140px; padding:14px 16px; }}
    .metric-value {{ font-size:32px; }}
  }}
</style>
</head>
<body>
<div class="header">
  <h1>📡 P4 Crypto 先导信号监控面板{cycle_badge}</h1>
  <div class="schedule">
    <div>📅 本次更新：{last}</div>
    <div>⏰ 下次更新：{nxt}（每日 08:00 UTC 自动采集）</div>
  </div>
  <div class="refresh-area">
    {'<div style="color:#3fb950;font-size:12px;">每日自动更新</div>' if STATIC_DEPLOY else '<button id="refreshBtn" onclick="runRefresh()">🔄 立即采集</button>'}
    <div id="refreshStatus"></div>
  </div>
</div>
<div class="tabs">
  <div class="tab active" data-idx="0" onclick="switchTab(0)">📸 当前快照</div>
  <div class="tab"        data-idx="1" onclick="switchTab(1)">📈 周度趋势</div>
  <div class="tab"        data-idx="2" onclick="switchTab(2)">📊 信号分析</div>
  {tab4_tab}
  <div class="sys-dropdown" id="sysDropdown">
    <div class="tab" onclick="toggleSysMenu(event)">⚙️ 系统信息 ▾</div>
    <div class="sys-menu" id="sysMenu">
      <div class="sys-menu-item" onclick="event.stopPropagation();switchTab({verify_idx});closeSysMenu()">🔍 数据校验</div>
      <div class="sys-menu-item" onclick="event.stopPropagation();switchTab({eval_idx});closeSysMenu()">📊 信号评价</div>
      <div class="sys-menu-item" onclick="event.stopPropagation();switchTab({risk_idx});closeSysMenu()">⚠️ 风险提示</div>
      <div class="sys-menu-item" onclick="event.stopPropagation();switchTab({api_idx});closeSysMenu()">🔌 数据接口</div>
    </div>
  </div>
</div>
<div class="content">
  <div class="panel active" id="panel0">
    {change_banner_html}
    <iframe class="chart-iframe" srcdoc="{tab1_srcdoc}"></iframe>
  </div>
  <div class="panel"        id="panel1">
    <iframe class="chart-iframe" src="p4_tab2.html?v={_ver}" loading="lazy"></iframe>
  </div>
  <div class="panel"        id="panel2">
    <iframe class="chart-iframe" src="p4_tab3.html?v={_ver}" loading="lazy"></iframe>
    <div class="divider"></div>
    <div class="report" style="margin-top:0;border-top:none;border-radius:0 0 8px 8px;">{report_html}</div>
  </div>
  {tab4_panel}
  <div class="panel"        id="panel{verify_idx}">
    <div class="report">{verify_html}</div>
  </div>
  <div class="panel"        id="panel{eval_idx}">
    <div class="report">{signal_eval_html}</div>
  </div>
  <div class="panel"        id="panel{risk_idx}">
    <div class="report">{risk_html}</div>
  </div>
  <div class="panel"        id="panel{api_idx}">
    <div class="report">{api_doc_html}</div>
  </div>
</div>
<script>
{REFRESH_JS}
function switchTab(idx) {{
  // 清除所有 tab 和 panel 的 active
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.sys-menu-item').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  // 激活目标 panel
  var panel = document.getElementById('panel' + idx);
  if (panel) panel.classList.add('active');
  // 激活对应 tab（主 tab 通过 data-idx 匹配）
  document.querySelectorAll('.tab[data-idx]').forEach(t => {{
    if (parseInt(t.getAttribute('data-idx')) === idx) t.classList.add('active');
  }});
  // 系统子菜单项高亮
  var sysIdxs = [{verify_idx},{eval_idx},{risk_idx},{api_idx}];
  if (sysIdxs.includes(idx)) {{
    document.querySelector('#sysDropdown .tab').classList.add('active');
    document.querySelectorAll('.sys-menu-item').forEach(function(item, i) {{
      if (sysIdxs[i] === idx) item.classList.add('active');
    }});
  }}
}}
function toggleSysMenu(e) {{
  e.stopPropagation();
  document.getElementById('sysMenu').classList.toggle('show');
}}
function closeSysMenu() {{
  document.getElementById('sysMenu').classList.remove('show');
}}
document.addEventListener('click', function() {{ closeSysMenu(); }});
</script>
</body>
</html>"""

    OUT_FILE.parent.mkdir(exist_ok=True)
    # 写带时间戳的文件名，彻底绕过浏览器缓存
    ts_file = OUT_FILE.parent / f"p4_dashboard_{_ver}.html"
    ts_file.write_text(full_html, encoding="utf-8")
    # 同时覆盖固定名称文件，方便脚本引用
    OUT_FILE.write_text(full_html, encoding="utf-8")
    # 清理7天前的旧版本（保留最近3个）
    old_files = sorted(OUT_FILE.parent.glob("p4_dashboard_*.html"),
                       key=lambda f: f.stat().st_mtime, reverse=True)
    for f in old_files[3:]:
        try: f.unlink()
        except Exception: pass
    print(f"Dashboard 已生成: {ts_file}")
    print(f"  Tab2: {TAB2_FILE}")
    print(f"  Tab3: {TAB3_FILE}")
    if tab4_html:
        print(f"  Tab4: {TAB4_FILE}")
    return ts_file


if __name__ == "__main__":
    out = build_dashboard()
    import webbrowser
    webbrowser.open(str(out))
