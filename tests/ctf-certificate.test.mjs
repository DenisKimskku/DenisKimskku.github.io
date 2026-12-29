// CTF named certificate, verify page and session resume (frontend side).
//
// ctfCert.ts, ctfLevels.ts and ctfApi.ts are React-free, so Node loads them
// directly and strips their types. ctfApi.ts is exercised against a stubbed
// global fetch: nothing here reaches the network or a real backend.
//
// Special characters are built with String.fromCodePoint so this file stays
// plain ASCII -- a literal bidi override in a test source is its own hazard.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  NAME_MAX, certIdFromInput, certIdFromLocation, formatIssued, isPlausibleCertId,
  looksLikeSessionId, nameFontCqw, nameLength, namedCertIsPrintable, previewDisplayName,
  resumeFileText, revokedFromDetail, verifyPageUrl,
} from '../src/components/ctf/ctfCert.ts';
import { isLevelUnlocked, lockedMessage } from '../src/components/ctf/ctfLevels.ts';
import {
  claimCertificate, readSessionId, resumeSession, verifyCertificate, writeSessionId,
} from '../src/components/ctf/ctfApi.ts';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const cp = (...codes) => String.fromCodePoint(...codes);
const HONG = cp(0xd64d, 0xae38, 0xb3d9); // a Hangul name

/* ── Progression rule ────────────────────────────────────────────────────── */

test('isLevelUnlocked mirrors the server rule: N==1, N-1 solved, or N solved', () => {
  const completed = [1, 2, 5];
  const open = [];
  for (let n = 1; n <= 20; n++) if (isLevelUnlocked(n, completed)) open.push(n);
  // 4 stays shut: the old max(current, highest+1) formula opened it, and the
  // server then refused every prompt on it with a 403.
  assert.deepEqual(open, [1, 2, 3, 5, 6]);
  assert.deepEqual(
    Array.from({ length: 20 }, (_, i) => i + 1).filter((n) => isLevelUnlocked(n, [])),
    [1],
  );
});

test('lockedMessage matches the backend 403 detail', () => {
  assert.equal(lockedMessage(7), 'Level 7 is locked. Complete Level 6 first.');
  const routes = path.join(ROOT, 'ctf_backend/app/api/routes.py');
  if (!fs.existsSync(routes)) return; // backend not in this checkout
  const src = fs.readFileSync(routes, 'utf8');
  // _name(3) is "Level 3" on Easy, and "Challenging Level 3" on the other setting.
  assert.match(src, /is locked\. Complete \{_name\(level_id - 1\)\} first\./);
  assert.match(src, /return "Level %d" % level_id/);
});

/* ── Display-name preview ────────────────────────────────────────────────── */

test('previewDisplayName normalises like the server: NFC, apostrophe, whitespace', () => {
  assert.deepEqual(previewDisplayName(HONG), { name: HONG, error: null });
  assert.equal(previewDisplayName(HONG.normalize('NFD')).name, HONG);
  assert.equal(previewDisplayName('  Minseok   Kim ').name, 'Minseok Kim');
  assert.equal(previewDisplayName(`Conan O${cp(0x2019)}Brien`).name, "Conan O'Brien");
  assert.equal(previewDisplayName(`${cp(0xd64d)}${cp(0x3000)}${cp(0xae38, 0xb3d9)}`).name, `${cp(0xd64d)} ${cp(0xae38, 0xb3d9)}`);
  assert.equal(previewDisplayName(`Jean${cp(0xa0)}Luc`).name, 'Jean Luc');
  assert.equal(previewDisplayName('J.-P. Sartre').error, null);
});

test('previewDisplayName refuses control, bidi and zero-width characters', () => {
  for (const bad of [0x202e, 0x202a, 0x2066, 0x2069, 0x200f, 0x200b, 0x200d, 0xfeff, 0x0000, 0xe000, 0xe0001]) {
    const r = previewDisplayName(`Kim${cp(bad)}Lee`);
    assert.ok(r.error, `U+${bad.toString(16)} must be refused`);
    assert.match(r.error, new RegExp(`U\\+${bad.toString(16).toUpperCase().padStart(4, '0')}`));
  }
});

