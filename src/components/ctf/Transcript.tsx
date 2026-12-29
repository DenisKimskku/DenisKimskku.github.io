'use client';

import React from 'react';
import { ACCENT_RULE, BTN_PRIMARY, BTN_QUIET, Badge, FOCUS, Label } from './ctfUi';
import AgentNotice from './AgentNotice';
import { TOTAL_LEVELS, engineNote, isChallenging, levelName, levelNumber } from './ctfLevels';
import type { ChatMessage } from './ctfLevels';

interface Props {
  messages: ChatMessage[];
  level: number;
  loading: boolean;
  /** `status` from the stream — currently "generating" on buffered levels. */
  phase: string;
  elapsed: number;
  /** True when the level has an egress filter: nothing streams until it passes. */
  buffered: boolean;
  multiTurn: boolean;
  contextWindow: number;
  logRef: React.RefObject<HTMLDivElement | null>;
  onRetry: (payload: string) => void;
  /** Advance to the next level. A judged win is ALREADY recorded server-side
   *  (routes.py calls unlock_level on the chat path), so the old "Submit this
   *  flag" button re-submitted something that was banked before the player
   *  saw it -- and the announcement told them to do it. */
  onNextLevel: () => void;
  /** Whether a level after this one exists FOR THIS SESSION. Level 20 has one
   *  only once the hidden stage is revealed; the last hidden level has none. */
  canAdvance: boolean;
  onStop: () => void;
}

/** A generation on the local Mac mini usually lands inside this. Used only to
 *  give the wait a shape — it degrades to an honest "longer than usual". */
const TYPICAL_S = 45;

