export type Origin = 'REAL' | 'SYNTHETIC';
export type MetricStatus = 'MEASURED' | 'ESTIMATED' | 'SIMULATED' | 'UNAVAILABLE';
export type ShotStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
export type ShotMetric = {
  value: number | null;
  unit: string;
  status: MetricStatus;
  uncertainty: number | null;
  method: string;
  algorithm_version: string;
  assumptions: string[];
  quality: string[];
};

export type Session = {
  id: string;
  name: string;
  origin: Origin;
  created_at: string;
  shot_count: number;
};

export type ClubCategory = 'DRIVER' | 'WOOD' | 'HYBRID' | 'IRON' | 'WEDGE' | 'PUTTER' | 'CUSTOM';
export type Club = { id: string; name: string; category: ClubCategory; created_at: string };
export type Calibration = {
  id: string;
  name: string;
  origin: Origin;
  created_at: string;
  camera_notes: string;
  tee_height_mm: number;
  width: number;
  height: number;
  method?: 'checkerboard' | 'reference_plane';
  reprojection_rmse_px: number | null;
  pose_rmse_px: number | null;
  quality: {
    valid: boolean;
    accepted_views?: number[];
    skipped_views?: { index: number; reason: string }[];
    per_view_rmse_px?: number[];
    plane_view_cosine?: number;
    ball_span_px?: number;
  };
  camera: {
    tee_px?: [number, number];
    ball_diameter_mm?: number;
    target_right?: boolean;
    rotation_deg?: number;
    [parameter: string]: unknown;
  };
};

export type TrajectoryPoint = {
  t_s: number;
  x_m: number;
  y_m: number;
  z_m: number;
  phase: 'flight' | 'bounce' | 'roll';
};
export type ScenarioKey = 'low' | 'medium' | 'high';
export type Simulation = {
  spin_rpm: number;
  points: TrajectoryPoint[];
  carry_m: number;
  total_m: number;
  apex_m: number;
  flight_time_s: number;
  landing_angle_deg: number;
  landing_speed_m_s: number;
  roll_m: number;
  bounce_m: number;
  lateral_m: number;
  total_time_s: number;
  model_version: string;
  assumptions: string[];
  quality_flags: string[];
};
export type Settings = {
  spin_source?: 'manual' | 'club';
  drag_coefficient?: number;
  lift_scale?: number;
  temperature_c: number;
  altitude_m: number;
  pressure_pa: number | null;
  relative_humidity: number;
  wind_x_m_s: number;
  wind_y_m_s: number;
  wind_z_m_s: number;
  surface: 'fairway' | 'green' | 'soft';
  spin_rpms: [number, number, number];
};
export type ShotSummary = {
  id: string;
  session_id: string;
  club_id: string;
  calibration_id: string | null;
  origin: Origin;
  filename: string;
  created_at: string;
  status: ShotStatus;
  progress: number;
  error: string | null;
  revision: number;
  metrics: Record<string, ShotMetric>;
};
export type PixelPoint = [number, number];
export type TimingMode = 'auto' | 'native' | 'capture_fps';
export type MediaMetadata = {
  width: number;
  height: number;
  codec: string;
  format?: string;
  duration_s?: number | null;
  nominal_fps?: number | null;
  presentation_fps?: number | null;
  physical_fps?: number | null;
  capture_rate_hint?: number | null;
  rotation_deg?: number;
  frame_count?: number;
  missing_pts?: number;
  variable_frame_rate?: boolean | null;
  timing_state?: 'needs_input' | 'unusable' | 'available';
  timing_options?: Exclude<TimingMode, 'auto'>[];
  timing_error?: string | null;
  timing_notes?: string[];
  timing_source?: string | null;
  [parameter: string]: unknown;
};
export type Frame = {
  index: number;
  pts_s: number | null;
  t_s: number | null;
  estimated_t_s?: number;
  fit_accepted?: boolean;
  span_px?: number;
  stationary_point_px?: PixelPoint;
  point_px: PixelPoint | null;
  point_m: [number, number] | null;
  displacement_px?: PixelPoint | null;
  step_px?: number | null;
  candidates_px: ([number, number] | { x: number; y: number })[];
  search_roi_px: [number, number, number, number] | null;
  accepted: boolean;
  residual_m: number | null;
};
export type Vision = {
  status: 'ok' | 'insufficient_data';
  reason: string | null;
  reason_code?: string | null;
  automatic?: {
    version: string;
    assumptions: string[];
    estimated_fps?: number;
    scale_m_per_px?: number;
    reason_code?: string;
    clock?: string;
  };
  club_reference?: {
    version: string;
    category: ClubCategory;
    representative: string;
    assumption: string;
    spin_rpms: number[];
  };
  metadata: MediaMetadata;
  quality: {
    usable_frames: number;
    fit_rmse_m: number | null;
    indicator: 'usable' | 'limited' | 'insufficient';
    projected?: boolean;
    departure_candidate?: { start_px: PixelPoint; interval_frames: [number, number]; diameter_px: number } | null;
    capture_notes?: string[];
    [parameter: string]: unknown;
  };
  launch: Record<string, unknown> | null;
  observed?: {
    start_px: PixelPoint;
    diameter_px: number | null;
    departure_frame: number | null;
    departure_interval_frames: [number, number] | null;
    distance_px: number;
    path_length_px: number;
  } | null;
  measurement_issues?: { code: string; message: string }[];
  frames: Frame[];
  method: string;
  version: string;
};
export type Correction = {
  frame_index: number;
  x_px: number | null;
  y_px: number | null;
  reason: string;
  revision?: number;
};
export type Shot = ShotSummary & {
  timing_mode: TimingMode;
  timing_attested?: boolean;
  capture_fps: number | null;
  media_metadata?: MediaMetadata | null;
  detection_mode: 'hybrid' | 'background' | 'interframe';
  vision: Vision | null;
  simulations: Partial<Record<ScenarioKey, Simulation>>;
  corrections: Correction[];
  simulation_settings: Settings | null;
  synthetic_truth: unknown;
};

export type Measurement = {
  revision: number;
  calibration_id: string | null;
  timing_mode: TimingMode;
  timing_attested: boolean;
  capture_fps: number | null;
};

export type PlaneCalibration = {
  name: string;
  frame_index: number;
  reference_px: PixelPoint[];
  tee_px: PixelPoint;
  width_mm: number;
  height_mm: number;
  target_right: boolean;
  attests_plane: boolean;
  ball_diameter_mm: number;
  tee_height_mm: number;
};
