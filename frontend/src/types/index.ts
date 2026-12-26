// tipos espelhando os schemas Pydantic do backend

// ─── auth ────────────────────────────────────────────────────────────────────

export interface UserResponse {
  id: number
  name: string
  email: string
  is_active: boolean
  is_superadmin: boolean
  is_totp_enabled?: boolean
  height_cm: number | null
  birth_date: string | null
  sex?: 'M' | 'F' | null
  created_at: string
}

export interface AdminUserResponse extends UserResponse {
  clinical_count: number
  physical_count: number
  active_engine: EngineMode | null
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
}

// ─── configuração de ia ───────────────────────────────────────────────────────

export type EngineMode = 'local' | 'llm'

export interface ApiConfiguration {
  id: number
  user_id: number
  engine_mode: EngineMode
  provider_id: string | null
  has_api_key: boolean
  requires_review: boolean
  model_name: string | null
  base_url: string | null
  clinical_system_prompt: string | null
  physical_system_prompt: string | null
  is_active: boolean
  created_at: string
  updated_at: string
}

// ─── evolução física ──────────────────────────────────────────────────────────

export interface PhysicalResponse {
  id: number
  user_id: number
  recorded_at: string
  weight_kg: number | null
  body_fat_pct: number | null
  muscle_mass_kg: number | null
  photo_path: string | null
  photo_back_path?: string | null
  photo_side_path?: string | null
  waist_cm?: number | null
  hip_cm?: number | null
  chest_cm?: number | null
  arm_cm?: number | null
  thigh_cm?: number | null
  neck_cm?: number | null
  waist_to_hip_ratio?: number | null
  waist_to_height_ratio?: number | null
  cardiovascular_risk?: 'baixo' | 'moderado' | 'elevado' | null
  ai_analysis: Record<string, unknown> | null
  notes: string | null
  created_at: string
}

export interface PhysicalListResponse {
  total: number
  items: PhysicalResponse[]
}

// ─── exames clínicos ──────────────────────────────────────────────────────────

export interface ClinicalMarker {
  source_index?: number | null
  classification_source?: 'report' | 'range' | 'catalog' | 'unknown' | null
  analyte_code?: string | null
  name: string
  value: number | string
  unit: string
  reference_range: string | null
  status: 'normal' | 'alto' | 'baixo' | null
}

export interface ClinicalExtractedData {
  engine: EngineMode | 'local_cv' | 'manual'
  fallback_reason?: string
  status: string
  exam_type?: string | null
  exam_date?: string | null
  markers?: ClinicalMarker[]
  lab_name?: string | null
  [key: string]: unknown
}

export interface ClinicalResponse {
  revision: number
  id: number
  user_id: number
  recorded_at: string
  file_path: string | null
  extracted_data: ClinicalExtractedData | null
  extraction_engine: EngineMode | null
  notes: string | null
  is_validated: boolean
  created_at: string
}

export interface ClinicalListResponse {
  total: number
  items: ClinicalResponse[]
}

// ─── relatórios ───────────────────────────────────────────────────────────────

export interface PatientProfileSummary {
  name: string
  email: string
  height_cm: number | null
  birth_date: string | null
  age: number | null
  created_at: string
}

export interface PhysicalSummaryReport {
  total_records: number
  first_record_date: string | null
  latest_record_date: string | null
  first_weight_kg: number | null
  latest_weight_kg: number | null
  delta_weight_kg: number | null
  first_body_fat_pct: number | null
  latest_body_fat_pct: number | null
  delta_body_fat_pct: number | null
  latest_muscle_mass_kg: number | null
  latest_imc: number | null
  imc_classification: string | null
  latest_ai_analysis: Record<string, unknown> | null
}

export interface EnrichedMarker {
  name: string
  value: number | string
  unit: string
  reference_range: string | null
  status: 'normal' | 'alto' | 'baixo' | null
  delta_value: number | null
  delta_pct: number | null
  trend: 'melhora' | 'piora' | 'estavel' | 'novo'
  alert: string | null
}

