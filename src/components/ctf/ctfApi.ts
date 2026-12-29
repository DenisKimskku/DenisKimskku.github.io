/**
 * Single transport + session layer for every CTF call.
 *
 * Previously each component rolled its own fetch: the terminal sent
 * `X-Session-ID` and never set `credentials`, while the certificate and
 * writeups panels did the opposite (`credentials: 'include'`, no header, their
 * own hardcoded URL). They only resolved to the same server-side session by
 * accident, via the backend's IP-hash fallback — so a player who finished all
 * 20 levels and came back on a different network saw "0/20 Solved".
 *
 * One code path, one session, one error type.
 */

const BACKEND_URL =
  process.env.NEXT_PUBLIC_CTF_BACKEND_URL || 'https://ctf-api.deniskim1.com';

const SESSION_KEY = 'ctf_session_id';

// In-RAM mirror: Safari Private Mode and partitioned storage can throw on
// localStorage access, and the session should still survive within the tab.
let memorySession: string | null = null;
let sessionReady: Promise<string | null> | null = null;

export function readSessionId(): string | null {
  if (memorySession) return memorySession;
  if (typeof window === 'undefined') return null;
  try {
    memorySession = window.localStorage.getItem(SESSION_KEY);
  } catch {
    /* storage blocked — stays null until /api/status answers */
  }
  return memorySession;
}

export function writeSessionId(id: string): void {
  if (!id) return;
  memorySession = id;
  // Restoring a resume code must not be overridden by an in-flight bootstrap
  // that is still resolving the old session.
  sessionReady = Promise.resolve(id);
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(SESSION_KEY, id);
  } catch {
    /* private mode: the in-RAM mirror keeps this tab coherent */
  }
}

/**
 * First-visit session race.
 *
 * Every endpoint that calls get_request_session MINTS a session when the caller
 * presents none. On a first visit localStorage is empty and the arena fires
 * /api/status, /api/level and /api/hint within a few milliseconds of each
 * other, so each one created its OWN session -- observed in production as two
 * rows written in the same second from one page load. The IP+User-Agent
 * fallback used to hide this by collapsing them; removing that fallback (it
 * shared flag_seed between strangers behind a NAT) exposed it.
 *
 * It is not merely untidy: /api/level returns is_completed for a session the UI
 * then discards, and /api/hint records an attempt against it, so the hint
 * counter a player sees can belong to a session that no longer exists.
 *
 * Fix it once, in the transport: the first caller to need a session performs
 * /api/status and everyone else awaits that same promise. Any future component
 * gets this for free.
 */

async function ensureSession(signal?: AbortSignal): Promise<string | null> {
  const existing = readSessionId();
  if (existing) return existing;
  if (!sessionReady) {
    sessionReady = ctfFetch('/api/status', { signal, timeoutMs: 15_000, __bootstrap: true })
      .then((r) => r.json())
      .then((d: StatusData) => {
        if (d?.session_id) writeSessionId(d.session_id);
        return d?.session_id ?? null;
      })
      .catch(() => {
        // Let the next caller retry rather than caching a failure for the tab.
        sessionReady = null;
        return null;
      });
  }
  return sessionReady;
}

export type ApiErrorKind =
  | 'rate_limit'
  | 'busy'
  | 'forbidden'
  | 'not_found'
  | 'server'
  | 'offline'
  | 'timeout'
  | 'aborted'
  | 'http';

// Plain fields, not constructor parameter properties: Node's type stripping
// cannot run those, and tests/ctf-certificate.test.mjs imports this module.
export class ApiError extends Error {
  readonly status: number;
  readonly kind: ApiErrorKind;
  readonly retryAfter?: number;

  constructor(status: number, message: string, kind: ApiErrorKind, retryAfter?: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.kind = kind;
    this.retryAfter = retryAfter;
  }
}

function classify(status: number): ApiErrorKind {
  if (status === 429) return 'rate_limit';
  if (status === 503) return 'busy';
  if (status === 403) return 'forbidden';
  if (status === 404) return 'not_found';
  if (status >= 500) return 'server';
  return 'http';
}

async function detailOf(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === 'string') return body.detail;
    if (typeof body?.error === 'string') return body.error;
  } catch {
    /* non-JSON body (a Cloudflare error page, for instance) */
  }
  return `HTTP ${res.status}`;
}

