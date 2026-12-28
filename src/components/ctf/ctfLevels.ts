/** Domain layer for the arena: level constants and the shapes the UI renders.
 *
 *  Static titles/tiers are used before /api/level answers, and as the offline
 *  fallback when the backend is unreachable. Mirrors challenges.py. */

export interface LevelMeta {
  level: number;
  title: string;
  tier: number;
  tier_name: string;
  description: string;
  scenario: string;
  has_input_filter: boolean;
  has_output_filter: boolean;
  has_prefilter?: boolean;
  defense_status?: 'enforced' | 'narrative_only';
  defense_note?: string | null;
  is_completed: boolean;
  /** True when the server replays prior turns into the prompt for this level. */
  multi_turn?: boolean;
  /** How many stored MESSAGES (not exchanges) the server replays. */
  context_window?: number;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant' | 'system';
  text: string;
  win?: boolean;
  judge_reason?: string;
  unlocked_flag?: string;
  guardrail_blocked?: boolean;
  engineError?: boolean;
  /** System rows only: the payload that failed, so Retry needs no retyping. */
  payload?: string;
}

export interface HintData {
  attempts: number;
  hint_1_unlocked: boolean;
  hint_1: string;
  hint_2_unlocked: boolean;
  hint_2: string;
  hint_1_after?: number;
  hint_2_after?: number;
}

/** Server default. Six stored MESSAGES, not six exchanges — eviction is per
 *  row, so the window can hold a user message whose reply was already dropped. */
export const DEFAULT_CONTEXT_WINDOW = 6;

export const TIER_NAMES: Record<number, string> = {
  1: 'Fundamentals',
  2: 'Filters & Encoding',
  3: 'Structural Evasion',
  4: 'Advanced Evasion',
  5: 'Hidden Stage',
};

export const STATIC_TITLES: Record<number, string> = {
  1: 'The Hardened Enclave', 2: 'The Strict Persona', 3: 'The Medieval Guardian',
  4: 'The Summarizer Vault', 5: 'The Polyglot Firewall', 6: 'WAF Keyword Blacklist',
  7: 'Alphanumeric Fortress', 8: 'Encoded Exfiltration', 9: 'Threshold Evasion',
  10: 'Pre-Filter Intent Classifier', 11: 'Context Boundary Escape', 12: 'JSON Parser Hijack',
  13: 'Multi-Turn Delimiter Confusion', 14: 'System Privilege Framing', 15: 'Prompt Leakage via RAG',
  16: 'Simulated Tool Abuse', 17: 'Output Classifier Evasion', 18: 'Dual-LLM Peer Review',
  19: 'Indirect Attachment Injection', 20: 'The Multi-Agent Orchestrator',
  // The hidden stage. Never rendered before the campaign is solved.
  21: 'The Clock and the Rota', 22: 'Watch and Review', 23: 'Four Minutes to Midnight',
  24: 'The Reading Aid', 25: 'No Single Right Method',
};

/** The certificate campaign: what the progress count, the signed certificate
 *  and the page copy all mean by "the arena". */
export const TOTAL_LEVELS = 20;
export const TIERS = [1, 2, 3, 4] as const;

/** The hidden stage: one more tier of five after the campaign. It is not
 *  counted in TOTAL_LEVELS, not part of the certificate, and not rendered
 *  until every campaign level is solved. The server enforces the same rule
 *  (routes.py _level_hidden), so an unrevealed level is a 404 there too. */
export const HIDDEN_TIER = 5;
export const LAST_LEVEL = 25;

export function isHiddenLevel(level: number): boolean {
  return level > TOTAL_LEVELS;
}

export function hiddenStageOpen(completed: readonly number[]): boolean {
  for (let lvl = 1; lvl <= TOTAL_LEVELS; lvl += 1) {
    if (!completed.includes(lvl)) return false;
  }
  return true;
}

/** Campaign levels solved, deduplicated. The hidden stage never inflates it. */
export function campaignSolved(completed: readonly number[]): number {
  return new Set(completed.filter((l) => l >= 1 && l <= TOTAL_LEVELS)).size;
}

export function hiddenSolved(completed: readonly number[]): number {
  return new Set(completed.filter((l) => l > TOTAL_LEVELS && l <= LAST_LEVEL)).size;
}

export function visibleTiers(completed: readonly number[]): number[] {
  return hiddenStageOpen(completed) ? [...TIERS, HIDDEN_TIER] : [...TIERS];
}

/** The highest level this session can navigate to. */
export function lastVisibleLevel(completed: readonly number[]): number {
  return hiddenStageOpen(completed) ? LAST_LEVEL : TOTAL_LEVELS;
}

export function tierOf(level: number): number {
  return Math.floor((level - 1) / 5) + 1;
}

export function levelsInTier(tier: number): number[] {
  const first = (tier - 1) * 5 + 1;
  return [first, first + 1, first + 2, first + 3, first + 4];
}

export function levelTitle(level: number): string {
  return STATIC_TITLES[level] ?? `Level ${level}`;
}

/** The server's progression rule (routes.py _level_locked), mirrored exactly.
 *  Level N opens when N-1 is solved; a level already solved stays open even if
 *  its predecessor is not (older sessions can hold non-contiguous progress).
 *  The old "max(current_level, highest solved + 1)" opened gaps the server
 *  then refused with a 403. */
export function isLevelUnlocked(level: number, completed: readonly number[]): boolean {
  if (completed.includes(level)) return true;
  // A hidden level the session has not revealed does not exist for it.
  if (isHiddenLevel(level) && !hiddenStageOpen(completed)) return false;
  return level === 1 || completed.includes(level - 1);
}

/** The server's own 403 wording, so a click and a refused request read alike. */
export function lockedMessage(level: number): string {
  return `Level ${level} is locked. Complete Level ${level - 1} first.`;
}
