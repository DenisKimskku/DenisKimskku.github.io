'use client';

import React, { useEffect, useId, useState } from 'react';
import PrintableCertificate from './CertificateSheet';
import { BTN_PRIMARY, BTN_QUIET, FIELD, FOCUS, Label } from './ctfUi';
import {
  NAME_MAX, nameLength, namedCertIsPrintable, previewDisplayName, revokedFromDetail, verifyPageUrl,
} from './ctfCert';
import {
  ApiError, claimCertificate, describeError, fetchCertificate,
} from './ctfApi';
import type { CertInfo, NamedCert } from './ctfApi';

const SITE_URL = 'https://deniskim1.com';

type State = 'loading' | 'locked' | 'revoked' | 'ready' | 'error';

/** Always the human verify page, built from the id -- never the server's
 *  verify_url, which may be the JSON API link. The tab and the public page must
 *  print the same "Verify at" line for the same certificate. */
function shareUrl(certId: string): string {
  return verifyPageUrl(SITE_URL, certId);
}

function useCopy(): [string | null, (key: string, text: string) => void] {
  const [copied, setCopied] = useState<string | null>(null);
  const copy = (key: string, text: string) => {
    // Inside a promise so a missing clipboard API (insecure context, old
    // webview) rejects instead of throwing out of the click handler.
    void Promise.resolve()
      .then(() => navigator.clipboard.writeText(text))
      .then(() => {
        setCopied(key);
        window.setTimeout(() => setCopied(null), 2000);
      })
      .catch(() => setCopied(null));
  };
  return [copied, copy];
}

export default function CTFCertificate({ completedCount }: { completedCount: number }) {
  const [cert, setCert] = useState<CertInfo | null>(null);
  const [state, setState] = useState<State>('loading');
  const [errMsg, setErrMsg] = useState('');
  const [revokedReason, setRevokedReason] = useState<string | null>(null);
  // Set by a successful claim, so the sheet appears without a refetch.
  const [claimed, setClaimed] = useState<NamedCert | null>(null);
  // The signed name when it differs from what was typed.
  const [claimNote, setClaimNote] = useState<string | null>(null);
  // The claim endpoint 404'd: an older backend. The form hides itself.
  const [claimUnsupported, setClaimUnsupported] = useState(false);
  const [copied, copy] = useCopy();

  // Don't even ask until the server-side count says the run is complete; the
  // 403 body carries the real progress, which used to be discarded and
  // rendered as "0/20 Solved" to someone sitting at 19/20. Derived at render
  // time rather than via an effect, since it needs no async work of its own.
  const locked = completedCount < 20;

  useEffect(() => {
    if (locked) return;
    const ac = new AbortController();

    fetchCertificate(ac.signal)
      .then((json) => {
        setCert(json);
        setState('ready');
      })
      .catch((e: ApiError) => {
        if (e.kind === 'aborted') return;
        if (e.kind === 'forbidden') {
          // Both the 20/20 lock and a revoked holder are 403s; only the
          // detail tells them apart.
          const revoked = revokedFromDetail(e.message);
          setRevokedReason(revoked?.reason ?? null);
          setState(revoked ? 'revoked' : 'locked');
          return;
        }
        setErrMsg(describeError(e));
        setState('error');
      });

    return () => ac.abort();
  }, [locked]);

  const named = claimed ?? cert?.named_cert ?? null;
  // named_cert ABSENT means the backend predates named certificates; null
  // means it supports them and this session has not chosen a name yet.
  const canClaim = !!cert && 'named_cert' in cert && !named && !claimUnsupported;

  return (
    <div className="space-y-6 max-w-3xl mx-auto">
      <header className="border-b border-(--color-border) pb-4 text-center">
        <h2 className="font-serif text-2xl font-bold">Completion Certificate</h2>
        <p className="text-sm text-(--color-text-secondary) mt-2">
          A signed certificate anyone can check from its link alone — it does not depend on this
          browser or your session.
        </p>
      </header>

      {!locked && state === 'loading' && (
        <p role="status" className="text-center text-sm text-(--color-text-secondary) py-10">
          Checking your progress…
        </p>
      )}

      {!locked && state === 'error' && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-6 text-center text-sm text-red-600 dark:text-red-400">
          {errMsg}
        </div>
      )}

      {(locked || state === 'locked') && (
        <div className="bg-(--color-bg-secondary) border border-(--color-border) rounded-lg p-8 text-center space-y-3">
          <h3 className="font-serif text-lg font-semibold">Certificate locked</h3>
          <p className="text-sm text-(--color-text-secondary)">
            Complete all 20 levels to claim a signed completion certificate.
          </p>
          <p className="text-sm font-semibold text-(--color-accent) tabular-nums">
            {completedCount}/20 solved
          </p>
        </div>
      )}

      {!locked && state === 'revoked' && <RevokedNotice reason={revokedReason} />}

      {!locked && state === 'ready' && cert && named && (
        <NamedView cert={named} notice={claimNote} copied={copied} onCopy={copy} />
      )}

      {!locked && state === 'ready' && cert && !named && canClaim && (
        <>
          <ClaimForm
            onClaimed={(nc, typed) => {
              // The server may normalise differently from the preview, or hand
              // back a certificate claimed earlier from another tab. Either
              // way, say which name was signed.
              setClaimNote(nc.display_name !== typed ? nc.display_name : null);
              setClaimed(nc);
            }}
            onUnsupported={() => setClaimUnsupported(true)}
          />
          <details className="rounded-lg border border-(--color-border) p-4">
            <summary className={`cursor-pointer rounded-md text-sm text-(--color-text-secondary) hover:text-(--color-text) ${FOCUS}`}>
              Use the unnamed certificate instead
            </summary>
            <div className="mt-4">
              <UnnamedView cert={cert} copied={copied} onCopy={copy} />
            </div>
          </details>
        </>
      )}

      {!locked && state === 'ready' && cert && !named && !canClaim && (
        <UnnamedView cert={cert} copied={copied} onCopy={copy} />
      )}
    </div>
  );
}

