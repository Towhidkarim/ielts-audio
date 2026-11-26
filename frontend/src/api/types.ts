// Mirrors backend/schemas.py and speaking/pipeline.py

export type AnswerStatus = 'missing' | 'queued' | 'processing' | 'done' | 'error'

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

export interface AnswerResponse {
  state: AnswerState
  result: AnswerAnalysis | null
}

export interface Health {
  ok: boolean
  worker: 'starting' | 'warming' | 'ready' | 'error'
  queue: number
  error: string | null
}