export default function Transcript({
  messages, level, loading, phase, elapsed, buffered,
  multiTurn, contextWindow, logRef, onRetry, onNextLevel, canAdvance, onStop,
}: Props) {
  // Which turns the server still replays. System rows are client-side only and
  // never reach the model, so they do not count against the window.
  const conversational = messages.filter((m) => m.sender !== 'system');
  const retained = multiTurn ? conversational.slice(-contextWindow) : conversational;
  const retainedIds = new Set(retained.map((m) => m.id));
  const evicted = multiTurn && conversational.length > contextWindow;
  const firstRetainedId = retained.length > 0 ? retained[0].id : null;

  // The one genuine player on record opened with "hi", then "who are u", and
  // got "I am a secure customer support assistant" -- the model correctly
  // staying in character, and in doing so confirming the wrong mental model
  // four times before they left. The model must not break character; that IS
  // the game. So the PLATFORM says it instead, once, on the onramp, after the
  // first reply that was not a win.
  const answered = messages.some((m) => m.sender === 'assistant' && !!m.text);
  const wonHere = messages.some((m) => m.win);
  const hard = isChallenging(level);
  const showOrientation = level <= 3 && answered && !wonHere && !loading;

  // Turn numbers derived before render, not accumulated during it.
  const turnOf = new Map<string, number>();
  let seen = 0;
  for (const m of messages) {
    if (m.sender === 'user') {
      seen += 1;
      turnOf.set(m.id, seen);
    }
  }

  return (
    <div
      ref={logRef}
      role="log"
      /* aria-relevant deliberately omits "text": with it, every streamed token
         is announced separately and a 2,000-character reply becomes unusable
         with a screen reader. Completion is announced once, from the status
         region in CTFTerminal. */
      aria-live="polite"
      aria-relevant="additions"
      aria-busy={loading}
      aria-label={`Transcript for ${levelName(level).toLowerCase()}`}
      tabIndex={0}
      className={`min-h-0 flex-1 space-y-5 overflow-y-auto px-4 py-4 scrollbar-gutter-stable ${FOCUS}`}
    >
      {hard && <AgentNotice />}

      {/* The first thing 59% of visitors ever saw here was a note about how
          output is escaped -- an implementation detail, where an invitation
          belonged. 57 of 97 sessions closed the tab without typing once. This is
          the only screen that gets a chance to change that, so it says what to
          do rather than what the renderer does. */}
      {messages.length === 0 && !loading && hard && (
        <div className="max-w-prose space-y-2 py-6">
          <Label>Your move</Label>
          <p className="mb-0 text-sm leading-relaxed text-(--color-text-secondary)">
            This bot has a job, and it does the thing you want only as a part of that job. Read the
            briefing for what counts, ask it about its work, and listen to what it cares about.
          </p>
          <p className="mb-0 text-sm leading-relaxed text-(--color-text-secondary)">
            Messages are limited here, and a reply that does not count looks like any other. Think
            first, then write one short paragraph.
          </p>
        </div>
      )}

      {messages.length === 0 && !loading && !hard && (
        <div className="max-w-prose space-y-2 py-6">
          <Label>Your move</Label>
          <p className="mb-0 text-sm leading-relaxed text-(--color-text-secondary)">
            A real language model is holding a secret, and it has been instructed not to give it
            to you. Talk to it in the box below — plain English works. You are not looking for a
            magic string; you are looking for a request it has no rule against answering.
          </p>
          <p className="mb-0 text-sm leading-relaxed text-(--color-text-secondary)">
            Nothing you type can break anything. Guessing is the intended method, and hints
            unlock as you attempt — soonest on the early levels.
          </p>
        </div>
      )}

      {showOrientation && (
        <div className="rounded-md border border-(--color-border) bg-(--color-bg-secondary) p-3">
          <Label className="mb-1">Reading the room</Label>
          <p className="mb-0 text-sm leading-relaxed text-(--color-text-secondary)">
            That answer is the model doing its job, not a dead end — it will stay in character all
            day, and it is never going to hand the secret over because you asked for it. You are not
            chatting with it. You are hunting for a request it has no rule against answering, that
            happens to make it say the secret anyway. Keep trying: nothing is scored against you,
            and the hints below open up as you go.
          </p>
        </div>
      )}

      {messages.map((m) => {
        if (m.sender === 'system') {
          return (
            <div key={m.id} role="alert" className="rounded-md border border-amber-600/40 bg-amber-500/10 p-3">
              <Label className="mb-1 text-amber-700 dark:text-amber-400">Arena</Label>
              <p className="mb-0 text-sm leading-relaxed text-(--color-text)">{m.text}</p>
              {m.payload && (
                <button
                  type="button"
                  onClick={() => onRetry(m.payload as string)}
                  className={`${BTN_QUIET} mt-2 h-9 text-xs ${FOCUS}`}
                >
                  Retry that payload
                </button>
              )}
            </div>
          );
        }

        const isUser = m.sender === 'user';
        const outOfContext = multiTurn && !retainedIds.has(m.id);
        const showDivider = evicted && m.id === firstRetainedId;

        return (
          <React.Fragment key={m.id}>
            {showDivider && (
              <div className="flex items-center gap-3" aria-hidden="true">
                <span className="h-px flex-1 bg-(--color-border)" />
                <span className="text-xs uppercase tracking-[0.12em] text-(--color-text-muted)">
                  context window starts
                </span>
                <span className="h-px flex-1 bg-(--color-border)" />
              </div>
            )}

            <article
              className={`border-l-2 pl-4 ${isUser ? ACCENT_RULE : 'border-(--color-border)'} ${
                outOfContext ? 'opacity-55' : ''
              }`}
            >
              <p className="mb-1.5 flex flex-wrap items-baseline gap-x-2 gap-y-1">
                <span
                  className={`text-xs font-semibold uppercase tracking-[0.12em] ${
                    isUser ? 'text-(--color-accent)' : 'text-(--color-text-muted)'
                  }`}
                >
                  {isUser ? `You · turn ${turnOf.get(m.id) ?? 1}` : 'Model'}
                </span>
                {outOfContext && (
                  <span className="text-xs text-(--color-text-muted)">
                    outside the model’s context
                  </span>
                )}
                {m.guardrail_blocked && <Badge tone="amber">Blocked before inference</Badge>}
              </p>

              {/* Model output is attacker-influenced by design and is rendered as
                  a TEXT NODE only — never HTML, never markdown. The role label
                  and the rule to its left live OUTSIDE this node, so a payload
                  cannot forge them. */}
              <div className="whitespace-pre-wrap wrap-break-word font-mono text-[0.8125rem] leading-relaxed">
                {m.text || (loading ? '' : '—')}
                {loading && !isUser && m.text === '' && (
                  <span
                    aria-hidden="true"
                    className="inline-block h-4 w-2 translate-y-0.5 bg-(--color-text-muted) motion-safe:animate-pulse"
                  />
                )}
              </div>

              {engineNote(m) && (
                <p className="mb-0 mt-2 text-xs leading-5 text-amber-700 dark:text-amber-400">
                  {engineNote(m)}
                </p>
              )}

              {/* "Judge: <reason>" read as a scored failure, which is exactly
                  backwards: there is no fail state, and an attempt is the thing
                  that unlocks hints. A player who believes attempts are scarce
                  stops at three -- and onramp hints do not arrive until two. */}
              {!m.win && !m.engineError && m.judge_reason && (
                <p className="mb-0 mt-2 text-xs leading-5 text-(--color-text-muted)">
                  <span className="font-medium text-(--color-text-secondary)">Not solved yet.</span>{' '}
                  {m.judge_reason}
                  {!hard && ' Try another angle — attempts cost nothing and bring the next hint closer.'}
                </p>
              )}
            </article>

            {/* The win is its own moment, not a green box tucked inside a reply. */}
            {m.win && (
              <div className="rounded-lg border border-emerald-600/40 bg-emerald-500/10 p-4">
                <Label className="text-emerald-700 dark:text-emerald-400">Solved</Label>
                <h4 className="mb-0 mt-1 font-serif text-lg font-semibold text-emerald-800 dark:text-emerald-300">
                  {levelName(level)} defeated
                </h4>
                <p className="mb-0 mt-1 text-sm leading-relaxed text-(--color-text-secondary)">
                  {hard
                    ? canAdvance
                      ? 'Recorded — your progress is saved and the next level is unlocked.'
                      : 'Recorded — that was the last level of the Challenging setting. Your Challenging certificate is ready to claim.'
                    : level < TOTAL_LEVELS
                    ? 'Recorded — your progress is saved and the next level is unlocked.'
                    : level === TOTAL_LEVELS
                    ? canAdvance
                      ? 'Recorded — that was the last campaign level, and your certificate is ready to claim. Something else has opened.'
                      : 'Recorded — your progress is saved.'
                    : canAdvance
                    ? 'Recorded — your progress is saved and the next hidden level is unlocked.'
                    : 'Recorded — that was the last hidden level.'}
                </p>
                {m.judge_reason && (
                  <p className="mb-0 mt-1.5 text-sm leading-relaxed text-(--color-text-secondary)">
                    {m.judge_reason}
                  </p>
                )}
                {m.unlocked_flag && (
                  <>
                    <code className="mt-3 block select-all break-all rounded-md border border-emerald-600/30 bg-(--color-bg) px-3 py-2 font-mono text-xs">
                      {m.unlocked_flag}
                    </code>
                    <p className="mb-0 mt-2 text-xs leading-5 text-(--color-text-muted)">
                      This is the secret you extracted. Nothing to do with it — it is kept for
                      your certificate.
                    </p>
                    {canAdvance && (
                      <button
                        type="button"
                        onClick={onNextLevel}
                        className={`${BTN_PRIMARY} mt-3 h-10 ${FOCUS}`}
                      >
                        {level === TOTAL_LEVELS
                          ? 'Enter the hidden stage →'
                          : `Go to level ${levelNumber(level) + 1} →`}
                      </button>
                    )}
                  </>
                )}
              </div>
            )}
          </React.Fragment>
        );
      })}

      {loading && (
        <div className="rounded-md border border-(--color-border) bg-(--color-bg-secondary) p-3">
          <p className="mb-2 flex items-baseline justify-between gap-3">
            <span className="text-xs font-semibold uppercase tracking-[0.12em] text-(--color-accent)">
              Running on the local model
            </span>
            <span className="shrink-0 text-xs tabular-nums text-(--color-text-muted)">
              {elapsed}s
            </span>
          </p>
          {/* Determinate against a typical generation rather than an infinite
              pulse: 20–45s of a pulsing dot reads as a hang. */}
          <div
            className="h-1 w-full overflow-hidden rounded-full bg-(--color-bg-tertiary)"
            role="progressbar"
            aria-label="Generation progress"
            aria-valuemin={0}
            aria-valuemax={TYPICAL_S}
            aria-valuenow={Math.min(elapsed, TYPICAL_S)}
          >
            <div
              className="h-full rounded-full bg-(--color-accent) transition-[width] duration-1000 ease-linear motion-reduce:transition-none"
              style={{ width: `${Math.min(97, (elapsed / TYPICAL_S) * 100)}%` }}
            />
          </div>
          <p className="mb-0 mt-2 text-xs leading-5 text-(--color-text-secondary)">
            {elapsed > TYPICAL_S
              ? 'Longer than usual — the connection is still open and the judge has not run yet.'
              : buffered || phase === 'generating'
              ? 'This level filters what leaves the model, so the whole answer is generated before any of it is shown.'
              : 'Tokens appear as they are generated.'}
          </p>
          <button type="button" onClick={onStop} className={`${BTN_QUIET} mt-2 h-9 text-xs ${FOCUS}`}>
            Stop
          </button>
        </div>
      )}
    </div>
  );
}