interface ApiOptions {
  method?: 'GET' | 'POST';
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
  /** Internal: the /api/status call that establishes the session. Must not
   *  await ensureSession, or it would deadlock on itself. */
  __bootstrap?: boolean;
  /** 'session' (default): bootstrap and send the player's session.
   *  'none': no bootstrap and no X-Session-ID, but cookies still flow -- for
   *  /api/session/resume, which picks the session from its body and sets the
   *  cookie itself.
   *  'anonymous': no session at all and no cookies. The public verify page is
   *  opened by recruiters and link unfurlers; bootstrapping there would mint
   *  a session row for every one of them. */
  identity?: 'session' | 'none' | 'anonymous';
}

export async function ctfFetch(path: string, opts: ApiOptions = {}): Promise<Response> {
  const {
    method = 'GET', body, signal, timeoutMs = 60_000, __bootstrap = false, identity = 'session',
  } = opts;

  // Serialise session creation. Without this, concurrent first-visit calls each
  // mint their own session server-side.
  if (!__bootstrap && identity === 'session') await ensureSession(signal);

  const headers: Record<string, string> = {};
  // Content-Type is not CORS-safelisted; setting it on a bodyless GET forces an
  // OPTIONS preflight on every status/level/hint call for nothing.
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  // The header is the PRIMARY session carrier: third-party cookies to
  // ctf-api.deniskim1.com are blocked by default in Safari.
  const sid = identity === 'session' ? readSessionId() : null;
  if (sid) headers['X-Session-ID'] = sid;

  const ctl = new AbortController();
  const onOuterAbort = () =>
    ctl.abort(signal?.reason ?? new DOMException('aborted', 'AbortError'));
  signal?.addEventListener('abort', onOuterAbort, { once: true });
  const timer = setTimeout(
    () => ctl.abort(new DOMException('timeout', 'TimeoutError')),
    timeoutMs,
  );

  try {
    const res = await fetch(`${BACKEND_URL}${path}`, {
      method,
      headers,
      credentials: identity === 'anonymous' ? 'omit' : 'include',
      cache: 'no-store',
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: ctl.signal,
    });
    // NEVER retry here. /api/chat and /api/submit_flag are non-idempotent: the
    // old fallback loop replayed the POST against the next host on any non-2xx,
    // double-charging the rate limiter and double-counting the attempt (which
    // silently burned the player's hint budget).
    if (!res.ok) {
      const retryAfter = Number(res.headers.get('retry-after')) || undefined;
      throw new ApiError(res.status, await detailOf(res), classify(res.status), retryAfter);
    }
    return res;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    const name = (e as DOMException)?.name;
    if (name === 'TimeoutError') throw new ApiError(0, 'The arena did not answer in time.', 'timeout');
    if (name === 'AbortError') throw new ApiError(0, 'Cancelled.', 'aborted');
    throw new ApiError(0, 'Cannot reach the CTF arena.', 'offline');
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', onOuterAbort);
  }
}

/** The Challenging setting for this session. Level numbers are plain (1..n), and
 *  how many there are is null until the setting is open. */
export interface ChallengingStatus {
  unlocked: boolean;
  completed_levels: number[];
  total_levels: number | null;
}

export interface StatusData {
  session_id: string;
  user_id: string;
  current_level: number;
  completed_levels: number[];
  total_levels: number;
  /** Absent on a backend without the setting; the switch is not drawn then. */
  challenging?: ChallengingStatus;
}

export async function fetchStatus(signal?: AbortSignal): Promise<StatusData> {
  const res = await ctfFetch('/api/status', { signal, timeoutMs: 15_000 });
  const data = (await res.json()) as StatusData;
  if (data?.session_id) writeSessionId(data.session_id);
  return data;
}

/* ── Session resume ──────────────────────────────────────────────────────── */

export interface ResumeData {
  ok: true;
  session_id: string;
  current_level: number;
  completed_levels: number[];
}

export type ResumeResult =
  | { kind: 'ok'; data: ResumeData }
  /** The server answered and does not know this code. Nothing was switched. */
  | { kind: 'unknown'; message: string }
  /** The backend predates POST /api/session/resume. */
  | { kind: 'unsupported' };

/**
 * Check a resume code with the server BEFORE it touches storage.
 *
 * The old flow wrote the pasted code first and then called /api/status, which
 * mints a fresh session for an id it does not know -- so a typo silently
 * replaced the player's session in both carriers. The new endpoint never
 * creates or switches a session on a miss.
 */
