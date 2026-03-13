"""
P4 — 信号质量评估模块
对每个信号维度进行系统性质量评估，输出结构化的信号质量报告。
核心定位：给每个信号打一个"可信度分数"，并解释为什么。

评估框架（5 个维度）:
  1. 数据质量分 (Data Quality)     — 新鲜度、覆盖率、来源可靠性
  2. 独立性分析 (Independence)      — 信号间 Spearman 相关 + 有效维度数
  3. 区分度评估 (Discrimination)    — 变异系数 CV / 四分位距 IQR
  4. 时效特征   (Temporal Profile)  — 领先/同步/滞后 + 更新频率
  5. 周期适用性 (Phase Relevance)   — 当前 BTC 周期阶段下的信号可靠性
"""

import numpy as np
import pandas as pd
from datetime import datetime, timezone


# ── 信号元数据定义 ──────────────────────────────────────────────
# 每个信号的静态属性（不依赖数据计算的部分）

SIGNAL_META = {
    "tvl_momentum": {
        "name_cn": "TVL 动量",
        "name_en": "TVL Momentum",
        "temporal": "同步",
        "temporal_en": "Coincident",
        "update_freq": "日级",
        "update_freq_en": "Daily",
        "data_source": "DeFiLlama API",
        "source_type": "api",          # api / hardcoded / mixed
        "description": "基于 7 日和 1 日 TVL 变化率的归一化复合得分",
        "lead_lag_note": "TVL 变化与市场情绪同步，领先价格 2-4 周",
    },
    "dev_score": {
        "name_cn": "开发者活跃度",
        "name_en": "Developer Activity",
        "temporal": "领先",
        "temporal_en": "Leading",
        "update_freq": "周级",
        "update_freq_en": "Weekly",
        "data_source": "GitHub Commits List API",
        "source_type": "api",
        "description": "基于 4 周和 1 周提交数的归一化复合得分",
        "lead_lag_note": "开发者活跃领先 TVL 4-8 周，领先价格 6-12 周",
    },
    "efficiency_score": {
        "name_cn": "资本效率",
        "name_en": "Capital Efficiency",
        "temporal": "领先",
        "temporal_en": "Leading",
        "update_freq": "周级",
        "update_freq_en": "Weekly",
        "data_source": "GitHub + DeFiLlama",
        "source_type": "api",
        "description": "开发投入相对 TVL 规模的比值（dev_per_tvl 归一化）",
        "lead_lag_note": "高效率链通常在下一轮周期中表现更好，属结构性领先信号",
    },
    "quadrant": {
        "name_cn": "象限分类",
        "name_en": "Quadrant Classification",
        "temporal": "滞后",
        "temporal_en": "Lagging",
        "update_freq": "周级",
        "update_freq_en": "Weekly",
        "data_source": "TVL + GitHub 复合",
        "source_type": "derived",
        "description": "基于 TVL 动量和开发活跃度中位数的四象限分类",
        "lead_lag_note": "综合多个维度的衍生分类，本身不产生新信息",
    },
    "opportunity_score": {
        "name_cn": "综合机会评分",
        "name_en": "Opportunity Score",
        "temporal": "滞后",
        "temporal_en": "Lagging",
        "update_freq": "周级",
        "update_freq_en": "Weekly",
        "data_source": "三因子加权复合",
        "source_type": "derived",
        "description": "TVL动量×权重 + 开发活跃度×权重 + 资本效率×权重",
        "lead_lag_note": "加权综合得分，信息量不超过子信号之和",
    },
}

