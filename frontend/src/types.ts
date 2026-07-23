export interface Envelope<T> {
  success: boolean;
  data: T | null;
  error: string | null;
}

export interface MoveCandidate {
  move: string;
  score_lead: number;
  winrate: number;
  visits: number;
  pv: string[];
}

export interface ProblemAnalysis {
  score_lead: number;
  winrate: number;
  candidates: MoveCandidate[];
  ownership?: number[] | null;
}

export interface Problem {
  id: number;
  sgf: string;
  region: "corner" | "side";
  region_coords: string;
  to_play: "b" | "w";
  theme: "attack" | "defense";
  difficulty: number;
  analysis: ProblemAnalysis;
  created_at: string;
}

export interface SessionStart {
  session_id: number;
  problem: Pick<
    Problem,
    "id" | "sgf" | "to_play" | "region" | "region_coords" | "theme" | "difficulty"
  >;
}

export interface Stone {
  vertex: string;
  color: "b" | "w";
}

export interface SessionResult {
  total_loss: number;
  verdict: string;
}

export interface MoveResult {
  engine_move: string | null;
  stones: Stone[];
  finished: boolean;
  result: SessionResult | null;
}

export interface SessionState {
  session_id: number;
  problem: SessionStart["problem"];
  stones: Stone[];
  moves: { move_number: number; move: string; player: "user" | "engine" }[];
  finished: boolean;
  result: SessionResult | null;
}

export interface ReviewMove {
  move_number: number;
  move: string;
  player: "user" | "engine";
  point_loss: number;
  analysis: ProblemAnalysis & { ownership: number[] | null };
}

export interface ReviewData {
  session: { id: number; total_loss: number | null; verdict: string | null };
  problem: Problem;
  moves: ReviewMove[];
}

export interface StatRow {
  theme: string;
  region: string;
  attempts: number;
  avg_loss: number;
  best_rate: number;
}

export interface TimeseriesRow {
  day: string;
  theme: string;
  attempts: number;
  avg_loss: number;
  best_rate: number;
}

export interface GenerationStatus {
  running: boolean;
  stored: number | null;
  error: string | null;
}

export interface ProblemPage {
  items: Problem[];
  total: number;
  limit: number;
  offset: number;
}