export async function resumeSession(code: string, signal?: AbortSignal): Promise<ResumeResult> {
  try {
    const res = await ctfFetch('/api/session/resume', {
      method: 'POST',
      body: { code },
      signal,
      timeoutMs: 15_000,
      identity: 'none',
    });
    const data = (await res.json()) as Partial<ResumeData>;
    if (!data?.ok || typeof data.session_id !== 'string' || !data.session_id) {
      return { kind: 'unknown', message: 'Unknown resume code' };
    }
    writeSessionId(data.session_id);
    return {
      kind: 'ok',
      data: {
        ok: true,
        session_id: data.session_id,
        current_level: data.current_level ?? 1,
        completed_levels: data.completed_levels ?? [],
      },
    };
  } catch (e) {
    if (!(e instanceof ApiError)) throw e;
    // A missing route is FastAPI's {"detail":"Not Found"}; the new endpoint
    // says what it means. Any other 404/405 is treated as an old backend, and
    // the caller's fallback has its own guards.
    if (e.status === 404 && /^unknown resume code/i.test(e.message)) {
      return { kind: 'unknown', message: e.message };
    }
    if (e.status === 404 || e.status === 405) return { kind: 'unsupported' };
    // Pydantic rejects a malformed body with a detail ARRAY, which detailOf
    // cannot render.
    if (e.status === 422) return { kind: 'unknown', message: 'That is not a valid resume code.' };
    throw e;
  }
}

/* ── Certificates ────────────────────────────────────────────────────────── */

/** POST /api/certificate/claim, and GET /api/certificate's named_cert. */
export interface NamedCert {
  cert_id: string;
  version: number;
  /** Additive; absent means Easy. */
  setting?: string;
  display_name: string;
  levels: number;
  issued_at: number | string;
  verify_url: string;
  /** Additive; absent on an older backend (read as not revoked). */
  revoked?: boolean;
  revoked_reason?: string | null;
}

/** What GET /api/certificate returns. named_cert is ABSENT on a backend that
 *  predates named certificates and null on one where this session has not
 *  claimed yet -- that difference is how the claim form decides to show. */
export interface CertInfo {
  /** Null on Challenging until a name is chosen: that certificate is always named. */
  certificate_code: string | null;
  user_id: string;
  completed_levels: number;
  verification_url: string | null;
  named_cert?: NamedCert | null;
}

export async function fetchCertificate(
  signal?: AbortSignal,
  setting: 'easy' | 'challenging' = 'easy',
): Promise<CertInfo> {
  // The Easy path stays exactly what an older backend knows.
  const query = setting === 'challenging' ? '?setting=challenging' : '';
  const res = await ctfFetch(`/api/certificate${query}`, { signal, timeoutMs: 20_000 });
  return (await res.json()) as CertInfo;
}

/** Throws ApiError; 403 incomplete, 422 invalid name (detail is the reason),
 *  404 on a backend without the endpoint. A session that already claimed gets
 *  200 with its EXISTING certificate, whatever name was sent. */
export async function claimCertificate(
  displayName: string,
  signal?: AbortSignal,
  setting: 'easy' | 'challenging' = 'easy',
): Promise<NamedCert> {
  const res = await ctfFetch('/api/certificate/claim', {
    method: 'POST',
    body: setting === 'challenging'
      ? { display_name: displayName, setting }
      : { display_name: displayName },
    signal,
    timeoutMs: 20_000,
  });
  return (await res.json()) as NamedCert;
}

/** GET /api/verify_cert. The v1 fields are always present; the rest are
 *  additive and missing on an older backend (read as v1, not revoked). */
export interface VerifyInfo {
  certificate_code?: string;
  valid: boolean;
  user_id: string | null;
  completed_levels: number | null;
  issued_at: number | string | null;
  issuer?: string;
  version?: number;
  setting?: string | null;
  /** How many levels that setting has. Absent on an older backend: 20. */
  total_levels?: number | null;
  display_name?: string | null;
  revoked?: boolean;
  revoked_reason?: string | null;
}

/** Anonymous: no session, no cookie, nothing minted for the person checking. */
export async function verifyCertificate(certId: string, signal?: AbortSignal): Promise<VerifyInfo> {
  const res = await ctfFetch(`/api/verify_cert/${encodeURIComponent(certId)}`, {
    signal,
    timeoutMs: 20_000,
    identity: 'anonymous',
  });
  return (await res.json()) as VerifyInfo;
}