# 各 BTC 周期阶段下，每个信号的适用性评分 (0-100) 和说明
PHASE_RELEVANCE = {
    "Post-Halving Buildup": {
        "tvl_momentum":     (60, "减半后市场蓄力，TVL 变化偏平稳，信号区分度一般"),
        "dev_score":        (85, "减半蓄力期开发活跃度是筛选有潜力项目的核心信号"),
        "efficiency_score": (80, "蓄力期高效率链后续爆发概率高"),
        "quadrant":         (50, "象限分类在温和市场中区分度有限"),
        "opportunity_score":(65, "综合评分受周期权重调整影响，参考价值中等"),
    },
    "Main Bull Run": {
        "tvl_momentum":     (90, "主升浪期间资金流入信号最可靠，TVL 动量高度有效"),
        "dev_score":        (50, "主升浪中资金涌入是主导信号，开发指标易被赏金/空投等非有机活动稀释"),
        "efficiency_score": (40, "主升浪资金充裕推高 TVL，效率比值被压缩，区分度下降"),
        "quadrant":         (70, "资本驱动 vs 强势增长的区分在牛市中有意义"),
        "opportunity_score":(70, "牛市中 TVL 权重上调，综合评分偏向资金面"),
    },
    "Distribution & Correction": {
        "tvl_momentum":     (40, "冲顶回落期 TVL 大幅波动是常态，信噪比低"),
        "dev_score":        (80, "回调期开发者是否坚持开发是判断基本面的核心"),
        "efficiency_score": (60, "TVL 下降导致效率指标被动抬升，需谨慎解读"),
        "quadrant":         (55, "象限分类在剧烈波动市场中频繁切换，稳定性差"),
        "opportunity_score":(55, "综合评分受 TVL 噪声干扰，可信度降低"),
    },
    "Bear Market Bottom": {
        "tvl_momentum":     (30, "深熊 TVL 触底，微小变动被放大，信号噪声极高"),
        "dev_score":        (90, "熊市中坚持开发的项目最有潜力，核心筛选信号"),
        "efficiency_score": (95, "熊市效率得分最有区分度：低 TVL + 高开发 = 被严重低估"),
        "quadrant":         (60, "价值洼地象限在熊市中有逆向指示意义"),
        "opportunity_score":(70, "熊市权重大幅偏向开发+效率，综合评分有参考价值"),
    },
    "Recovery & Accumulation": {
        "tvl_momentum":     (70, "复苏期 TVL 开始回升，动量信号重新变得可靠"),
        "dev_score":        (85, "复苏期持续活跃的开发者是最佳积累标的"),
        "efficiency_score": (80, "效率得分帮助发现被低估的复苏标的"),
        "quadrant":         (65, "价值洼地 → 强势增长的迁移方向是积累期核心信号"),
        "opportunity_score":(75, "三因子在复苏期较为均衡，综合评分参考价值较高"),
    },
    "Pre-Halving Rally": {
        "tvl_momentum":     (75, "减半预热期资金预期流入，TVL 动量有效"),
        "dev_score":        (70, "减半前开发活跃度反映下一轮准备程度"),
        "efficiency_score": (65, "效率指标在预热期参考价值中等"),
        "quadrant":         (60, "象限分类有参考意义但不是核心决策因素"),
        "opportunity_score":(70, "权重接近基准，综合评分较为平衡"),
    },
}


# ── 核心评估函数 ──────────────────────────────────────────────

