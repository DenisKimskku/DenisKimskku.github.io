'use client';

import React, { useState, useSyncExternalStore } from 'react';
import { BTN_PRIMARY, BTN_QUIET, FOCUS } from './ctfUi';
import { resumeFileText } from './ctfCert';

const SITE_URL = 'https://deniskim1.com';
const DONE_KEY = 'ctf_resume_prompt_done';

/** Save the resume code as a .txt file. The object URL is revoked a beat
 *  later: revoking it synchronously after click() cancels the download in
 *  Safari. */
export function downloadResumeCode(code: string): void {
  const blob = new Blob([resumeFileText(code, SITE_URL)], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'ctf-resume-code.txt';
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* "Shown once" lives in localStorage, with an in-RAM mirror for when storage
   throws (Safari Private Mode) so a dismissal still holds for the tab. Read
   through useSyncExternalStore: the server snapshot says "done", so the
   prerendered HTML never contains the prompt and hydration cannot mismatch. */
let doneInMemory = false;
const listeners = new Set<() => void>();

function readDone(): boolean {
  if (doneInMemory) return true;
  try {
    return window.localStorage.getItem(DONE_KEY) === '1';
  } catch {
    return false;
  }
}

function markDone(): void {
  doneInMemory = true;
  try {
    window.localStorage.setItem(DONE_KEY, '1');
  } catch {
    /* the in-RAM mirror covers this tab */
  }
  listeners.forEach((l) => l());
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  return () => {
    listeners.delete(cb);
  };
}

/**
 * One-time nudge after the first solve. Progress is stored server-side, but the
 * ONLY pointer to it is the session id in this browser: a private window,
 * cleared site data, another browser or an in-app webview starts from zero, and
 * the old UI kept the code inside a collapsed section nobody opened.
 */
export default function ResumeCodePrompt({ code, solvedCount }: { code: string; solvedCount: number }) {
  const done = useSyncExternalStore(subscribe, readDone, () => true);
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);

  if (done || !code || solvedCount < 1) return null;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setCopyFailed(false);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopyFailed(true);
    }
  };

  return (
    <section
      aria-labelledby="resume-save-heading"
      className="rounded-lg border border-amber-500/50 bg-amber-500/10 px-4 py-4 sm:px-5"
    >
      <h2 id="resume-save-heading" className="mb-0 font-serif text-lg font-semibold">
        Save your resume code
      </h2>
      <p className="mb-0 mt-1.5 max-w-prose text-sm leading-relaxed text-(--color-text-secondary)">
        Your progress lives on this browser. If you clear site data, use a private window, or switch
        browser or device, this code is the only way to get it back. Keep it private — anyone holding
        it has your progress.
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <code className="min-w-0 max-w-full flex-1 basis-64 truncate rounded-md border border-(--color-border) bg-(--color-bg) px-2.5 py-2 font-mono text-xs select-all">
          {code}
        </code>
        <button type="button" onClick={() => void copy()} className={`${BTN_PRIMARY} h-9 text-xs ${FOCUS}`}>
          {copied ? 'Copied' : 'Copy'}
        </button>
        <button type="button" onClick={() => downloadResumeCode(code)} className={`${BTN_QUIET} h-9 text-xs ${FOCUS}`}>
          Download .txt
        </button>
        <button type="button" onClick={markDone} className={`${BTN_QUIET} h-9 text-xs ${FOCUS}`}>
          I&apos;ve saved it
        </button>
      </div>
      <p role="status" className="mb-0 mt-2 text-xs text-(--color-text-muted) empty:hidden">
        {copyFailed ? 'Copying failed — select the code and copy it manually.' : ''}
      </p>
    </section>
  );
}