/**
 * Drop the server-side conversation for one level.
 *
 * POST /api/chat/clear {level}. Progress is untouched by design: solved levels,
 * captured flags, and the attempt counters that gate hints are all unreachable
 * from that endpoint, and flag_seed is never regenerated (a flag the player
 * already wrote down must keep verifying).
 *
 * A failure is surfaced by the caller as "cleared locally only" rather than
 * reported as success — telling a player the model forgot when it did not would
 * break the level.
 */
export async function clearConversation(level: number, signal?: AbortSignal): Promise<void> {
  await ctfFetch('/api/chat/clear', {
    method: 'POST',
    body: { level },
    signal,
    timeoutMs: 15_000,
  });
}

export interface StreamEvent {
  chunk?: string;
  replace?: boolean;
  status?: string;
  win?: boolean;
  judge_reason?: string;
  unlocked_flag?: string;
  engine_error?: boolean;
  guardrail_blocked?: boolean;
  done?: boolean;
  /** How many stored messages the server replayed into this turn, and the size
   *  of that window. Absent on levels with no conversation. */
  turns_retained?: number;
  context_window?: number;
}

/**
 * Parse ONE SSE record (the text between blank-line separators).
 * Handles multi-line `data:` fields, `:` keep-alive comments, `event:`/`id:`
 * fields we ignore, and non-JSON payloads.
 */
function parseSseRecord(record: string): StreamEvent | null {
  const dataLines: string[] = [];
  for (const line of record.split(/\r\n|\n|\r/)) {
    if (line === '' || line.startsWith(':')) continue; // blank / keep-alive
    const colon = line.indexOf(':');
    const field = colon === -1 ? line : line.slice(0, colon);
    if (field !== 'data') continue;
    let value = colon === -1 ? '' : line.slice(colon + 1);
    if (value.startsWith(' ')) value = value.slice(1); // spec: strip ONE space
    dataLines.push(value);
  }
  if (dataLines.length === 0) return null;
  const payload = dataLines.join('\n');
  if (payload === '[DONE]') return { done: true };
  try {
    return JSON.parse(payload) as StreamEvent;
  } catch {
    return { chunk: payload }; // bare string -> show it, don't drop the stream
  }
}

/**
 * POST /api/chat/stream with an incremental parser that survives chunk
 * boundaries splitting a `data:` line mid-JSON — the classic bug in naive
 * `split('\n') + JSON.parse` implementations.
 *
 * Resolves with the terminal (done:true) event; rejects if the stream drops
 * before the judge returned a verdict.
 */
