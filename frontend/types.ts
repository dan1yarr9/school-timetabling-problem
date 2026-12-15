export interface Lesson {
  class: string;
  subject: string;
  teacher: string;
  room: string;
  day: string;
  period: string;
  group?: string;
}
export interface Metrics {
  F: number | null;
  D: number | null;
  B: number | null;
  Z: number | null;
  [key: string]: number | null;
}
export interface Context {
  daily_load: Record<string, number>;
  daily_target: Record<string, number>;
  no_gaps: boolean;
  values: Metrics;
  metrics: Record<string, string>;
}
export interface Timetable {
  lessons: Lesson[];
  classes: Record<string, Context>;
}
export interface Instance {
  id: string;
  days: Record<string, string[]>;
  bells: Record<string, [start: number, end: number]>;
  classes: Record<
    string,
    {
      grade: number;
      size: number;
    }
  >;
  subjects: Record<
    string,
    {
      category: string;
      equipment: string[];
    }
  >;
  curriculum: Record<
    string,
    Record<
      string,
      {
        h: number;
        L: number;
        groups?: Record<string, number>;
      }
    >
  >;
  teachers: Record<
    string,
    {
      daily_cap: Record<string, number>;
      weekly_cap: number;
    }
  >;
  rooms: Record<
    string,
    {
      capacity: number;
      equipment: string[];
    }
  >;
  K: Record<string, string>;
  M: Record<string, number>;
  weights: string[];
  policies: Record<string, boolean>;
}
export interface Run {
  run_id: string;
  instance_id: string;
  template: string;
  seed: number;
  backend: string;
  mode: string;
  native_status: string;
  validation_status: string;
  values: Metrics;
  gap?: number | null;
  beta?: number | null;
  solve_time: number;
  first_solution_time: number | null;
  variables: number;
  constraints: number;
  workers: number;
  configured_workers?: number;
  effective_workers?: number | null;
  solver_seed: number;
  time_limit: number;
  F?: string;
  D?: string;
  B?: string;
  Z?: string;
}
export interface Pair {
  instance_id: string;
  backend: string;
  baseline: string;
  optimization: string;
  improvement_percent: number;
}
export interface Bundle {
  ready?: boolean;
  source?: string;
  policy?: {
    start_at_first_period: boolean;
  };
  stats: {
    total_runs: number;
    valid_runs: number;
    improving_pairs: number;
    cp_sat_valid: number;
    cp_sat_total: number;
    median_improvement_percent: number;
    minimum_F_float: number;
    minimum_run: string;
    pairs: Pair[];
    comparable_pairs: number;
  };
  runs: Run[];
  instances: Record<string, Instance>;
  timetables: Record<string, Timetable>;
  paper: {
    available: boolean;
    reference: string;
  };
}
export interface EventRecord {
  id: number;
  type: string;
  elapsed: number;
  message: string;
  stage?: string;
  state?: string;
  terminal?: boolean;
  raw?: boolean;
  incumbent_F?: number;
  bound_F?: number;
  gap?: number;
  native_status?: string;
  validation_status?: string;
  variables?: number;
  constraints?: number;
  [key: string]: unknown;
}
export interface LiveRun {
  start_at_first_period?: boolean;
  dataset?: string;
  id: string;
  preset: string;
  instance: string;
  backend: string;
  mode: string;
  seed: number;
  workers: number;
  published: string;
  time_limit: number;
  state: string;
  stage: string;
  elapsed: number;
  created: number;
  latest: Partial<EventRecord>;
  artifacts: string[];
}
export interface LiveResult {
  result: Run;
  timetable: Timetable | null;
}