def evaluate_signals(scores_df: pd.DataFrame, cycle_info: dict) -> dict:
    """
    对 P4 监控面板的所有信号维度进行系统性质量评估。

    Args:
        scores_df: compute_opportunity_scores() 返回的 DataFrame
        cycle_info: get_current_cycle_info() 返回的周期信息

    Returns:
        {
            "overall_confidence": int,
            "effective_independent_signals": float,
            "current_phase_note": str,
            "correlation_matrix": dict,       # 信号间相关矩阵
            "per_signal": { signal_key: {...}, ... },
            "limitations": [str, ...],
        }
    """
    phase_en = cycle_info.get("phase_en", "Distribution & Correction")
    phase_cn = cycle_info.get("phase_cn", "冲顶回落")

    # 提取用于分析的信号列
    signal_cols = ["tvl_momentum", "dev_score", "efficiency_score"]
    available_cols = [c for c in signal_cols if c in scores_df.columns]

    if not available_cols or scores_df.empty:
        return _empty_result(phase_cn)

    signal_data = scores_df[available_cols].copy()
    n_chains = len(signal_data)

    # ── 1. 独立性分析（Spearman 相关） ──
    corr_matrix, effective_dims = _calc_independence(signal_data)

    # ── 2. 区分度评估（变异系数 CV） ──
    discrimination = _calc_discrimination(signal_data)

    # ── 3. 数据质量评估 ──
    data_quality = _calc_data_quality(scores_df)

    # ── 4. 逐信号汇总 ──
    per_signal = {}
    phase_relevance_map = PHASE_RELEVANCE.get(phase_en, {})

    for sig_key in ["tvl_momentum", "dev_score", "efficiency_score",
                     "quadrant", "opportunity_score"]:
        meta = SIGNAL_META.get(sig_key, {})

        # 数据质量分
        dq = data_quality.get(sig_key, 50)

        # 区分度分
        disc = discrimination.get(sig_key, 50)

        # 周期适用性
        pr_tuple = phase_relevance_map.get(sig_key, (50, ""))
        pr_score = pr_tuple[0]
        pr_note = pr_tuple[1]

        # 综合置信度 = 加权平均（数据质量 30% + 区分度 30% + 周期适用性 40%）
        confidence = int(round(dq * 0.30 + disc * 0.30 + pr_score * 0.40))

        per_signal[sig_key] = {
            "name_cn": meta.get("name_cn", sig_key),
            "name_en": meta.get("name_en", sig_key),
            "confidence": confidence,
            "data_quality": dq,
            "discrimination": disc,
            "phase_relevance": pr_score,
            "temporal": meta.get("temporal", "未知"),
            "temporal_en": meta.get("temporal_en", "Unknown"),
            "update_freq": meta.get("update_freq", "未知"),
            "data_source": meta.get("data_source", "未知"),
            "source_type": meta.get("source_type", "unknown"),
            "lead_lag_note": meta.get("lead_lag_note", ""),
            "phase_note": pr_note,
            "description": meta.get("description", ""),
        }

    # ── 5. 总体置信度 ──
    # 仅基于三个基础信号（排除衍生信号）
    base_signals = ["tvl_momentum", "dev_score", "efficiency_score"]
    base_confidences = [per_signal[s]["confidence"] for s in base_signals
                        if s in per_signal]
    overall = int(round(np.mean(base_confidences))) if base_confidences else 50

    # 独立性惩罚：如果有效维度数远低于信号数，降低总体置信度
    if effective_dims < len(base_signals) * 0.6:
        penalty = int((len(base_signals) - effective_dims) * 5)
        overall = max(20, overall - penalty)

    # ── 6. 当前阶段总结 ──
    phase_note = _generate_phase_note(phase_cn, phase_en, per_signal)

    # ── 7. 局限性声明 ──
    limitations = _generate_limitations(n_chains, effective_dims)

    return {
        "overall_confidence": overall,
        "effective_independent_signals": round(effective_dims, 1),
        "current_phase_en": phase_en,
        "current_phase_cn": phase_cn,
        "current_phase_note": phase_note,
        "n_chains": n_chains,
        "correlation_matrix": corr_matrix,
        "per_signal": per_signal,
        "limitations": limitations,
    }


# ── 内部计算函数 ──────────────────────────────────────────────

def _empty_result(phase_cn: str) -> dict:
    return {
        "overall_confidence": 0,
        "effective_independent_signals": 0,
        "current_phase_cn": phase_cn,
        "current_phase_note": "数据不足，无法评估",
        "n_chains": 0,
        "correlation_matrix": {},
        "per_signal": {},
        "limitations": ["数据为空，所有评估无效"],
    }