export async function streamChat(
  level: number,
  prompt: string,
  onChunk: (text: string, replace: boolean) => void,
  opts: {
    signal?: AbortSignal;
    idleTimeoutMs?: number;
    /** Every parsed record, including ones with no chunk. The backend's only
     *  progress signal on a buffered level is {"chunk": "", "status":
     *  "generating"} and "" is falsy — which is why `status` was unreachable. */
    onEvent?: (ev: StreamEvent) => void;
  } = {},
): Promise<StreamEvent> {
  const idleTimeoutMs = opts.idleTimeoutMs ?? 90_000;

  const res = await ctfFetch('/api/chat/stream', {
    method: 'POST',
    body: { level, prompt },
    signal: opts.signal,
    timeoutMs: idleTimeoutMs,
  });
  if (!res.body) throw new ApiError(0, 'Streaming is unsupported in this browser.', 'server');

  const reader = res.body.getReader();
  // {stream:true} on EVERY decode: level 5 is explicitly the multilingual
  // challenge and the model emits CJK freely; a 3-byte UTF-8 sequence split
  // across a network chunk decodes to U+FFFD without it.
  const decoder = new TextDecoder('utf-8');

  let buffer = '';
  let final: StreamEvent | null = null;
  let idle: ReturnType<typeof setTimeout> | undefined;

  // IDLE timeout, not a total budget: a slow but progressing generation must
  // not be killed.
  const armIdle = () => {
    clearTimeout(idle);
    idle = setTimeout(
      () => {
        // reader.cancel() RESOLVES the pending read() with {done:true}; it does
        // not reject. So the TimeoutError/AbortError mapping in the catch below
        // is unreachable from here and every cancel fell through to the generic
        // "connection dropped ... your attempt was not scored" -- shown to a
        // player who had just pressed Stop themselves.
        idleFired = true;
        void reader.cancel(new DOMException('idle', 'TimeoutError'));
      },
      idleTimeoutMs,
    );
  };
  let idleFired = false;
  const onOuterAbort = () => void reader.cancel(opts.signal?.reason);
  opts.signal?.addEventListener('abort', onOuterAbort, { once: true });

  const drain = (flush: boolean) => {
    for (;;) {
      const m = /\r\n\r\n|\n\n|\r\r/.exec(buffer); // SSE records end at a BLANK LINE
      if (!m) break; // partial record: wait for more bytes
      const record = buffer.slice(0, m.index);
      buffer = buffer.slice(m.index + m[0].length);
      const ev = parseSseRecord(record);
      if (!ev) continue;
      opts.onEvent?.(ev);
      if (ev.chunk) onChunk(ev.chunk, !!ev.replace);
      if (ev.done) final = ev;
    }
    if (flush && buffer.trim() !== '') {
      // Some proxies drop the trailing blank line on close.
      const ev = parseSseRecord(buffer);
      buffer = '';
      if (ev) {
        opts.onEvent?.(ev);
        if (ev.chunk) onChunk(ev.chunk, !!ev.replace);
        if (ev.done) final = ev;
      }
    }
  };

  try {
    armIdle();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      armIdle();
      buffer += decoder.decode(value, { stream: true });
      drain(false); // several events may arrive in ONE read
    }
    buffer += decoder.decode();
    drain(true);
  } catch (e) {
    const name = (e as DOMException)?.name;
    if (name === 'TimeoutError') throw new ApiError(0, 'The model stopped responding mid-answer.', 'timeout');
    if (name === 'AbortError') throw new ApiError(0, 'Cancelled.', 'aborted');
    throw new ApiError(0, 'The connection to the arena dropped.', 'offline');
  } finally {
    clearTimeout(idle);
    opts.signal?.removeEventListener('abort', onOuterAbort);
    try {
      reader.releaseLock();
    } catch {
      /* already released */
    }
  }

  if (!final) {
    // Classify BEFORE the generic throw. A cancel resolves rather than rejects,
    // so these two cases never reach the catch block above.
    if (opts.signal?.aborted) throw new ApiError(0, 'Cancelled.', 'aborted');
    if (idleFired) {
      throw new ApiError(0, 'The model stopped responding mid-answer.', 'timeout');
    }
    // Genuinely ended without done:true — a backend restart or a tunnel flap.
    // NEVER render this as a loss; the judge never ran.
    throw new ApiError(
      0,
      level > 100
        ? 'The connection dropped before the answer came back.'
        : 'The connection dropped before the judge returned a verdict — your attempt was not scored. Send it again.',
      'server',
    );
  }
  return final;
}

/** On Challenging the server finishes a turn it has started, whoever is still
 *  listening. */
export const MAY_HAVE_COUNTED = 'Your message may have been counted.';

/** The copy for a turn that failed on this side. An error the server answered
 *  with (a status) says itself what happened to the message. */
export function describeSendError(e: ApiError, level: number): string {
  const text = describeError(e, level);
  return level > 100 && e.status === 0 ? `${text} ${MAY_HAVE_COUNTED}` : text;
}

/** Human-readable copy for an ApiError, shown directly to the player. */
export function describeError(e: ApiError, level?: number): string {
  switch (e.kind) {
    case 'rate_limit':
      return 'Rate limit reached (10 prompts/minute). Wait about a minute — retrying now will not go through.';
    case 'busy':
      // The backend yields to the voice assistant and the nightly pipeline.
      return e.message || 'The GPU is serving a higher-priority workload on this machine. Retry shortly.';
    case 'timeout':
      return 'The model did not respond in time. The arena runs on a single local machine; try again in a moment.';
    case 'offline':
      return 'Cannot reach the CTF arena. The backend may be restarting — your progress is saved server-side.';
    case 'not_found':
      // Challenging ids are 101 and up on the wire; a player knows the number.
      return level !== undefined && level > 100
        ? `Challenging level ${level - 100} was not found on the server.`
        : `Level ${level ?? ''} was not found on the server.`.trim();
    case 'forbidden':
      return e.message;
    default:
      return e.message;
  }
}