test('previewDisplayName refuses the Hangul fillers the server refuses', () => {
  // Category Lo, so a letter-class check passes them, but they print as
  // nothing: a blank certificate, or "Den" padded into a different string.
  for (const bad of [0x3164, 0xffa0, 0x115f, 0x1160]) {
    for (const name of [cp(bad), `Den${cp(bad)}`, cp(bad).repeat(40)]) {
      const r = previewDisplayName(name);
      assert.ok(r.error, `U+${bad.toString(16)} must be refused`);
      assert.match(r.error, new RegExp(`U\\+${bad.toString(16).toUpperCase().padStart(4, '0')}`));
    }
  }
  assert.equal(previewDisplayName(HONG).error, null); // real Hangul is fine
});

test('previewDisplayName length is 1-40 code points after normalisation', () => {
  assert.ok(previewDisplayName('').error);
  assert.ok(previewDisplayName('   ').error);
  assert.equal(previewDisplayName('a'.repeat(NAME_MAX)).error, null);
  assert.match(previewDisplayName('a'.repeat(NAME_MAX + 1)).error, /at most 40/);
  // 40 astral letters are 80 UTF-16 units but 40 code points: still allowed.
  const astral = cp(0x10400).repeat(40);
  assert.equal(previewDisplayName(astral).error, null);
  assert.equal(nameLength(astral), 40);
});

test('previewDisplayName is never stricter than the server on character classes', () => {
  // Digits are allowed by the contract; anything else is the server's 422 call.
  assert.equal(previewDisplayName('Kim 2').error, null);
  assert.equal(previewDisplayName('<script>').error, null);
});

test('nameFontCqw shrinks long and wide names within bounds', () => {
  assert.equal(nameFontCqw('Kim'), 5.6);
  assert.equal(nameFontCqw(HONG.repeat(13)), 2.8);
  const mid = nameFontCqw('Minseok Denis Kim of Seoul');
  assert.ok(mid < 5.6 && mid > 2.8);
});

/* ── Verify links ────────────────────────────────────────────────────────── */

const CODE = 'CERT-LLM-REDTEAM-djE6dXNlcl8wYmFkYzBkZToyMDoxNzk2NzA5MjUy.XvvMIVPxSaq_kmN6jV5DLw';

test('certIdFromLocation reads the fragment, then ?id= / ?code=', () => {
  assert.equal(certIdFromLocation(`#${CODE}`, ''), CODE);
  assert.equal(certIdFromLocation(`#${encodeURIComponent(CODE)}`, ''), CODE);
  assert.equal(certIdFromLocation('', `?id=${CODE}`), CODE);
  assert.equal(certIdFromLocation('', `?code=${CODE}`), CODE);
  assert.equal(certIdFromLocation('', ''), null);
  assert.equal(certIdFromLocation('#foo/bar', ''), null);
  assert.equal(certIdFromLocation('#<script>', ''), null);
  assert.equal(certIdFromLocation('#%E0%A4%A', ''), null); // malformed escape
  assert.equal(certIdFromLocation(`#${'A'.repeat(513)}`, ''), null);
  assert.ok(isPlausibleCertId('A'.repeat(512)));
});

test('certIdFromInput accepts a bare id, the verify page link and the API link', () => {
  assert.equal(certIdFromInput(`  ${CODE} `), CODE);
  assert.equal(certIdFromInput(`https://deniskim1.com/ctf/verify/#${CODE}`), CODE);
  assert.equal(certIdFromInput(`https://ctf-api.deniskim1.com/api/verify_cert/${CODE}`), CODE);
  assert.equal(certIdFromInput('https://deniskim1.com/ctf/verify/'), null);
});

test('verifyPageUrl puts the id in the fragment', () => {
  assert.equal(verifyPageUrl('https://deniskim1.com/', CODE), `https://deniskim1.com/ctf/verify/#${CODE}`);
});

test('formatIssued is UTC and accepts seconds, milliseconds and ISO strings', () => {
  // 1796709252 is 2026-12-08 05:54 UTC (14:54 KST).
  assert.equal(formatIssued(1796709252), '8 December 2026');
  assert.equal(formatIssued(1796709252000), '8 December 2026');
  assert.equal(formatIssued('1796709252'), '8 December 2026');
  assert.equal(formatIssued('2026-12-08T23:30:00Z'), '8 December 2026');
  assert.equal(formatIssued('not a date'), null);
  assert.equal(formatIssued(null), null);
});

