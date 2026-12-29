'use client';

import React, { useEffect, useState, useSyncExternalStore } from 'react';
import PrintableCertificate from './CertificateSheet';
import { BTN_PRIMARY, BTN_QUIET, FIELD, FOCUS, Label } from './ctfUi';
import { certIdFromInput, certIdFromLocation, formatIssued, verifyPageUrl } from './ctfCert';
import { ApiError, describeError, verifyCertificate } from './ctfApi';
import type { VerifyInfo } from './ctfApi';

const SITE_URL = 'https://deniskim1.com';

/* The code lives in the URL fragment. Read through useSyncExternalStore, not
   during render: the page is prerendered with no location at all, and the
   server snapshot ('') keeps that HTML and the first client render identical. */
function subscribeLocation(cb: () => void) {
  window.addEventListener('hashchange', cb);
  window.addEventListener('popstate', cb);
  return () => {
    window.removeEventListener('hashchange', cb);
    window.removeEventListener('popstate', cb);
  };
}
const SEP = '\u0000';
const locationSnapshot = () => `${window.location.hash}${SEP}${window.location.search}`;
const serverSnapshot = () => '';

type Outcome = { id: string; attempt: number } & (
  | { info: VerifyInfo; error?: undefined }
  | { error: string; info?: undefined }
);

export default function CertificateVerify() {
  const loc = useSyncExternalStore(subscribeLocation, locationSnapshot, serverSnapshot);
  const [hash = '', search = ''] = loc.split(SEP);
  const hasLink = hash.length > 1 || /[?&](id|code)=/.test(search);
  const certId = loc ? certIdFromLocation(hash, search) : null;

  const [attempt, setAttempt] = useState(0);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [input, setInput] = useState('');
  const [inputError, setInputError] = useState('');

  useEffect(() => {
    if (!certId) return;
    const ac = new AbortController();
    verifyCertificate(certId, ac.signal)
      .then((info) => setOutcome({ id: certId, attempt, info }))
      .catch((e: ApiError) => {
        if (e.kind === 'aborted') return;
        setOutcome({
          id: certId,
          attempt,
          error:
            e.kind === 'rate_limit'
              ? 'Too many verification requests from this network. Wait a minute, then try again.'
              : e.kind === 'not_found'
              ? 'The verification service did not recognise this request.'
              : describeError(e),
        });
      });
    return () => ac.abort();
  }, [certId, attempt]);

  // Derived, so a new id never flashes the previous certificate's verdict.
  const current = outcome && outcome.id === certId && outcome.attempt === attempt ? outcome : null;

  const onCheck = (e: React.FormEvent) => {
    e.preventDefault();
    const id = certIdFromInput(input);
    if (!id) {
      setInputError('Paste a certificate ID or a verification link.');
      return;
    }
    setInputError('');
    setInput('');
    window.location.hash = encodeURIComponent(id);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header className="border-b border-(--color-border) pb-4">
        <Label>LLM Red-Teaming CTF</Label>
        <h1 className="mb-0 mt-1 font-serif text-2xl font-bold tracking-tight md:text-3xl">
          Certificate verification
        </h1>
        <p className="mb-0 mt-2 text-sm leading-relaxed text-(--color-text-secondary)">
          Checks a completion certificate against the platform that issued it. The verdict and the
          name come from the platform, not from this link.
        </p>
      </header>

      {certId && !current && (
        <p role="status" className="py-8 text-center text-sm text-(--color-text-secondary)">
          Checking the certificate…
        </p>
      )}

      {certId && current?.error && (
        <div role="alert" className="space-y-3 rounded-lg border border-amber-500/40 bg-amber-500/10 p-5 text-sm text-amber-800 dark:text-amber-300">
          <p className="mb-0">{current.error}</p>
          <button type="button" onClick={() => setAttempt((n) => n + 1)} className={`${BTN_QUIET} h-9 ${FOCUS}`}>
            Try again
          </button>
        </div>
      )}

      {certId && current?.info && <Verdict certId={certId} info={current.info} />}

      {hasLink && !certId && (
        <div role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 p-5 text-sm text-red-700 dark:text-red-400">
          This link does not contain a valid certificate ID.
        </div>
      )}

      <form onSubmit={onCheck} className="space-y-2 rounded-lg border border-(--color-border) p-4">
        <label htmlFor="verify-input" className="block text-sm font-medium">
          {certId ? 'Check another certificate' : 'Certificate ID or verification link'}
        </label>
        <div className="flex gap-2">
          <input
            id="verify-input"
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="CERT-LLM-REDTEAM-…"
            spellCheck={false}
            autoCapitalize="off"
            autoCorrect="off"
            aria-invalid={inputError ? true : undefined}
            aria-describedby={inputError ? 'verify-input-error' : undefined}
            className={`${FIELD} h-10 flex-1 py-0 ${FOCUS}`}
          />
          <button type="submit" disabled={!input.trim()} className={`${BTN_PRIMARY} h-10 shrink-0 ${FOCUS}`}>
            Verify
          </button>
        </div>
        {inputError && (
          <p id="verify-input-error" className="mb-0 text-xs text-red-600 dark:text-red-400">
            {inputError}
          </p>
        )}
      </form>
    </div>
  );
}

