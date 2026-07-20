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

export interface MoveResult {
  user_move: { move: string; point_loss: number; verdict: string };
  engine_move: string | null;
  score_lead: number;
  finished: boolean;
  result: { total_loss: number; verdict: string } | null;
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

export interface GenerationStatus {
  running: boolean;
  stored: number | null;
  error: string | null;
}