test('looksLikeSessionId accepts uuid4 shape only', () => {
  assert.ok(looksLikeSessionId('5a3b0c1d-1c2b-4f5e-9a7d-0123456789ab'));
  assert.ok(!looksLikeSessionId('5a3b0c1d'));
  assert.ok(!looksLikeSessionId('user_5ca1ab1e'));
});

test('resumeFileText carries the code and how to use it', () => {
  const txt = resumeFileText('abc-123', 'https://deniskim1.com/');
  assert.match(txt, /abc-123/);
  assert.match(txt, /https:\/\/deniskim1\.com\/ctf\//);
  assert.match(txt, /Save or restore progress/);
});

/* ── Transport (stubbed fetch) ───────────────────────────────────────────── */

function stubFetch(handler) {
  const calls = [];
  const original = globalThis.fetch;
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), init });
    const { status = 200, body = {} } = handler(String(url), init) ?? {};
    return new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  };
  return { calls, restore: () => { globalThis.fetch = original; } };
}

const SID = '11111111-2222-4333-8444-555555555555';
const OTHER = '99999999-8888-4777-8666-555555555555';

test('resumeSession: an unknown code changes nothing and mints nothing', async () => {
  writeSessionId(SID);
  const f = stubFetch(() => ({ status: 404, body: { detail: 'Unknown resume code' } }));
  try {
    const r = await resumeSession('typo-code');
    assert.equal(r.kind, 'unknown');
    assert.equal(readSessionId(), SID);
    assert.equal(f.calls.length, 1, 'no /api/status bootstrap');
    const { url, init } = f.calls[0];
    assert.match(url, /\/api\/session\/resume$/);
    assert.equal(init.method, 'POST');
    assert.deepEqual(JSON.parse(init.body), { code: 'typo-code' });
    assert.equal(init.headers['X-Session-ID'], undefined, 'the body, not the header, names the session');
    assert.equal(init.credentials, 'include', 'so the server can set the session cookie');
  } finally {
    f.restore();
  }
});

test('resumeSession: a missing route means an older backend', async () => {
  const f = stubFetch(() => ({ status: 404, body: { detail: 'Not Found' } }));
  try {
    assert.equal((await resumeSession(OTHER)).kind, 'unsupported');
    assert.equal(readSessionId(), SID);
  } finally {
    f.restore();
  }
});

test('resumeSession: a known code switches the session', async () => {
  const f = stubFetch(() => ({
    body: { ok: true, session_id: OTHER, current_level: 4, completed_levels: [1, 2, 3] },
  }));
  try {
    const r = await resumeSession(OTHER);
    assert.equal(r.kind, 'ok');
    assert.deepEqual(r.data.completed_levels, [1, 2, 3]);
    assert.equal(readSessionId(), OTHER);
  } finally {
    f.restore();
  }
});

test('verifyCertificate is anonymous: no session header, no cookies, no bootstrap', async () => {
  const f = stubFetch(() => ({
    body: { valid: true, user_id: 'user_0badc0de', completed_levels: 20, issued_at: 1796709252 },
  }));
  try {
    const info = await verifyCertificate(CODE);
    assert.equal(info.valid, true);
    assert.equal(f.calls.length, 1);
    assert.ok(f.calls[0].url.endsWith(`/api/verify_cert/${CODE}`), f.calls[0].url);
    assert.equal(f.calls[0].init.headers['X-Session-ID'], undefined);
    assert.equal(f.calls[0].init.credentials, 'omit');
  } finally {
    f.restore();
  }
});

test('claimCertificate posts the name with the session and surfaces the 422 reason', async () => {
  const f = stubFetch(() => ({ status: 422, body: { detail: 'U+202E is not allowed' } }));
  try {
    await assert.rejects(claimCertificate('Kim'), (e) => e.status === 422 && e.message === 'U+202E is not allowed');
    const { url, init } = f.calls[0];
    assert.match(url, /\/api\/certificate\/claim$/);
    assert.deepEqual(JSON.parse(init.body), { display_name: 'Kim' });
    assert.equal(init.headers['X-Session-ID'], readSessionId());
  } finally {
    f.restore();
  }
});