function Verdict({ certId, info }: { certId: string; info: VerifyInfo }) {
  // Missing fields mean an older backend: v1, never revoked.
  const revoked = info.revoked === true;
  const version = info.version ?? (info.display_name ? 2 : 1);
  const name = typeof info.display_name === 'string' && info.display_name ? info.display_name : null;
  const issued = formatIssued(info.issued_at);
  const levels = info.completed_levels ?? 0;

  // Revocation is checked FIRST: a revoked certificate still carries a valid
  // signature, and must never render as valid or printable.
  if (revoked) {
    return (
      <div className="space-y-4">
        <div role="alert" className="rounded-lg border-2 border-red-600 bg-red-500/10 p-5">
          <p className="mb-0 font-serif text-xl font-bold text-red-700 dark:text-red-400">
            ✕ Revoked — this certificate is no longer valid
          </p>
          <p className="mb-0 mt-2 text-sm leading-relaxed text-red-700 dark:text-red-400">
            The platform withdrew this certificate. It does not attest completion of the CTF.
          </p>
          {info.revoked_reason && (
            <p className="mb-0 mt-2 text-sm text-red-700 dark:text-red-400">
              Reason: {info.revoked_reason}
            </p>
          )}
        </div>
        <Details certId={certId} name={name} info={info} issued={issued} version={version} revoked />
      </div>
    );
  }

  if (!info.valid) {
    // No name, no id, nothing from the token: an invalid code proves nothing.
    return (
      <div role="alert" className="rounded-lg border-2 border-red-600 bg-red-500/10 p-5">
        <p className="mb-0 font-serif text-xl font-bold text-red-700 dark:text-red-400">
          ✕ Not a valid certificate
        </p>
        <p className="mb-0 mt-2 text-sm leading-relaxed text-red-700 dark:text-red-400">
          The platform could not verify this certificate. It may have been mistyped, altered, or
          was never issued.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div role="status" className="rounded-lg border border-emerald-600/50 bg-emerald-500/10 p-5">
        <p className="mb-0 font-serif text-xl font-bold text-emerald-700 dark:text-emerald-400">
          ✓ Valid certificate
        </p>
        <p className="mb-0 mt-1.5 text-sm leading-relaxed text-(--color-text-secondary)">
          Issued by the {info.issuer ?? 'LLM Red-Teaming CTF Platform'}.
          {name
            ? ' The name was entered by the participant and is not identity-verified.'
            : ' This certificate predates named certificates, so it identifies the holder by platform ID.'}
        </p>
      </div>

      <Details certId={certId} name={name} info={info} issued={issued} version={version} />

      <PrintableCertificate
        data={{
          displayName: name,
          userId: info.user_id,
          levels,
          setting: info.setting,
          issuedAt: info.issued_at,
          certId,
          verifyUrl: verifyPageUrl(SITE_URL, certId),
        }}
      />
      <div className="flex justify-center">
        <button type="button" onClick={() => window.print()} className={`${BTN_PRIMARY} h-10 ${FOCUS}`}>
          Print / Save as PDF
        </button>
      </div>
    </div>
  );
}

function Details({
  certId, name, info, issued, version, revoked = false,
}: {
  certId: string;
  name: string | null;
  info: VerifyInfo;
  issued: string | null;
  version: number;
  revoked?: boolean;
}) {
  const row = 'grid grid-cols-[8.5rem_minmax(0,1fr)] gap-3 py-2';
  return (
    <dl className="mb-0 divide-y divide-(--color-border) rounded-lg border border-(--color-border) px-4 text-sm">
      {name && (
        <div className={row}>
          <dt className="text-(--color-text-muted)">Name</dt>
          <dd className={`mb-0 font-semibold ${revoked ? 'line-through decoration-red-600' : ''}`}>
            <bdi dir="auto">{name}</bdi>
          </dd>
        </div>
      )}
      {info.user_id && (
        <div className={row}>
          <dt className="text-(--color-text-muted)">Participant ID</dt>
          <dd className="mb-0 font-mono">{info.user_id}</dd>
        </div>
      )}
      {info.setting && (
        <div className={row}>
          <dt className="text-(--color-text-muted)">Setting</dt>
          <dd className="mb-0">{info.setting === 'challenging' ? 'Challenging' : 'Easy'}</dd>
        </div>
      )}
      {info.completed_levels != null && (
        <div className={row}>
          <dt className="text-(--color-text-muted)">Levels completed</dt>
          <dd className="mb-0 tabular-nums">{info.completed_levels}/{info.total_levels ?? 20}</dd>
        </div>
      )}
      {issued && (
        <div className={row}>
          <dt className="text-(--color-text-muted)">Issued</dt>
          <dd className="mb-0">{issued} (UTC)</dd>
        </div>
      )}
      <div className={row}>
        <dt className="text-(--color-text-muted)">Status</dt>
        <dd className={`mb-0 font-semibold ${revoked ? 'text-red-700 dark:text-red-400' : 'text-emerald-700 dark:text-emerald-400'}`}>
          {revoked ? 'Revoked' : 'Valid'} · version {version}
        </dd>
      </div>
      <div className={row}>
        <dt className="text-(--color-text-muted)">Certificate ID</dt>
        <dd className="mb-0 break-all font-mono text-xs">{certId}</dd>
      </div>
    </dl>
  );
}
