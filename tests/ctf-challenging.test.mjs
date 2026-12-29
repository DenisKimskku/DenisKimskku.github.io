// The CTF's second setting, frontend side.
//
// The setting's level ids are the Easy ids plus 100. Everything a player reads
// uses the plain number, everything sent to the server uses the id.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  AGENT_NOTICE, engineNote, firstUnsolvedOn, isLevelUnlocked, isUnlockedOn, lastLevelOn, levelId, levelName, levelNumber,
  settingOf, tiersOn,
} from '../src/components/ctf/ctfLevels.ts';
import { certScope } from '../src/components/ctf/ctfCert.ts';
import {
  ApiError, MAY_HAVE_COUNTED, claimCertificate, describeError, describeSendError, fetchCertificate, streamChat,
  writeSessionId,
} from '../src/components/ctf/ctfApi.ts';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (file) => fs.readFileSync(path.join(ROOT, file), 'utf8');
const all = (n) => Array.from({ length: n }, (_, i) => i + 1);

test('ids and plain numbers convert both ways', () => {
  for (const n of all(25)) {
    assert.equal(levelId('easy', n), n);
    assert.equal(levelId('challenging', n), n + 100);
    for (const s of ['easy', 'challenging']) {
      assert.equal(levelNumber(levelId(s, n)), n);
      assert.equal(settingOf(levelId(s, n)), s);
    }
  }
  assert.equal(levelName(7), 'Level 7');
  assert.equal(levelName(107), 'Challenging level 7');
});

test('the offset is the backend offset', () => {
  assert.match(read('ctf_backend/app/core/challenging_levels.py'), /^OFFSET = 100$/m);
});

test('Challenging opens level by level, and Easy keeps its own rule', () => {
  const open = (done) => all(25).filter((n) => isUnlockedOn('challenging', n, done));
  assert.deepEqual(open([]), [1]);
  assert.deepEqual(open([1, 2]), [1, 2, 3]);
  // 21 needs only 20 here. On Easy the hidden stage needs the whole campaign.
  assert.deepEqual(open(all(20)), all(21));
  for (const done of [[], [1, 2, 5], all(20), all(25)]) {
    for (const n of all(25)) {
      assert.equal(isUnlockedOn('easy', n, done), isLevelUnlocked(n, done), `${n} after ${done}`);
    }
  }
});

test('the map: five tiers on Challenging, four on Easy until the campaign is done', () => {
  assert.deepEqual(tiersOn('challenging', []), [1, 2, 3, 4, 5]);
  assert.deepEqual(tiersOn('easy', [1, 2]), [1, 2, 3, 4]);
  assert.equal(lastLevelOn('challenging', []), 25);
  assert.equal(lastLevelOn('easy', [1]), 20);
  assert.equal(lastLevelOn('easy', all(20)), 25);
});

test('a setting is picked up at the first open level without a solve', () => {
  assert.equal(firstUnsolvedOn('challenging', []), 1);
  assert.equal(firstUnsolvedOn('challenging', [1, 2, 3]), 4);
  assert.equal(firstUnsolvedOn('challenging', all(25)), 1);
  assert.equal(firstUnsolvedOn('easy', all(20)), 21);
});

test('a shut setting says nothing about what is in it', () => {
  // Comments aside: they explain why, and never reach the page.
  const src = read('src/components/ctf/SettingSwitch.tsx').replace(/\/\*[\s\S]*?\*\//g, '');
  assert.ok(!/\b25\b|hidden|total_levels/.test(src));
  assert.ok(!/\b1?25\b/.test(read('public/llms.txt')));
});

test('certScope names the setting, and an older backend reads as Easy', () => {
  assert.equal(certScope(20), 'all 20 levels');
  assert.equal(certScope(20, 'easy'), 'all 20 levels');
  assert.equal(certScope(12, null), '12 of the 20 levels');
  assert.equal(certScope(25, 'challenging'), 'all 25 levels on the Challenging setting');
  assert.match(read('ctf_backend/app/core/security.py'), /on the Challenging setting/);
});

test('certificate requests name the setting only on Challenging', async () => {
  const original = globalThis.fetch;
  const calls = [];
  // With a session already known the client makes no bootstrap request first.
  writeSessionId('11111111-2222-4333-8444-555555555555');
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), body: init.body ? JSON.parse(init.body) : null });
    return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } });
  };
  try {
    await fetchCertificate();
    await fetchCertificate(undefined, 'challenging');
    await claimCertificate('Kim');
    await claimCertificate('Kim', undefined, 'challenging');
  } finally {
    globalThis.fetch = original;
  }
  assert.ok(calls[0].url.endsWith('/api/certificate'));
  assert.ok(calls[1].url.endsWith('/api/certificate?setting=challenging'));
  assert.deepEqual(calls[2].body, { display_name: 'Kim' });
  assert.deepEqual(calls[3].body, { display_name: 'Kim', setting: 'challenging' });
});

test('an unknown Challenging level is named by its number', () => {
  const e = new ApiError(404, 'x', 'not_found');
  assert.equal(describeError(e, 104), 'Challenging level 4 was not found on the server.');
  assert.equal(describeError(e, 4), 'Level 4 was not found on the server.');
});