export interface ActiveAlert {
  marker: string
  value: string
  status: string
  message: string
}

export interface ClinicalSummaryReport {
  total_exams: number
  latest_exam_date: string | null
  latest_lab_name?: string | null
  latest_exam_type?: string | null
  latest_markers: EnrichedMarker[]
  active_alerts: ActiveAlert[]
  validated_exams_count: number
}

export interface MedicalSummaryResponse {
  generated_at: string
  patient: PatientProfileSummary
  physical: PhysicalSummaryReport
  clinical: ClinicalSummaryReport
  disclaimer: string
}

// ─── assistente de ia ─────────────────────────────────────────────────────────

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface AssistantChatRequest {
  message: string
  conversation_history?: ChatMessage[]
}

export interface AssistantChatResponse {
  engine: 'llm' | 'local'
  fallback_reason: string | null
  reply: string
  context_used: Record<string, unknown>
  disclaimer: string
  timestamp: string
}

export interface ExecutiveSummaryResponse {
  engine: 'llm' | 'local'
  fallback_reason: string | null
  summary_headline: string
  overall_status: 'otimo' | 'estavel' | 'atencao'
  physical_insights: string
  clinical_insights: string
  habits_insights: string
  action_plan: string[]
  generated_at: string
  disclaimer: string
}

export interface DoctorQuestionsResponse {
  engine: 'llm' | 'local'
  fallback_reason: string | null
  questions: string[]
  abnormal_markers_found: string[]
  generated_at: string
  disclaimer: string
}

// ─── paginação ────────────────────────────────────────────────────────────────

export interface PaginationParams {
  skip?: number
  limit?: number
}

// ─── hábitos e hidratação ───────────────────────────────────────────────────

export interface DailyHabitResponse {
  id: number
  user_id: number
  date: string
  water_ml: number
  water_goal_ml: number
  pct: number
  sleep_hours?: number | null
  sleep_minutes?: number | null
  sleep_quality?: number | null
  energy_level?: number | null
  workout_done?: boolean
  notes?: string | null
  created_at: string
  updated_at: string
}

export interface WaterHistoryResponse {
  items: DailyHabitResponse[]
  average_ml: number
  days_logged: number
  goal_reached_days: number
}

// ─── evolução e timeline de biomarcadores ────────────────────────────────────

export interface BiomarkerDataPoint {
  date: string
  value: number
  unit: string
  reference_range: string | null
  status: 'normal' | 'alto' | 'baixo' | null
  exam_id: number
}

export interface BiomarkerTimelineItem {
  name: string
  category: string | null
  unit: string
  reference_range: string | null
  latest_value: number | null
  latest_status: 'normal' | 'alto' | 'baixo' | null
  data_points: BiomarkerDataPoint[]
  // presentes quando o analito está mapeado no catálogo clínico
  analyte_code?: string | null
  specialty?: string | null
  ref_min?: number | null
  ref_max?: number | null
  polarity?: 'higher_better' | 'lower_better' | 'in_range' | null
}

export interface BiomarkerTimelineResponse {
  biomarkers: BiomarkerTimelineItem[]
}

// ─── medicamentos e suplementos ──────────────────────────────────────────────

export interface MedicationCreate {
  name: string
  dosage: string
  frequency: string
  category?: string
  instructions?: string | null
  is_active?: boolean
  start_date?: string | null
  end_date?: string | null
}

export interface MedicationUpdate {
  name?: string
  dosage?: string
  frequency?: string
  category?: string
  instructions?: string | null
  is_active?: boolean
  start_date?: string | null
  end_date?: string | null
}

export interface MedicationResponse {
  id: number
  user_id: number
  name: string
  dosage: string
  frequency: string
  category: string
  instructions?: string | null
  is_active: boolean
  start_date?: string | null
  end_date?: string | null
  created_at: string
  updated_at: string
}

export interface MedicationListResponse {
  items: MedicationResponse[]
  total: number
}

