"""
变化追踪模块 — 对比当前与上次快照，生成变化摘要
存储位置: data/p4_snapshot.json
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

ROOT = Path(__file__).parent.parent
SNAPSHOT_FILE = ROOT / "data" / "p4_snapshot.json"


def _serialize_scores(scores: pd.DataFrame) -> list[dict]:
    """将 scores DataFrame 转为可 JSON 序列化的列表"""
    cols = ["name", "tvl_b", "change_7d", "commits_4w",
            "tvl_momentum", "dev_score", "efficiency_score",
            "opportunity_score", "quadrant"]
    keep = [c for c in cols if c in scores.columns]
    records = scores[keep].to_dict("records")
    # 确保浮点数可序列化
    for r in records:
        for k, v in r.items():
            if isinstance(v, float) and pd.notna(v):
                r[k] = round(v, 2)
            elif pd.isna(v):
                r[k] = None
    return records


def save_snapshot(scores: pd.DataFrame, cycle_info: dict = None):
    """保存当前快照到 JSON 文件"""
    snapshot = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "scores": _serialize_scores(scores),
    }
    if cycle_info:
        snapshot["cycle"] = {
            "phase": cycle_info.get("phase", ""),
            "phase_cn": cycle_info.get("phase_cn", ""),
            "progress_pct": round(cycle_info.get("progress_pct", 0), 4),
        }
    # 读取已有快照，将 current 降级为 previous
    data = {"current": snapshot}
    if SNAPSHOT_FILE.exists():
        try:
            old = json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))
            old_current = old.get("current")
            if old_current:
                data["previous"] = old_current
        except (json.JSONDecodeError, KeyError):
            pass
    SNAPSHOT_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                            encoding="utf-8")


def load_previous_snapshot() -> Optional[dict]:
    """加载上一次的快照（文件中 current 字段，即最近一次保存的数据）"""
    if not SNAPSHOT_FILE.exists():
        return None
    try:
        data = json.loads(SNAPSHOT_FILE.read_text(encoding="utf-8"))
        return data.get("current")
    except (json.JSONDecodeError, KeyError):
        return None


def compute_changes(scores: pd.DataFrame, cycle_info: dict = None) -> Optional[dict]:
    """
    对比当前数据与上次快照，返回变化摘要。
    首次运行（无历史快照）返回 None。
    """
    prev = load_previous_snapshot()
    if not prev:
        return None

    prev_time = prev.get("generated_at", "未知")
    prev_scores = {r["name"]: r for r in prev.get("scores", [])}
    curr_scores = {r["name"]: r for r in _serialize_scores(scores)}

    changes = {
        "prev_time": prev_time,
        "score_changes": [],      # 评分变化
        "quadrant_migrations": [], # 象限迁移
        "ranking_changes": [],     # 排名变化
        "cycle_change": None,      # 周期变化
        "total_tvl_change": None,  # 总 TVL 变化
    }

    # 当前排名
    curr_rank = {name: i + 1 for i, name in
                 enumerate(scores.sort_values("opportunity_score", ascending=False)["name"])}

    # 上次排名
    prev_sorted = sorted(prev.get("scores", []),
                         key=lambda x: x.get("opportunity_score", 0), reverse=True)
    prev_rank = {r["name"]: i + 1 for i, r in enumerate(prev_sorted)}

    # 总 TVL
    curr_total_tvl = sum(r.get("tvl_b", 0) or 0 for r in curr_scores.values())
    prev_total_tvl = sum(r.get("tvl_b", 0) or 0 for r in prev_scores.values())
    if prev_total_tvl > 0:
        tvl_delta = curr_total_tvl - prev_total_tvl
        tvl_pct = tvl_delta / prev_total_tvl * 100
        if abs(tvl_pct) >= 0.1:  # 过滤 <0.1% 的噪声
            changes["total_tvl_change"] = {
                "prev": round(prev_total_tvl, 2),
                "curr": round(curr_total_tvl, 2),
                "delta": round(tvl_delta, 2),
                "pct": round(tvl_pct, 1),
            }

    # 逐链对比
    all_names = set(curr_scores.keys()) | set(prev_scores.keys())
    for name in sorted(all_names):
        curr = curr_scores.get(name, {})
        prev_r = prev_scores.get(name, {})
        if not curr or not prev_r:
            continue

        # 评分变化
        cs = curr.get("opportunity_score")
        ps = prev_r.get("opportunity_score")
        if cs is not None and ps is not None:
            delta = round(cs - ps, 1)
            if abs(delta) >= 0.5:  # 过滤噪声
                changes["score_changes"].append({
                    "name": name, "prev": ps, "curr": cs, "delta": delta
                })

        # 象限迁移
        cq = curr.get("quadrant", "")
        pq = prev_r.get("quadrant", "")
        if cq and pq and cq != pq:
            changes["quadrant_migrations"].append({
                "name": name, "from": pq, "to": cq
            })

        # 排名变化
        cr = curr_rank.get(name)
        pr = prev_rank.get(name)
        if cr is not None and pr is not None and cr != pr:
            changes["ranking_changes"].append({
                "name": name, "from": pr, "to": cr,
                "delta": pr - cr  # 正数=上升
            })

    # 排序：按 delta 绝对值降序
    changes["score_changes"].sort(key=lambda x: abs(x["delta"]), reverse=True)
    changes["ranking_changes"].sort(key=lambda x: abs(x["delta"]), reverse=True)

    # 周期变化
    if cycle_info:
        prev_cycle = prev.get("cycle", {})
        if prev_cycle:
            curr_phase = cycle_info.get("phase_cn", "")
            prev_phase = prev_cycle.get("phase_cn", "")
            curr_progress = cycle_info.get("progress_pct", 0)
            prev_progress = prev_cycle.get("progress_pct", 0)
            if curr_phase != prev_phase or abs(curr_progress - prev_progress) > 0.001:
                changes["cycle_change"] = {
                    "prev_phase": prev_phase,
                    "curr_phase": curr_phase,
                    "prev_progress": round(prev_progress * 100, 1),
                    "curr_progress": round(curr_progress * 100, 1),
                    "phase_changed": curr_phase != prev_phase,
                }

    return changes


def format_changes_html(changes: Optional[dict]) -> str:
    """
    生成变化追踪 HTML 摘要条，嵌入 Tab 1 顶部。
    无变化或首次运行时返回简短提示。
    """
    if changes is None:
        return _wrap_banner(
            "🆕 首次生成快照，下次更新后将显示变化追踪",
            "#8b949e"
        )

    prev_time = changes.get("prev_time", "未知")
    sections = []

    # 总 TVL 变化
    tvl_c = changes.get("total_tvl_change")
    if tvl_c:
        arrow = "↑" if tvl_c["pct"] > 0 else "↓"
        color = "#3fb950" if tvl_c["pct"] > 0 else "#f85149"
        sections.append(
            f'<span style="color:{color};font-weight:600;">'
            f'TVL {arrow} ${abs(tvl_c["delta"]):.1f}B ({tvl_c["pct"]:+.1f}%)'
            f'</span>'
        )

    # 周期变化
    cyc = changes.get("cycle_change")
    if cyc:
        if cyc["phase_changed"]:
            sections.append(
                f'<span style="color:#e3b341;font-weight:600;">'
                f'⚡ 周期阶段切换：{cyc["prev_phase"]} → {cyc["curr_phase"]}'
                f'</span>'
            )
        else:
            delta_p = cyc["curr_progress"] - cyc["prev_progress"]
            sections.append(
                f'<span style="color:#bc8cff;">'
                f'₿ {cyc["curr_phase"]} {cyc["curr_progress"]:.0f}% '
                f'({delta_p:+.1f}pp)'
                f'</span>'
            )

    # 象限迁移（最重要的信号）
    migs = changes.get("quadrant_migrations", [])
    if migs:
        for m in migs:
            sections.append(
                f'<span style="color:#58a6ff;font-weight:600;">'
                f'🔄 {m["name"]}：{m["from"]} → {m["to"]}'
                f'</span>'
            )

    # 评分变化 Top-3
    sc = changes.get("score_changes", [])[:3]
    if sc:
        parts = []
        for s in sc:
            arrow = "↑" if s["delta"] > 0 else "↓"
            color = "#3fb950" if s["delta"] > 0 else "#f85149"
            parts.append(
                f'<span style="color:{color};">{s["name"]} {arrow}{abs(s["delta"]):.1f}</span>'
            )
        sections.append("评分变化：" + "　".join(parts))

    # 排名变化
    rk = changes.get("ranking_changes", [])
    if rk:
        parts = []
        for r in rk:
            arrow = "↑" if r["delta"] > 0 else "↓"
            color = "#3fb950" if r["delta"] > 0 else "#f85149"
            parts.append(
                f'<span style="color:{color};">{r["name"]} {arrow}{abs(r["delta"])}</span>'
            )
        sections.append("排名：" + "　".join(parts))

    if not sections:
        return _wrap_banner(
            f"📊 与上次（{prev_time}）相比无显著变化",
            "#8b949e"
        )

    body = '<span style="margin-right:16px;">　</span>'.join(sections)
    return _wrap_banner(
        f'<span style="color:#8b949e;font-size:12px;">vs {prev_time}</span>'
        f'<span style="margin:0 12px;color:#30363d;">|</span>{body}',
        "#58a6ff"
    )


def _wrap_banner(content: str, accent: str) -> str:
    return (
        f'<div style="background:#161b22;border:1px solid #30363d;border-left:3px solid {accent};'
        f'border-radius:6px;padding:10px 16px;margin-bottom:12px;font-size:13px;'
        f'color:#c9d1d9;display:flex;align-items:center;flex-wrap:wrap;gap:6px;">'
        f'{content}</div>'
    )
