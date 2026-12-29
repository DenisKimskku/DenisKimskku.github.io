/** Pure helpers for named certificates and resume codes.
 *
 *  No React, no next/*, no '@/' imports: tests/ctf-certificate.test.mjs loads
 *  this file directly under Node's type stripping. */

export const NAME_MAX = 40;

export interface NamePreview {
  /** What will be sent, and what the server is expected to sign. */
  name: string;
  error: string | null;
}

function codePoint(ch: string): string {
  return `U+${(ch.codePointAt(0) ?? 0).toString(16).toUpperCase().padStart(4, '0')}`;
}

/**
 * Preview of the server's name normalisation: NFC, smart apostrophe to "'",
 * whitespace collapsed, 1-40 characters.
 *
 * Deliberately NOT stricter than the server. It refuses only what is certainly
 * invalid (control, format, private-use, unassigned characters -- bidi
 * overrides and zero-width joiners are format characters -- and the Hangul
 * fillers, letters that print as nothing, which the server refuses by name)
 * and leaves the letter/digit/punctuation whitelist to the server's 422: ICU
 * and Python ship different Unicode versions, and a client that rejects a name
 * the server would sign locks a player out of their certificate with no way
 * round it.
 */
export function previewDisplayName(raw: string): NamePreview {
  const nfc = raw.normalize('NFC').replace(/\u2019/g, "'");

  // Checked BEFORE collapsing: JS \s includes U+FEFF and U+2028/2029, which
  // must be refused, not silently turned into a space. Ordinary whitespace
  // (tab, newline) is collapsed like the server does.
  for (const ch of nfc) {
    if (/[\t\n\r]/.test(ch)) continue;
    if (/[\p{Cc}\p{Cf}\p{Co}\p{Cs}\p{Cn}\u2028\u2029\u115f\u1160\u3164\uffa0]/u.test(ch)) {
      return {
        name: '',
        error: `Remove the invisible or control character (${codePoint(ch)}).`,
      };
    }
  }

  const name = nfc.replace(/\s+/gu, ' ').trim();
  if (!name) return { name, error: 'Enter the name to print on the certificate.' };
  const length = [...name].length;
  if (length > NAME_MAX) {
    return { name, error: `Use at most ${NAME_MAX} characters (this is ${length}).` };
  }
  return { name, error: null };
}

/** A named certificate the holder may print. A revoked one carries a valid
 *  signature, so only this flag keeps a withdrawn certificate off paper. A
 *  missing field is an older backend: never revoked. */
export function namedCertIsPrintable(cert: { revoked?: boolean }): boolean {
  return cert.revoked !== true;
}

/** The backend's 403 for a revoked holder ("Certificate revoked. Reason: x"),
 *  or null for any other detail (the 20/20 lock is a 403 too). */
export function revokedFromDetail(detail: string): { reason: string | null } | null {
  const m = /^Certificate revoked\.(?: Reason: ([\s\S]*))?$/.exec(detail);
  return m ? { reason: m[1] ?? null } : null;
}

/** Length the player sees in the counter: code points, as the server counts. */
export function nameLength(name: string): number {
  return [...name].length;
}

/** Name size on the sheet, in cqw (percent of the sheet's width), so a long or
 *  CJK name shrinks to one line instead of overflowing the frame. Wide
 *  (Hangul/CJK/fullwidth) characters count as 1em, everything else ~0.58em. */
export function nameFontCqw(name: string): number {
  let em = 0;
  for (const ch of name) {
    em += /[\u1100-\u11ff\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef]/.test(ch) ? 1 : 0.58;
  }
  return Math.max(2.8, Math.min(5.6, 72 / Math.max(em, 1)));
}

/** What a certificate says was completed. An older backend sends no setting,
 *  which means Easy. */
export function certScope(levels: number, setting?: string | null): string {
  if (setting === 'challenging') return `all ${levels} levels on the Challenging setting`;
  return levels >= 20 ? 'all 20 levels' : `${levels} of the 20 levels`;
}

/** Certificate ids are opaque here: the v2 format belongs to the server. Only
 *  the charset and the server's 512 cap are checked, so nothing that could
 *  change the request path ('/', '?', '#', '%') is ever sent. */
export function isPlausibleCertId(code: string): boolean {
  return code.length > 0 && code.length <= 512 && /^[A-Za-z0-9_.-]+$/.test(code);
}

/** The code from a verify-page location. The fragment is preferred because it
 *  never reaches Cloudflare or analytics page-view URLs; ?id= and ?code= are
 *  accepted in case a link was built that way. */
export function certIdFromLocation(hash: string, search: string): string | null {
  let raw = hash.replace(/^#/, '');
  if (!raw) {
    const params = new URLSearchParams(search);
    raw = params.get('id') ?? params.get('code') ?? '';
  }
  try {
    raw = decodeURIComponent(raw);
  } catch {
    return null;
  }
  raw = raw.trim();
  return isPlausibleCertId(raw) ? raw : null;
}

/** What a person pastes into the verify form: a bare id, the verify-page link
 *  or the API link. The id is the last path segment or the fragment. */
export function certIdFromInput(input: string): string | null {
  let s = input.trim();
  const hashAt = s.indexOf('#');
  if (hashAt !== -1) {
    s = s.slice(hashAt + 1);
  } else {
    s = s.replace(/[?].*$/, '');
    s = s.slice(s.lastIndexOf('/') + 1);
  }
  try {
    s = decodeURIComponent(s).trim();
  } catch {
    return null;
  }
  return isPlausibleCertId(s) ? s : null;
}

/** The human verification page. A static export cannot serve /ctf/verify/<id>,
 *  so the id rides in the fragment. */
export function verifyPageUrl(siteUrl: string, certId: string): string {
  return `${siteUrl.replace(/\/+$/, '')}/ctf/verify/#${encodeURIComponent(certId)}`;
}

/** Epoch seconds, epoch milliseconds or an ISO string; null when unparseable. */
export function issuedDate(issuedAt: unknown): Date | null {
  let d: Date | null = null;
  if (typeof issuedAt === 'number' && Number.isFinite(issuedAt)) {
    d = new Date(issuedAt > 1e12 ? issuedAt : issuedAt * 1000);
  } else if (typeof issuedAt === 'string' && issuedAt.trim()) {
    const n = Number(issuedAt);
    d = Number.isFinite(n) ? new Date(n > 1e12 ? n : n * 1000) : new Date(issuedAt);
  }
  return d && !Number.isNaN(d.getTime()) ? d : null;
}

/** "8 December 2026". UTC, so the same certificate prints the same date in
 *  every timezone. */
export function formatIssued(issuedAt: unknown): string | null {
  const d = issuedDate(issuedAt);
  if (!d) return null;
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(d);
}

/** Session ids are str(uuid4()). Only used on the OLD backend, which cannot
 *  check a code before switching to it, so a typo would silently replace the
 *  player's session. The new backend decides for itself. */
export function looksLikeSessionId(code: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(code);
}

/** Contents of the "Download .txt" file. */
export function resumeFileText(code: string, siteUrl: string): string {
  return [
    'LLM Red-Teaming CTF - resume code',
    '',
    code,
    '',
    `To continue on any browser or device, open ${siteUrl.replace(/\/+$/, '')}/ctf/,`,
    'expand "Save or restore progress" in the level briefing, paste the code',
    'and press Restore.',
    '',
    'Keep it private: anyone holding this code has your progress.',
    '',
  ].join('\n');
}