/* ── Choosing the name ───────────────────────────────────────────────────── */

function ClaimForm({
  onClaimed,
  onUnsupported,
}: {
  onClaimed: (nc: NamedCert, typed: string) => void;
  onUnsupported: () => void;
}) {
  const [raw, setRaw] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const ids = useId();

  // Preview only. The server normalises again and is the authority; its 422
  // reason is shown verbatim.
  const preview = previewDisplayName(raw);
  const typed = raw.trim() !== '';

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy || preview.error || !confirmed) return;
    setBusy(true);
    setError('');
    try {
      const nc = await claimCertificate(preview.name);
      onClaimed(nc, preview.name);
    } catch (err) {
      const ae = err as ApiError;
      if (ae.status === 404 || ae.status === 405) {
        onUnsupported();
        return;
      }
      if (ae.kind === 'rate_limit') {
        // describeError's rate-limit copy is about chat prompts.
        setError('Too many attempts. Wait a minute, then try again.');
      } else if (ae.status === 422) {
        setError(
          /^HTTP \d+$/.test(ae.message)
            ? "The server did not accept that name. Use letters, digits, spaces and - . ' only."
            : ae.message,
        );
      } else {
        setError(describeError(ae));
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <form
      onSubmit={submit}
      className="rounded-lg border border-(--color-accent) bg-(--color-bg-secondary) p-6 space-y-4"
      aria-labelledby={`${ids}-h`}
    >
      <div className="space-y-1.5">
        <h3 id={`${ids}-h`} className="mb-0 font-serif text-lg font-semibold">
          Put your name on the certificate
        </h3>
        <p className="mb-0 text-sm leading-relaxed text-(--color-text-secondary)">
          You completed all 20 levels. Choose the name to print on your certificate. It is signed
          into the certificate,{' '}
          <strong className="font-semibold text-(--color-text)">
            so it can be chosen only once and cannot be changed afterwards
          </strong>
          .
        </p>
        <p className="mb-0 text-xs leading-5 text-(--color-text-muted)">
          Anyone with the verification link will see this name. It is shown as entered and is not
          identity-checked. Letters (any script, including Hangul), digits, spaces and{' '}
          <code className="font-mono">- . &apos;</code> are allowed, up to {NAME_MAX} characters.
        </p>
      </div>

      <div className="space-y-1.5">
        <label htmlFor={`${ids}-name`} className="block text-sm font-medium">
          Name on the certificate
        </label>
        <input
          id={`${ids}-name`}
          type="text"
          value={raw}
          onChange={(e) => {
            setRaw(e.target.value);
            setError('');
          }}
          autoComplete="name"
          // Room for whitespace the server collapses; the 40 limit is checked
          // on the normalised text, in code points.
          maxLength={120}
          aria-describedby={`${ids}-preview`}
          aria-invalid={typed && !!preview.error ? true : undefined}
          className={`${FIELD} h-10 py-0 font-sans ${FOCUS}`}
        />
        <p id={`${ids}-preview`} className="mb-0 flex items-baseline justify-between gap-3 text-xs leading-5">
          {typed && preview.error ? (
            <span className="text-red-600 dark:text-red-400">{preview.error}</span>
          ) : (
            <span className="min-w-0 text-(--color-text-muted)">
              {preview.name ? (
                <>
                  Will print as: <bdi dir="auto" className="font-semibold text-(--color-text)">{preview.name}</bdi>
                </>
              ) : (
                'Spaces are tidied and the text is normalised before signing.'
              )}
            </span>
          )}
          <span className="shrink-0 tabular-nums text-(--color-text-muted)">
            {nameLength(preview.name)}/{NAME_MAX}
          </span>
        </p>
      </div>

      <label className="flex items-start gap-2.5 text-sm leading-snug">
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(e) => setConfirmed(e.target.checked)}
          className={`mt-0.5 h-4 w-4 shrink-0 accent-(--color-accent) ${FOCUS}`}
        />
        <span>I understand this name is final and cannot be changed later.</span>
      </label>

      <div role="alert" className="empty:hidden">
        {error && (
          <p className="mb-0 rounded-md border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
      </div>

      <button
        type="submit"
        disabled={busy || !typed || !!preview.error || !confirmed}
        className={`${BTN_PRIMARY} h-10 ${FOCUS}`}
      >
        {busy ? 'Issuing…' : 'Issue my certificate'}
      </button>
    </form>
  );
}

/* ── Revoked ─────────────────────────────────────────────────────────────── */

/** Same wording as the public verify page's verdict. */
function RevokedNotice({ reason }: { reason: string | null }) {
  return (
    <div role="alert" className="rounded-lg border-2 border-red-600 bg-red-500/10 p-5">
      <p className="mb-0 font-serif text-xl font-bold text-red-700 dark:text-red-400">
        ✕ Revoked — this certificate is no longer valid
      </p>
      <p className="mb-0 mt-2 text-sm leading-relaxed text-red-700 dark:text-red-400">
        The platform withdrew this certificate. It does not attest completion of the CTF.
      </p>
      {reason && (
        <p className="mb-0 mt-2 text-sm text-red-700 dark:text-red-400">Reason: {reason}</p>
      )}
    </div>
  );
}

/* ── The named (v2) certificate ──────────────────────────────────────────── */

function NamedView({
  cert,
  notice,
  copied,
  onCopy,
}: {
  cert: NamedCert;
  notice: string | null;
  copied: string | null;
  onCopy: (key: string, text: string) => void;
}) {
  const url = shareUrl(cert.cert_id);
  // A revoked certificate keeps a valid signature: never mount the sheet or
  // the Print button for it, or the print CSS turns it into a clean A4 copy.
  if (!namedCertIsPrintable(cert)) {
    return (
      <div className="space-y-5">
        <RevokedNotice reason={cert.revoked_reason ?? null} />
        <p className="mb-0 text-center">
          <a
            href={`/ctf/verify/#${encodeURIComponent(cert.cert_id)}`}
            target="_blank"
            rel="noopener"
            className={`${BTN_QUIET} h-10 no-underline ${FOCUS}`}
          >
            Open public verification page
          </a>
        </p>
      </div>
    );
  }
  return (
    <div className="space-y-5">
      {notice !== null && (
        <p role="status" className="mb-0 rounded-md border border-amber-600/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-700 dark:text-amber-400">
          Your certificate was issued as <bdi dir="auto">{notice}</bdi>. A name is chosen once and
          cannot be changed.
        </p>
      )}
      <PrintableCertificate
        data={{
          displayName: cert.display_name,
          userId: null,
          levels: cert.levels ?? 20,
          issuedAt: cert.issued_at,
          certId: cert.cert_id,
          verifyUrl: url,
        }}
      />

      <div className="flex flex-wrap items-center justify-center gap-2">
        <button type="button" onClick={() => window.print()} className={`${BTN_PRIMARY} h-10 ${FOCUS}`}>
          Print / Save as PDF
        </button>
        <button type="button" onClick={() => onCopy('named', url)} className={`${BTN_QUIET} h-10 ${FOCUS}`}>
          {copied === 'named' ? 'Verification link copied' : 'Copy verification link'}
        </button>
        {/* A plain new-tab link, not next/link: a full load is what a
            recipient of the link gets, and the arena tab stays open. */}
        <a
          href={`/ctf/verify/#${encodeURIComponent(cert.cert_id)}`}
          target="_blank"
          rel="noopener"
          className={`${BTN_QUIET} h-10 no-underline ${FOCUS}`}
        >
          Open public verification page
        </a>
      </div>
      <p className="mb-0 text-center text-xs leading-5 text-(--color-text-muted)">
        The verification link and any printout or PDF stay valid without this browser. For a
        landscape page, pick Landscape in the print dialog if your browser does not do it for you.
      </p>
    </div>
  );
}

/* ── The unnamed (v1) certificate: today's card, kept for older backends ── */

function UnnamedView({
  cert,
  copied,
  onCopy,
}: {
  cert: CertInfo;
  copied: string | null;
  onCopy: (key: string, text: string) => void;
}) {
  return (
    <div className="bg-(--color-bg-secondary) border border-(--color-border) rounded-lg p-8 space-y-6 text-center">
      <div className="space-y-2">
        <h3 className="font-serif text-xl font-bold">Certificate of Adversarial Mastery</h3>
        <p className="text-sm text-(--color-text-secondary)">
          Participant{' '}
          <span className="font-mono font-semibold text-(--color-accent)">{cert.user_id}</span>{' '}
          completed all 20 levels of the LLM Red-Teaming CTF.
        </p>
      </div>

      <div className="bg-(--color-bg) border border-(--color-border) rounded-md p-4 space-y-1.5">
        <Label>Signed certificate code</Label>
        <code className="block font-mono text-xs text-(--color-accent) select-all break-all">
          {cert.certificate_code}
        </code>
      </div>

      <div className="flex flex-wrap items-center justify-center gap-2">
        {/* The human verify page, which renders v1 codes too: the backend's
            verification_url is a raw JSON endpoint. */}
        <button
          type="button"
          onClick={() => onCopy('v1', shareUrl(cert.certificate_code))}
          className={`${BTN_PRIMARY} h-10 ${FOCUS}`}
        >
          {copied === 'v1' ? 'Verification link copied' : 'Copy verification link'}
        </button>
        <a
          href={`/ctf/verify/#${encodeURIComponent(cert.certificate_code)}`}
          target="_blank"
          rel="noopener"
          className={`${BTN_QUIET} h-10 no-underline ${FOCUS}`}
        >
          Open printable certificate
        </a>
      </div>
    </div>
  );
}