def _calc_independence(signal_data: pd.DataFrame) -> tuple[dict, float]:
    """
    计算信号间 Spearman 相关系数矩阵，估算有效独立信号数。

    有效独立维度数 = N / (1 + (N-1) * mean_abs_corr)
    （信息论近似：当所有信号完全独立时 = N，完全相关时 = 1）
    """
    n_signals = signal_data.shape[1]
    if n_signals < 2:
        return {}, float(n_signals)

    corr = signal_data.corr(method="spearman")

    # 提取上三角的绝对相关系数
    abs_corrs = []
    corr_dict = {}
    cols = corr.columns.tolist()
    for i in range(len(cols)):
        corr_dict[cols[i]] = {}
        for j in range(len(cols)):
            val = round(float(corr.iloc[i, j]), 3)
            corr_dict[cols[i]][cols[j]] = val
            if i < j:
                abs_corrs.append(abs(val))

    mean_abs_corr = np.mean(abs_corrs) if abs_corrs else 0.0
    effective_dims = n_signals / (1 + (n_signals - 1) * mean_abs_corr)

    return corr_dict, effective_dims


def _calc_discrimination(signal_data: pd.DataFrame) -> dict:
    """
    计算每个信号的区分度评分（基于变异系数 CV）。
    CV < 0.1 → 区分度不足 (score < 30)
    CV 0.1-0.3 → 区分度一般 (score 30-60)
    CV 0.3-0.6 → 区分度良好 (score 60-80)
    CV > 0.6 → 区分度优秀 (score 80-100)
    """
    result = {}
    for col in signal_data.columns:
        vals = signal_data[col].dropna()
        if len(vals) < 2:
            result[col] = 50
            continue

        mean_val = vals.mean()
        std_val = vals.std()

        if abs(mean_val) < 1e-10:
            # 均值接近0时，用 IQR / median 作替代
            q75, q25 = vals.quantile(0.75), vals.quantile(0.25)
            iqr = q75 - q25
            median_val = vals.median()
            cv = iqr / abs(median_val) if abs(median_val) > 1e-10 else 0
        else:
            cv = std_val / abs(mean_val)

        # CV → 区分度评分映射
        if cv < 0.1:
            score = int(cv / 0.1 * 30)
        elif cv < 0.3:
            score = 30 + int((cv - 0.1) / 0.2 * 30)
        elif cv < 0.6:
            score = 60 + int((cv - 0.3) / 0.3 * 20)
        else:
            score = min(100, 80 + int((cv - 0.6) / 0.4 * 20))

        result[col] = score

    # 衍生信号的区分度：继承基础信号的平均值
    base_avg = int(np.mean([result.get(c, 50) for c in signal_data.columns]))
    result["quadrant"] = max(20, base_avg - 15)  # 分类变量区分度天然较低
    result["opportunity_score"] = base_avg  # 综合评分的区分度 ≈ 子信号平均

    return result


def _calc_data_quality(scores_df: pd.DataFrame) -> dict:
    """
    评估每个信号的数据质量（新鲜度 + 覆盖率 + 来源可靠性）。
    """
    n_chains = len(scores_df)
    result = {}

    for sig_key in ["tvl_momentum", "dev_score", "efficiency_score",
                     "quadrant", "opportunity_score"]:
        meta = SIGNAL_META.get(sig_key, {})
        source_type = meta.get("source_type", "unknown")

        # 来源可靠性基准分
        if source_type == "api":
            base_score = 80
        elif source_type == "derived":
            base_score = 65  # 衍生信号不产生新信息
        else:
            base_score = 50

        # 覆盖率：检查非零非空数据
        if sig_key in scores_df.columns:
            col = scores_df[sig_key]
            valid_count = col.notna().sum()
            if col.dtype in ("float64", "int64", "float32", "int32"):
                non_zero = (col.abs() > 1e-10).sum()
            else:
                # 字符串列（如 quadrant）：非空即有效
                non_zero = (col.astype(str).str.len() > 0).sum()
            coverage = non_zero / n_chains if n_chains > 0 else 0

            # 覆盖率调整 (±20 分)
            coverage_adj = int((coverage - 0.5) * 40)  # 50%覆盖=0, 100%=+20, 0%=-20
        else:
            coverage_adj = -10

        # 特殊处理：dev_score 可能有多条链缺失 GitHub 数据
        if sig_key == "dev_score" and "commits_4w" in scores_df.columns:
            has_github = (scores_df["commits_4w"] > 0).sum()
            github_coverage = has_github / n_chains if n_chains > 0 else 0
            if github_coverage < 0.5:
                coverage_adj -= 15  # GitHub 覆盖不足额外扣分

        result[sig_key] = max(10, min(100, base_score + coverage_adj))

    return result