/* ── Static guarantees ───────────────────────────────────────────────────── */

function filesUnder(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((d) =>
    d.isDirectory() ? filesUnder(path.join(dir, d.name)) : [path.join(dir, d.name)],
  );
}

test('CTF components and routes never use dangerouslySetInnerHTML', () => {
  const files = [
    ...filesUnder(path.join(ROOT, 'src/components/ctf')),
    ...filesUnder(path.join(ROOT, 'src/app/ctf')),
  ].filter((f) => /\.(tsx?|jsx?)$/.test(f));
  assert.ok(files.length > 5);
  for (const f of files) {
    assert.ok(!fs.readFileSync(f, 'utf8').includes('dangerouslySetInnerHTML'), path.relative(ROOT, f));
  }
});

test('the certificate name renders inside <bdi>, and only the sheet sets landscape', () => {
  const sheet = fs.readFileSync(path.join(ROOT, 'src/components/ctf/CertificateSheet.tsx'), 'utf8');
  assert.match(sheet, /<bdi dir="auto">\{data\.displayName\}<\/bdi>/);
  assert.match(sheet, /@page\{size:A4 landscape;margin:0\}/);
  const css = fs.readFileSync(path.join(ROOT, 'src/styles/globals.css'), 'utf8');
  assert.ok(!/landscape/.test(css), 'the CV keeps the global portrait @page');
});

test('the verify page is noindex', () => {
  const page = fs.readFileSync(path.join(ROOT, 'src/app/ctf/verify/page.tsx'), 'utf8');
  assert.match(page, /robots:\s*\{\s*index:\s*false/);
});

test('the certificate tab prints and copies the human verify page, not the server link', () => {
  // The server's verify_url / verification_url can be the JSON API endpoint;
  // the tab and the public page must print the same "Verify at" line.
  const tab = fs.readFileSync(path.join(ROOT, 'src/components/ctf/CTFCertificate.tsx'), 'utf8');
  assert.ok(!/\.verify_url\b/.test(tab), 'no server verify_url on the sheet');
  assert.ok(!/\.verification_url\b/.test(tab), 'no server verification_url in the copy button');
  assert.match(tab, /verifyPageUrl\(SITE_URL, certId\)/);
});

/* ── Revocation reaches the holder's tab ─────────────────────────────────── */

test('a revoked named certificate is never printable', () => {
  assert.equal(namedCertIsPrintable({ revoked: true, revoked_reason: 'cheated' }), false);
  assert.equal(namedCertIsPrintable({ revoked: false }), true);
  // An older backend sends no field: not revoked.
  assert.equal(namedCertIsPrintable({}), true);
});

test('revokedFromDetail reads the backend 403 for a revoked holder', () => {
  assert.deepEqual(revokedFromDetail('Certificate revoked. Reason: duplicate account'),
    { reason: 'duplicate account' });
  assert.deepEqual(revokedFromDetail('Certificate revoked.'), { reason: null });
  assert.equal(revokedFromDetail('Certificate locked. Complete all 20 levels to claim. Current progress: 3/20'), null);
  const routes = path.join(ROOT, 'ctf_backend/app/api/routes.py');
  if (!fs.existsSync(routes)) return; // backend not in this checkout
  const src = fs.readFileSync(routes, 'utf8');
  assert.match(src, /"Certificate revoked\."/);
  assert.match(src, /" Reason: %s"/);
});

test('the holder tab hides the sheet and the Print button when revoked', () => {
  const src = fs.readFileSync(path.join(ROOT, 'src/components/ctf/CTFCertificate.tsx'), 'utf8');
  const named = src.slice(src.indexOf('function NamedView'), src.indexOf('function UnnamedView'));
  const guard = named.indexOf('namedCertIsPrintable(cert)');
  assert.ok(guard !== -1, 'NamedView must decide with namedCertIsPrintable');
  assert.ok(guard < named.indexOf('<PrintableCertificate'), 'checked before the sheet mounts');
  assert.ok(guard < named.indexOf('window.print()'), 'checked before the Print button');
  assert.match(src, /revokedFromDetail\(/);
});