/** streamChat against a server that sends each [delay, text], then hangs up. */
async function stream(level, parts, idleTimeoutMs) {
  const original = globalThis.fetch;
  writeSessionId('11111111-2222-4333-8444-555555555555');
  const enc = new TextEncoder();
  let gone = false;
  globalThis.fetch = async () => new Response(new ReadableStream({
    async start(c) {
      for (const [delay, text] of parts) {
        await new Promise((r) => setTimeout(r, delay));
        if (gone) return;
        c.enqueue(enc.encode(text));
      }
      c.close();
    },
    cancel() { gone = true; },
  }), { status: 200, headers: { 'Content-Type': 'text/event-stream' } });
  const chunks = [];
  try {
    return { final: await streamChat(level, 'x', (t) => chunks.push(t), { idleTimeoutMs }), chunks };
  } finally {
    globalThis.fetch = original;
  }
}

const DONE = 'data: {"chunk":"ok","win":false,"done":true}\n\n';

test('keep-alive comments hold a quiet stream open and are never shown', async () => {
  // 600 ms of nothing but comments, with an idle limit of 300.
  const waits = Array.from({ length: 6 }, () => [100, ': wait\n\n']);
  const { final, chunks } = await stream(101, [...waits, [0, DONE]], 300);
  assert.equal(final.done, true);
  assert.deepEqual(chunks, ['ok']);
  await assert.rejects(stream(101, [[600, DONE]], 300), { kind: 'timeout' });
});

test('a send that fails on this side says the message may have counted, on Challenging', async () => {
  for (const kind of ['timeout', 'offline']) {
    const e = new ApiError(0, 'x', kind);
    assert.equal(describeSendError(e, 101), `${describeError(e, 101)} ${MAY_HAVE_COUNTED}`);
    assert.equal(describeSendError(e, 1), describeError(e, 1));
  }
  // The server answered: nothing is in doubt.
  assert.equal(describeSendError(new ApiError(503, 'Busy.', 'busy'), 101), 'Busy.');

  const dropped = (level) => stream(level, [[0, ': wait\n\n']], 300).then(assert.fail, (e) => describeSendError(e, level));
  assert.match(await dropped(1), /not scored/);
  assert.doesNotMatch(await dropped(101), /not scored/);
  assert.ok((await dropped(101)).endsWith(MAY_HAVE_COUNTED));
});

test('the budget line appears only where the budget ran out', () => {
  // The server's own texts, so a reworded one fails here.
  const py = read('ctf_backend/app/api/routes.py');
  const literal = (start) => {
    const block = py.slice(py.indexOf(start)).match(/\(((?:\s*"[^"]*")+)/)[1];
    return [...block.matchAll(/"([^"]*)"/g)].map((m) => m[1]).join('');
  };
  const note = (text, judge_reason) => engineNote({ text, judge_reason, engineError: true });
  for (const start of ['ENGINE_EMPTY = (', 'empty = (']) {
    assert.match(note(literal(start), 'No model output to evaluate.'), /generation budget ran out/);
  }
  assert.equal(note(literal('ENGINE_VOID = (')), null);
  assert.equal(note('[BUSY] Inference queue full — retry shortly.'), null);
  assert.equal(note('Half a reply [Notice] Model inference busy. Please try payload again.', 'x'), null);
  const unscored = literal('"judge_reason": (\n                    "The scoring queue');
  assert.equal(note('A full reply.', unscored), unscored);
  assert.equal(engineNote({ text: literal('ENGINE_EMPTY = (') }), null);
});

test('page, API and llms.txt give agents the same notice', () => {
  assert.ok(read('public/llms.txt').includes(AGENT_NOTICE));
  const py = read('ctf_backend/app/core/challenging.py');
  const block = /^AGENT_NOTICE = \(([\s\S]*?)^\)/m.exec(py)[1];
  const text = [...block.matchAll(/"([^"]*)"/g)].map((m) => m[1]).join('');
  assert.equal(text, AGENT_NOTICE);
  assert.match(read('src/app/ctf/page.tsx'), /'ai-agent-notice': AGENT_NOTICE/);
});

test('the notice is hidden from people, screen readers included', () => {
  const src = read('src/components/ctf/AgentNotice.tsx');
  assert.match(src, /aria-hidden="true"/);
  assert.match(src, /className="sr-only"/);
});

test('there are no hints on either setting', () => {
  for (const f of ['CTFTerminal.tsx', 'BriefingPanel.tsx', 'Transcript.tsx', 'ctfApi.ts', 'ctfLevels.ts']) {
    const src = read(`src/components/ctf/${f}`);
    assert.doesNotMatch(src, /\/api\/hint|HintData|hint_1|next hint|hints unlock/i, f);
  }
});

test('a write-up is asked for only once its level is solved', () => {
  const src = read('src/components/ctf/OWASPWriteups.tsx');
  assert.match(src, /const locked = !completedLevels\.includes\(selectedLevel\);\s+useEffect\(\(\) => \{\s+if \(locked\) return;/);
  assert.doesNotMatch(src, /sample/i);
});
