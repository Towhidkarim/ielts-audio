// Mirrors backend/schemas.py and speaking/pipeline.py

export type AnswerStatus = 'missing' | 'queued' | 'processing' | 'grading' | 'done' | 'error'

export interface CueCard {
  prompt: string
  bullets: string[]
  final: string
}

export interface TestItem {
  index: number
  question_id: string
  part: 1 | 2 | 3
  topic: string
  text: string
  kind: 'question' | 'cue_card'
  cue_card: CueCard | null
  pre: string[]
  prep_s: number
  max_s: number
}

export interface Test {
  id: string
  mode: 'full' | 'single'
  created: string
  items: TestItem[]
  outro: string[]
}

export interface AnswerState {
  index: number
  status: AnswerStatus
  error: string | null
  duration_s: number | null
  updated: string | null
}

export interface TestDetail {
  test: Test
  answers: AnswerState[]
}

export interface TestSummary {
  id: string
  mode: string
  created: string
  n_items: number
  n_done: number
  title: string
}

export interface BankQuestion {
  id: string
  part: 1 | 2 | 3
  topic: string
  text: string
}

export type WordKind = 'word' | 'filler' | 'event' | 'cutoff'

export interface Word {
  text: string
  kind: WordKind
  start: number
  end: number
  prob: number | null
}

export interface Pause {
  start: number
  end: number
  duration: number
  before_word: number
  kind: 'boundary' | 'mid_clause'
  filled: boolean
}

export interface Fluency {
  duration_s: number
  response_delay_s: number
  speech_time_s: number
  n_words: number
  wpm: number
  articulation_wpm: number
  n_fillers: number
  filler_rate: number
  n_cutoffs: number
  n_repetitions: number
  pause_count: number
  long_pause_count: number
  mid_clause_pauses: number
  boundary_pauses: number
  mean_pause_s: number
  total_pause_s: number
  longest_run_s: number
  pauses: Pause[]
}

export interface TranscriptData {
  text: string
  model: string
  mode: string
  duration_s: number
  runtime_s: number
}

export interface AnswerAnalysis {
  verbatim: TranscriptData
  intended: TranscriptData | null
  words: Word[]
  vad_segments: [number, number][]
  fluency: Fluency
  timings: Record<string, number>
}

export type CriterionKey = 'fluency_coherence' | 'lexical_resource' | 'grammar'

export interface CriterionBand {
  band: number
  low: number
  high: number
  llm_bands: number[]
  llm_median: number
  spread: number
  rule_band?: number
  rule_reasons?: string[]
  rule_applied?: boolean
}

export interface CriterionFeedback {
  band: number
  summary: string
  evidence: string[]
  tip: string
  upgrades?: { from: string; to: string }[]
}

export interface LanguageError {
  quote: string
  fix: string
  category: 'grammar' | 'vocabulary'
  type: string
  explanation: string
}

export interface Feedback {
  fluency_coherence: CriterionFeedback
  lexical_resource: CriterionFeedback
  grammar: CriterionFeedback
  errors: LanguageError[]
  task: { on_topic: boolean; development: 'minimal' | 'adequate' | 'well_developed'; note: string }
  improved_answer: string
  bangla_summary?: string // made on demand (POST .../bangla)
}

export interface Grading {
  status: 'graded' | 'too_short' | 'no_speech' | 'error'
  message?: string | null
  bands?: Record<CriterionKey, CriterionBand> & {
    overall: { band: number; low: number; high: number; criteria_scored: number; criteria_total: number }
  }
  feedback?: Feedback
  judge?: {
    models: string[]
    samples: number
    errors: string[]
    latency_s: number[]
    fallbacks: number
    cost_usd?: number
    tokens?: { in: number; cached: number; out: number }
  }
  runtime_s?: number
}

export interface AnswerResponse {
  state: AnswerState
  result: AnswerAnalysis | null
  grading: Grading | null
}

export interface Health {
  ok: boolean
  worker: 'starting' | 'warming' | 'ready' | 'error'
  queue: number
  error: string | null
}