def _generate_phase_note(phase_cn: str, phase_en: str,
                         per_signal: dict) -> str:
    """生成当前周期阶段的信号使用建议"""
    # 找出当前阶段最可靠和最不可靠的信号
    base_signals = ["tvl_momentum", "dev_score", "efficiency_score"]
    sorted_sigs = sorted(base_signals,
                         key=lambda s: per_signal.get(s, {}).get("phase_relevance", 50),
                         reverse=True)

    best = per_signal.get(sorted_sigs[0], {})
    worst = per_signal.get(sorted_sigs[-1], {})

    return (
        f"{phase_cn}阶段，"
        f"最可靠信号：{best.get('name_cn', '?')}（适用性 {best.get('phase_relevance', '?')}分），"
        f"最需谨慎：{worst.get('name_cn', '?')}（适用性 {worst.get('phase_relevance', '?')}分）。"
        f"{worst.get('phase_note', '')}"
    )


def _generate_limitations(n_chains: int, effective_dims: float) -> list[str]:
    """生成评估局限性声明"""
    limits = []

    if n_chains < 30:
        limits.append(
            f"样本量不足：仅 {n_chains} 条链的截面数据，"
            f"相关系数和区分度的统计可靠性有限（建议 N≥30）"
        )

    limits.append(
        f"有效独立信号数约 {effective_dims:.1f}（名义 3 个基础信号），"
        f"信号间存在共线性，综合评分的信息增量有限"
    )

    limits.append(
        "周期适用性评分基于定性判断（N=3 历史周期），非统计回测结果"
    )

    limits.append(
        "区分度评估基于当前截面，不反映信号的时序预测能力"
    )

    limits.append(
        "所有信号均为 min-max 归一化的相对排名，非绝对值信号；"
        "新链加入或退出监控列表会改变所有链的得分"
    )

    return limits


# ── HTML 格式化（供 p4_dashboard.py 调用） ──────────────────────