// ─── acesso temporário convidado médico ───────────────────────────────────────

export interface DoctorShareCreate {
  recipient_name?: string | null
  expires_in_hours?: number
  pin?: string | null
  allow_without_pin?: boolean
}

export interface DoctorShareResponse {
  id: number
  token?: string
  recipient_name: string | null
  expires_at: string
  created_at: string
  access_count: number
  is_active: boolean
  has_pin?: boolean
  share_url?: string | null
}

export interface DoctorShareCheckResponse {
  requires_pin: boolean
}

export interface DoctorShareListResponse {
  items: DoctorShareResponse[]
  total: number
}

// ─── autenticação em duas etapas (2fa / totp) ────────────────────────────────

export interface User2FASetupResponse {
  secret: string
  otpauth_url: string
}

export interface User2FAStatusResponse {
  is_totp_enabled: boolean
  recovery_code?: string | null
}


// ─── catálogo clínico e painéis por especialidade ────────────────────────────

export type BiomarkerPolarity = 'higher_better' | 'lower_better' | 'in_range'

export interface SpecialtyItem {
  key: string
  label: string
}

export interface PanelAnalyte {
  analyte_code: string | null
  name: string
  value: number
  unit: string
  reference_range: string | null
  ref_min: number | null
  ref_max: number | null
  status: 'normal' | 'alto' | 'baixo' | null
  polarity: BiomarkerPolarity
  measured_at: string
  exam_id: number
  delta_value: number | null
  delta_pct: number | null
  points: number
}

export interface PanelSummary {
  specialty: string
  label: string
  total: number
  in_range: number
  out_of_range: number
  last_measured_at: string | null
  analytes: PanelAnalyte[]
}

export interface PanelsResponse {
  panels: PanelSummary[]
}

export interface CatalogItem {
  code: string
  display_name: string
  specialty: string
  specialty_label: string
  unit: string
  ref_min: number | null
  ref_max: number | null
  polarity: BiomarkerPolarity
  aliases: string[]
}

export interface CatalogResponse {
  specialties: SpecialtyItem[]
  items: CatalogItem[]
}

// ─── nutrição e macronutrientes ──────────────────────────────────────────────

export type NutritionObjective = 'cut' | 'maintain' | 'bulk'
export type ActivityLevel = 'sedentary' | 'light' | 'moderate' | 'very_active' | 'extra_active'
export type MealType = 'cafe_da_manha' | 'almoco' | 'jantar' | 'lanche'
export type BiologicalSex = 'M' | 'F'

export interface MacroTotals {
  kcal: number
  protein_g: number
  carbs_g: number
  fat_g: number
}

export interface MacroTarget {
  objective: NutritionObjective
  label: string
  kcal_target: number
  protein_g: number
  carbs_g: number
  fat_g: number
}

export interface MetabolicProfile {
  weight_kg: number
  height_cm: number
  age: number
  sex: BiologicalSex
  activity_level: ActivityLevel
  bmr: number
  tdee: number
  targets: MacroTarget[]
}

export interface NutritionGoal {
  id: number
  objective: NutritionObjective
  activity_level: ActivityLevel
  kcal_target: number
  protein_g: number
  carbs_g: number
  fat_g: number
  is_custom: boolean
  updated_at: string
}

export interface NutritionGoalInput {
  objective?: NutritionObjective
  activity_level?: ActivityLevel
  sex?: BiologicalSex
  age?: number
  weight_kg?: number
  kcal_target?: number
  protein_g?: number
  carbs_g?: number
  fat_g?: number
}

export interface Meal {
  id: number
  eaten_at: string
  local_date: string
  meal_type: MealType
  description: string
  kcal: number
  protein_g: number
  carbs_g: number
  fat_g: number
  favorite_id: number | null
}

export interface MealInput {
  description: string
  meal_type: MealType
  kcal?: number
  protein_g: number
  carbs_g: number
  fat_g: number
  local_date?: string
}

