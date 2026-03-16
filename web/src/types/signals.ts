// 链评分数据
export interface ChainScore {
  name: string;
  opportunity_score: number;
  quadrant: string;
  tvl_b: number;
  tvl_change_7d_pct: number;
  tvl_change_1d_pct: number;
  commits_4w: number;
  commits_1w: number;
  contributors_total: number;
  tvl_momentum: number;
  dev_score: number;
  efficiency_score: number;
}

// 周期时间线
export interface PhaseTimeline {
  phase_en: string;
  phase_cn: string;
  start_date: string;
  end_date: string;
  progress_range: string;
  is_current: boolean;
  description: string;
}

// BTC 周期信号
export interface BTCCycle {
  cycle_number: number;
  halving_date: string;
  next_halving_date: string;
  days_since_halving: number;
  days_until_next: number;
  progress_pct: number;
  current_phase_en: string;
  current_phase_cn: string;
  phase_description: string;
  weight_adjustments: Record<string, number>;
  btc_latest_price: number;
  btc_return_from_halving_pct: number | null;
  historical_same_phase_avg_return: number | null;
  phase_timeline: PhaseTimeline[];
}

// 开发者生态
export interface DevMonthlyPoint {
  month: string;
  devs: number;
}

export interface TVLMonthlyPoint {
  month: string;
  tvl_b: number;
}

export interface DevEcosystem {
  source: string;
  latest_month: string | null;
  monthly_active_devs: number | null;
  mom_change_pct: number | null;
  data_points: number;
  dev_monthly_history?: DevMonthlyPoint[];
  tvl_monthly_history?: TVLMonthlyPoint[];
}

// 数据质量
export interface QualityConclusion {
  item: string;
  status: string;
  detail: string;
}

export interface DataQuality {
  verify_time: string | null;
  conclusions: QualityConclusion[];
}

// 信号质量评估
export interface SignalPerMetric {
  confidence: number;
  data_quality: number;
  discrimination: number;
  phase_relevance: number;
  temporal: string;
  note: string;
}

export interface SignalEvaluation {
  overall_confidence: number;
  effective_independent_signals: number;
  current_phase_note: string;
  per_signal: Record<string, SignalPerMetric>;
}

// 变化追踪
export interface ScoreChange {
  name: string;
  prev: number;
  curr: number;
  delta: number;
}

export interface QuadrantMigration {
  name: string;
  from: string;
  to: string;
}

export interface RankingChange {
  name: string;
  from: number;
  to: number;
  delta: number;
}

export interface ChangeTracking {
  previous_update: string | null;
  total_tvl_change: number | null;
  score_changes: ScoreChange[];
  quadrant_migrations: QuadrantMigration[];
  ranking_changes: RankingChange[];
  cycle_change: string | null;
}

// 完整信号响应
export interface SignalsResponse {
  schema_version: string;
  generated_at: string;
  dashboard: string;
  description: string;
  signals: {
    chain_scores: ChainScore[];
    btc_cycle: BTCCycle;
    dev_ecosystem: DevEcosystem;
    data_quality: DataQuality;
    signal_evaluation: SignalEvaluation;
    change_tracking: ChangeTracking | null;
  };
  caveats: string[];
  api_endpoints: Record<string, string>;
}

// 图表数据
export interface ChartData {
  categories: string[];
  values: number[];
  colors?: string[];
}

// 象限数据
export interface QuadrantData {
  name: string;
  x: number;  // TVL change
  y: number;  // Commits
  quadrant: string;
  score: number;
}