def format_signal_eval_html(eval_result: dict) -> str:
    """将信号评估结果格式化为 Dashboard HTML"""
    overall = eval_result.get("overall_confidence", 0)
    eff_dims = eval_result.get("effective_independent_signals", 0)
    phase_cn = eval_result.get("current_phase_cn", "未知")
    phase_note = eval_result.get("current_phase_note", "")
    n_chains = eval_result.get("n_chains", 0)
    per_signal = eval_result.get("per_signal", {})
    corr_matrix = eval_result.get("correlation_matrix", {})
    limitations = eval_result.get("limitations", [])

    html = []

    # ── 标题 ──
    html.append(f"""
    <div style="margin-bottom:24px;">
      <h2 style="color:#58a6ff;margin:0 0 8px;">📊 信号质量评估报告</h2>
      <div style="color:#8b949e;font-size:13px;">
        评估范围：{n_chains} 条链 × 5 个信号维度 | 当前周期阶段：{phase_cn}
      </div>
    </div>
    """)

    # ── 总体置信度仪表盘 ──
    overall_color = _confidence_color(overall)
    html.append(f"""
    <div style="display:flex;gap:24px;margin-bottom:24px;flex-wrap:wrap;">
      <div style="background:#161b22;border:1px solid #30363d;border-radius:12px;
                  padding:20px 28px;text-align:center;min-width:180px;">
        <div style="font-size:42px;font-weight:700;color:{overall_color};">{overall}</div>
        <div style="color:#8b949e;font-size:13px;margin-top:4px;">总体置信度</div>
        <div style="color:#6e7681;font-size:11px;">（0-100，越高越可信）</div>
      </div>
      <div style="background:#161b22;border:1px solid #30363d;border-radius:12px;
                  padding:20px 28px;text-align:center;min-width:180px;">
        <div style="font-size:42px;font-weight:700;color:#58a6ff;">{eff_dims}</div>
        <div style="color:#8b949e;font-size:13px;margin-top:4px;">有效独立信号数</div>
        <div style="color:#6e7681;font-size:11px;">（名义 3 个基础信号）</div>
      </div>
      <div style="background:#161b22;border:1px solid #30363d;border-radius:12px;
                  padding:20px 28px;flex:1;min-width:300px;">
        <div style="color:#e3b341;font-size:14px;font-weight:600;margin-bottom:8px;">
          ⚡ 当前阶段建议
        </div>
        <div style="color:#c9d1d9;font-size:13px;line-height:1.6;">{phase_note}</div>
      </div>
    </div>
    """)

    # ── 信号质量雷达图（CSS 纯文字版，兼容性最好） ──
    html.append("""
    <h3 style="color:#e3b341;border-left:3px solid #e3b341;padding-left:10px;">
      逐信号质量评估
    </h3>
    """)

    # 信号质量表格
    html.append("""
    <table>
      <tr>
        <th style="width:14%;">信号</th>
        <th style="width:8%;">置信度</th>
        <th style="width:8%;">数据质量</th>
        <th style="width:8%;">区分度</th>
        <th style="width:10%;">阶段适用性</th>
        <th style="width:8%;">时效性</th>
        <th style="width:8%;">更新频率</th>
        <th style="width:36%;">当前阶段说明</th>
      </tr>
    """)

    # 按置信度排序
    sorted_signals = sorted(per_signal.items(),
                            key=lambda x: x[1].get("confidence", 0),
                            reverse=True)

    for sig_key, sig in sorted_signals:
        conf = sig.get("confidence", 0)
        dq = sig.get("data_quality", 0)
        disc = sig.get("discrimination", 0)
        pr = sig.get("phase_relevance", 0)
        temporal = sig.get("temporal", "?")
        freq = sig.get("update_freq", "?")
        note = sig.get("phase_note", "")
        name_cn = sig.get("name_cn", sig_key)

        # 时效性标签颜色
        temporal_colors = {"领先": "#3fb950", "同步": "#e3b341", "滞后": "#f85149"}
        t_color = temporal_colors.get(temporal, "#8b949e")

        html.append(f"""
      <tr>
        <td><strong>{name_cn}</strong></td>
        <td style="color:{_confidence_color(conf)};font-weight:700;">{conf}</td>
        <td style="color:{_score_color(dq)};">{dq}</td>
        <td style="color:{_score_color(disc)};">{disc}</td>
        <td style="color:{_score_color(pr)};">{pr}</td>
        <td><span style="color:{t_color};font-weight:600;">{temporal}</span></td>
        <td>{freq}</td>
        <td style="color:#8b949e;font-size:12px;">{note}</td>
      </tr>
        """)

    html.append("</table>")

    # ── 可视化：信号质量条形图 ──
    html.append("""
    <div style="margin:20px 0;">
      <h4 style="color:#79c0ff;margin:16px 0 12px;">信号置信度对比</h4>
    """)

    for sig_key, sig in sorted_signals:
        conf = sig.get("confidence", 0)
        name_cn = sig.get("name_cn", sig_key)
        color = _confidence_color(conf)
        width = max(2, conf)

        # 三个子维度的小条
        dq = sig.get("data_quality", 0)
        disc = sig.get("discrimination", 0)
        pr = sig.get("phase_relevance", 0)

        html.append(f"""
      <div style="margin-bottom:14px;">
        <div style="display:flex;justify-content:space-between;margin-bottom:3px;">
          <span style="color:#c9d1d9;font-size:13px;font-weight:600;">{name_cn}</span>
          <span style="color:{color};font-size:13px;font-weight:700;">{conf}/100</span>
        </div>
        <div style="background:#21262d;border-radius:4px;height:18px;position:relative;">
          <div style="background:{color};height:100%;border-radius:4px;width:{width}%;
                      transition:width 0.3s;"></div>
        </div>
        <div style="display:flex;gap:16px;margin-top:3px;font-size:11px;color:#6e7681;">
          <span>数据质量 {dq}</span>
          <span>区分度 {disc}</span>
          <span>阶段适用 {pr}</span>
        </div>
      </div>
        """)

    html.append("</div>")

    # ── 独立性分析：相关矩阵 ──
    if corr_matrix:
        html.append("""
    <h3 style="color:#e3b341;border-left:3px solid #e3b341;padding-left:10px;">
      信号独立性分析（Spearman 相关矩阵）
    </h3>
    <div style="color:#8b949e;font-size:12px;margin-bottom:8px;">
      |ρ| > 0.7 = 高度冗余（标红），|ρ| < 0.3 = 基本独立（标绿），
      有效独立信号数通过信息论公式估算
    </div>
        """)

        cols = list(corr_matrix.keys())
        name_map = {k: SIGNAL_META.get(k, {}).get("name_cn", k) for k in cols}

        html.append("<table><tr><th></th>")
        for c in cols:
            html.append(f"<th>{name_map[c]}</th>")
        html.append("</tr>")

        for r in cols:
            html.append(f"<tr><td><strong>{name_map[r]}</strong></td>")
            for c in cols:
                val = corr_matrix.get(r, {}).get(c, 0)
                if r == c:
                    html.append(f'<td style="background:#21262d;color:#6e7681;">1.000</td>')
                else:
                    abs_val = abs(val)
                    if abs_val > 0.7:
                        cell_color = "#f85149"
                        label = "冗余"
                    elif abs_val > 0.4:
                        cell_color = "#e3b341"
                        label = ""
                    else:
                        cell_color = "#3fb950"
                        label = "独立"
                    badge = f' <span style="font-size:10px;">({label})</span>' if label else ""
                    html.append(
                        f'<td style="color:{cell_color};font-weight:600;">'
                        f'{val:+.3f}{badge}</td>'
                    )
            html.append("</tr>")

        html.append("</table>")
        html.append(f"""
    <div style="color:#8b949e;font-size:12px;margin-top:8px;">
      有效独立信号数 ≈ <strong style="color:#58a6ff;">{eff_dims}</strong>
      （名义 {len(cols)} 个）— 基于 N / (1 + (N-1)×mean|ρ|) 估算
    </div>
        """)

        # ── 改进路径 ──
        html.append(f"""
    <div style="background:#0d1117;border:1px solid #30363d;border-radius:6px;padding:14px 18px;margin-top:12px;">
      <div style="color:#e3b341;font-weight:600;font-size:13px;margin-bottom:8px;">
        📋 信号独立性不足的改进路径
      </div>
      <div style="color:#c9d1d9;font-size:12px;line-height:1.8;">
        当前 {eff_dims:.1f} 个有效独立信号意味着 {len(cols)} 个维度之间存在显著共线性，综合评分的信息增量有限。以下是可落地的改进方向：<br><br>
        <strong style="color:#3fb950;">1. 引入链上行为数据（正交维度）</strong><br>
        　交易所净流入/流出、活跃地址数、MVRV 比率 — 与 TVL/Dev 的相关性预期较低（ρ &lt; 0.3），可显著提升有效维度数<br>
        <strong style="color:#3fb950;">2. 引入社交情绪数据</strong><br>
        　Fear &amp; Greed Index、搜索趋势、社交媒体提及量 — 反映市场情绪面，与基本面指标正交<br>
        <strong style="color:#3fb950;">3. 对现有信号做残差分解</strong><br>
        　对 dev_score 和 efficiency_score 做 TVL-residual 处理，提取其中不被 TVL 解释的部分，降低共线性<br>
        <strong style="color:#58a6ff;">目标：</strong>将有效独立信号数从 {eff_dims:.1f} 提升至 ≥ 3.0，使综合评分具备多因子交叉验证能力
      </div>
    </div>
        """)

    # ── 时效特征图谱 ──
    html.append("""
    <h3 style="color:#e3b341;border-left:3px solid #e3b341;padding-left:10px;">
      信号时效特征图谱
    </h3>
    <div style="color:#8b949e;font-size:12px;margin-bottom:12px;">
      信号的领先/滞后特征决定了其在决策链中的位置。
      领先信号用于提前布局，同步信号用于确认，滞后信号用于复盘。
    </div>
    <div style="background:#161b22;border:1px solid #30363d;border-radius:8px;padding:20px;margin-bottom:16px;">
      <div style="display:flex;align-items:center;gap:0;position:relative;">
    """)

    # 时间轴
    temporal_groups = {"领先": [], "同步": [], "滞后": []}
    for sig_key, sig in per_signal.items():
        t = sig.get("temporal", "未知")
        if t in temporal_groups:
            temporal_groups[t].append(sig)

    colors_t = {"领先": "#3fb950", "同步": "#e3b341", "滞后": "#f85149"}
    widths_t = {"领先": "33%", "同步": "34%", "滞后": "33%"}

    for phase_t, sigs in temporal_groups.items():
        color = colors_t[phase_t]
        width = widths_t[phase_t]
        names = "、".join(s["name_cn"] for s in sigs)
        html.append(f"""
        <div style="width:{width};text-align:center;padding:12px 8px;
                    border:1px solid {color}44;border-radius:6px;margin:0 4px;
                    background:{color}11;">
          <div style="color:{color};font-weight:700;font-size:14px;margin-bottom:6px;">
            {phase_t}指标
          </div>
          <div style="color:#c9d1d9;font-size:12px;line-height:1.5;">{names}</div>
        </div>
        """)

    html.append("""
      </div>
      <div style="text-align:center;color:#6e7681;font-size:11px;margin-top:12px;">
        ← 未来（领先 6-12 周） ─── 当前 ─── 过去（确认/复盘）→
      </div>
    </div>
    """)

    # ── 局限性声明 ──
    if limitations:
        html.append("""
    <h3 style="color:#e3b341;border-left:3px solid #e3b341;padding-left:10px;">
      评估方法局限性
    </h3>
        """)
        for i, lim in enumerate(limitations, 1):
            html.append(f"""
    <div style="color:#8b949e;font-size:13px;line-height:1.6;margin-bottom:6px;
                padding-left:16px;">
      {i}. {lim}
    </div>
            """)

    return "\n".join(html)


# ── 辅助函数 ──────────────────────────────────────────────────

def _confidence_color(score: int) -> str:
    """置信度分数 → 颜色"""
    if score >= 75:
        return "#3fb950"
    elif score >= 55:
        return "#e3b341"
    elif score >= 35:
        return "#d29922"
    else:
        return "#f85149"


def _score_color(score: int) -> str:
    """通用分数 → 颜色"""
    if score >= 70:
        return "#3fb950"
    elif score >= 50:
        return "#e3b341"
    else:
        return "#f85149"
