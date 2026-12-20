export interface TrajectoryPoint {
  date: string;
  ctrl_daily_cvr: number;
  treat_daily_cvr: number;
  ctrl_cum_cvr: number;
  treat_cum_cvr: number;
  cum_rel_lift_pct: number;
  cum_p_value: number;
  cum_ci_low_pct: number;
  cum_ci_high_pct: number;
  ctrl_net_rev: number;
  treat_net_rev: number;
}

export interface FunnelArm {
  assigned: number;
  exposed: number;
  viewed: number;
  clicked: number;
  converted: number;
  retained_30d: number;
}

export interface SegmentRow {
  region: string;
  device_type: string;
  ctrl_n: number;
  treat_n: number;
  ctrl_cvr_pct: number;
  treat_cvr_pct: number;
  rel_lift_pct: number;
  p_value: number;
}

export interface ParadoxTier {
  tier: string;
  ctrl_n: number;
  treat_n: number;
  treat_share_pct: number;
  ctrl_cvr_pct: number;
  treat_cvr_pct: number;
  rel_lift_pct: number;
  p_value: number;
}

export interface Experiment {
  campaign_id: string;
  name: string;
  short_name: string;
  channel: string;
  objective: string;
  hypothesis: string;
  primary_metric: string;
  guardrail_metric: string;
  start_date: string;
  end_date: string;
  budget_usd: number;
  control_label: string;
  variant_label: string;
  target_mde_rel_pct: number;
  decision: 'SHIP' | 'HOLD' | 'EXTEND' | 'KILL';
  decision_tone: 'positive' | 'warning' | 'neutral' | 'negative';
  sample: {
    total_assigned: number;
    total_exposed: number;
    ctrl_exposed: number;
    treat_exposed: number;
    ctrl_conv: number;
    treat_conv: number;
  };
  conversion: {
    ctrl_cvr_pct: number;
    treat_cvr_pct: number;
    ctrl_ci_low_pct: number;
    ctrl_ci_high_pct: number;
    treat_ci_low_pct: number;
    treat_ci_high_pct: number;
    abs_diff_pp: number;
    rel_lift_pct: number;
    ci_rel_low_pct: number;
    ci_rel_high_pct: number;
    z_stat: number;
    p_value: number;
    fdr_q_value: number;
    sig_raw_05: boolean;
    sig_fdr_05: boolean;
  };
  srm: {
    ctrl_assigned: number;
    treat_assigned: number;
    expected_treat_share: number;
    observed_treat_share: number;
    chi2_stat: number;
    p_value: number;
    flagged: boolean;
  };
  power: {
    achieved_power_pct: number;
    mde_rel_80pct: number;
    required_n_per_arm: number;
  };
  aov: {
    ctrl_usd: number;
    treat_usd: number;
    rel_lift_pct: number;
    t_stat: number;
    p_value: number;
  };
  arpu: {
    ctrl_usd: number;
    treat_usd: number;
    diff_usd: number;
    rel_lift_pct: number;
    t_stat: number;
    p_value: number;
  };
  retention_30d: {
    ctrl_pct: number;
    treat_pct: number;
    delta_pp: number;
  };
  financials: {
    ctrl_net_rev_usd: number;
    treat_net_rev_usd: number;
    total_net_rev_usd: number;
    promo_cost_usd: number;
    incremental_net_rev_usd: number;
    roas: number;
  };
  funnel: {
    control: FunnelArm;
    treatment: FunnelArm;
  };
  simpsons_paradox: {
    detected: boolean;
    tiers: ParadoxTier[];
  };
  segments: SegmentRow[];
  trajectory: TrajectoryPoint[];
}

export interface Recommendation {
  campaign_id: string;
  short_name: string;
  channel: string;
  decision: 'SHIP' | 'HOLD' | 'EXTEND' | 'KILL';
  tone: 'positive' | 'warning' | 'neutral' | 'negative';
  headline: string;
  rationale: string;
  action_items: string[];
  suggested_budget_change_pct: number;
  projected_annual_impact_usd: number;
  impact_label: string;
}

export interface MatrixCell {
  region: string;
  channel: string;
  campaign_id: string;
  ctrl_cvr_pct: number;
  treat_cvr_pct: number;
  rel_lift_pct: number;
  net_rev_usd: number;
  users: number;
}

export interface SqlQueryResult {
  title: string;
  filename: string;
  sql: string;
  columns: string[];
  rows: Record<string, string | number | null>[];
}

export interface PaymentKpis {
  total_attempts: number;
  succeeded_txns: number;
  failed_txns: number;
  refunded_txns: number;
  success_rate_pct: number;
  failure_rate_pct: number;
  refund_rate_pct: number;
  succeeded_gmv_usd: number;
  total_fees_usd: number;
  retry_attempts: number;
  retry_recovered_txns: number;
  retry_recovery_rate_pct: number;
  recovered_gmv_usd: number;
}

export interface PaymentsPayload {
  kpis: PaymentKpis;
  methods: Record<string, string | number | null>[];
  failure_reasons: Record<string, string | number | null>[];
  retries: Record<string, string | number | null>[];
  daily_gmv: Record<string, string | number | null>[];
  rfm_segments: Record<string, string | number | null>[];
  device_failure_matrix: Record<string, string | number | null>[];
  channel_mix: Record<string, string | number | null>[];
}

export interface AnalyticsPayload {
  meta: {
    project: string;
    generated_at: string;
    window: string;
    engine: string;
    total_customers: number;
    total_assignments: number;
    total_transactions?: number;
    sql_query_count?: number;
  };
  overview: {
    total_exposed: number;
    total_conversions: number;
    blended_cvr_pct: number;
    total_net_rev_usd: number;
    total_spend_usd: number;
    blended_roas: number;
    experiments_count: number;
    ship_winners: number;
    srm_alerts: number;
    projected_annual_lift_usd: number;
  };
  experiments: Experiment[];
  recommendations: Recommendation[];
  region_channel_matrix: MatrixCell[];
  payments: PaymentsPayload;
  sql_queries: Record<string, SqlQueryResult>;
  bi_files: { file: string; desc: string }[];
}