export interface DailyMeals {
  date: string
  items: Meal[]
  totals: MacroTotals
  goal: NutritionGoal | null
  remaining: MacroTotals | null
}

export interface MealFavorite {
  id: number
  name: string
  meal_type: MealType
  kcal: number
  protein_g: number
  carbs_g: number
  fat_g: number
  use_count: number
}

export interface NutritionDaySummary {
  date: string
  totals: MacroTotals
  meals: number
  kcal_on_target: boolean | null
  protein_on_target: boolean | null
}

export interface NutritionSummary {
  days: NutritionDaySummary[]
  days_logged: number
  average_kcal: number
  average_protein_g: number
  adherent_days: number
  goal: NutritionGoal | null
}

// ─── treinos e atividade física ──────────────────────────────────────────────

export type WorkoutType = 'forca' | 'cardio' | 'mobilidade' | 'esporte'
export type MuscleGroup = 'peito' | 'costas' | 'pernas' | 'ombros' | 'bracos' | 'core' | 'cardio' | 'outros'

export interface Exercise {
  id: number
  name: string
  muscle_group: MuscleGroup
  is_custom: boolean
}

export interface WorkoutSetInput {
  exercise_id?: number
  exercise_name?: string
  muscle_group?: MuscleGroup
  sets: number
  reps?: number
  load_kg?: number
  distance_m?: number
  duration_s?: number
}

export interface WorkoutSessionInput {
  local_date: string
  type: WorkoutType
  duration_min?: number
  rpe?: number
  notes?: string
  sets: WorkoutSetInput[]
}

export interface WorkoutSet {
  id: number
  exercise_id: number
  exercise_name: string
  muscle_group: string
  set_index: number
  reps: number | null
  load_kg: number | null
  distance_m: number | null
  duration_s: number | null
}

export interface WorkoutSession {
  id: number
  performed_at: string
  local_date: string
  type: WorkoutType
  duration_min: number | null
  rpe: number | null
  notes: string | null
  total_sets: number
  volume_kg: number
  sets: WorkoutSet[]
}

export interface WorkoutSessionList {
  total: number
  items: WorkoutSession[]
}

export interface WeeklyTraining {
  week_start: string
  sessions: number
  sets: number
  volume_kg: number
  duration_min: number
  weight_kg: number | null
  muscle_mass_kg: number | null
  delta_weight_kg: number | null
  delta_muscle_mass_kg: number | null
}

export interface TrainingSummary {
  weeks: WeeklyTraining[]
  total_sessions: number
  total_volume_kg: number
  average_sessions_per_week: number
  by_muscle_group: Array<{ muscle_group: string; label: string; volume_kg: number; sets: number }>
}

export interface CorrelationMetric {
  paired_points: number
  coefficient: number | null
  enough_data: boolean
  total_delta: number | null
  interpretation: string
}

export interface TrainingCorrelation {
  weeks: WeeklyTraining[]
  min_paired_weeks: number
  muscle_mass_kg: CorrelationMetric
  weight_kg: CorrelationMetric
  disclaimer: string
}

// ─── vitality score ──────────────────────────────────────────────────────────

export type ScorePillarKey = 'sleep' | 'exams' | 'training' | 'hydration' | 'nutrition'
export type ScoreLevel = 'excelente' | 'estavel' | 'atencao'

export interface ScoreComponent {
  key: ScorePillarKey
  label: string
  weight: number
  effective_weight: number
  score: number | null
  contribution: number
  max_contribution: number
  has_data: boolean
  summary: string
  tip: string
  inputs: Record<string, number>
}

export interface VitalityScore {
  date: string
  score: number | null
  level: ScoreLevel | null
  label: string
  coverage: number
  total_pillars: number
  confidence: 'alta' | 'media' | 'baixa'
  algo_version: string
  components: ScoreComponent[]
  disclaimer: string
}

export interface ScoreHistory {
  recorded_dates: string[]
  days: number
  points: Array<{ date: string; score: number | null; coverage: number }>
  average: number | null
  algo_version: string
}
