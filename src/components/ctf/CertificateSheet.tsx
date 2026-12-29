'use client';

import React, { useSyncExternalStore } from 'react';
import { createPortal } from 'react-dom';
import { certScope, formatIssued, nameFontCqw } from './ctfCert';

export interface SheetData {
  /** From the server's response only, never decoded from the token. Null for
   *  a v1 certificate, which identifies the holder by platform id. */
  displayName: string | null;
  userId: string | null;
  levels: number;
  /** Absent or null means Easy. */
  setting?: string | null;
  issuedAt: unknown;
  certId: string;
  verifyUrl: string;
}

/* Sizes are in cqw (percent of the sheet's width), so one layout serves a
   16px-gutter phone, the desktop preview and a 297mm page alike. Colours are
   literal, not var(--color-*): dark mode redefines those, and a certificate
   must print black on white whatever theme the page is in.

   Print isolation: the sheet is portalled to <body>, and while it is mounted
   every OTHER child of <body> is display:none in print -- the site header,
   footer and the arena itself -- without depending on how the page above it
   is built. The landscape @page is scoped the same way: this <style> exists
   only while a certificate is on screen and comes after globals.css, so it
   overrides the CV's portrait A4 rule here and nowhere else. A browser that
   ignores @page size still fits it: the sheet is width:100% with a fixed
   aspect ratio, so it shrinks onto a portrait page. */
const CSS = `
.ctf-cert-frame{container-type:inline-size;width:100%}
.ctf-cert-sheet{box-sizing:border-box;width:100%;aspect-ratio:297/210;display:flex;padding:2.2cqw;
  background:#fff;color:#111;font-family:var(--font-inter,system-ui),system-ui,sans-serif;
  -webkit-print-color-adjust:exact;print-color-adjust:exact}
.ctf-cert-inner{flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;text-align:center;
  border:0.55cqw double #1a1a1a;padding:3cqw 5cqw 2.2cqw}
.ctf-cert-body{flex:1;width:100%;display:flex;flex-direction:column;align-items:center;justify-content:center}
.ctf-cert-eyebrow{margin:0;font-size:max(1.3cqw,9px);font-weight:600;letter-spacing:.3em;text-transform:uppercase;color:#444}
.ctf-cert-title{margin:1cqw 0 0;font-family:var(--font-lora,Georgia),Georgia,serif;font-size:4.2cqw;font-weight:700;line-height:1.1;color:#111}
.ctf-cert-rule{width:12cqw;border-top:0.15cqw solid #111;margin:1.6cqw auto}
.ctf-cert-lead{margin:0;font-family:var(--font-lora,Georgia),Georgia,serif;font-style:italic;font-size:max(1.7cqw,11px);color:#333}
.ctf-cert-name{margin:1.2cqw 0 0;max-width:100%;padding:0 2cqw .7cqw;border-bottom:0.12cqw solid #111;
  font-family:var(--font-lora,Georgia),Georgia,"Noto Serif KR","AppleMyungjo","Batang",serif;font-weight:700;line-height:1.2;
  overflow-wrap:anywhere;color:#111}
.ctf-cert-pid{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-weight:600}
.ctf-cert-text{margin:1.6cqw 0 0;max-width:64cqw;font-size:max(1.75cqw,11px);line-height:1.45;color:#222}
.ctf-cert-issued{margin:1.1cqw 0 0;font-size:max(1.5cqw,10px);font-weight:600;color:#222}
.ctf-cert-meta{margin:1.6cqw 0 0;padding-top:1.4cqw;width:100%;display:grid;grid-template-columns:1fr 1.4fr;gap:2.4cqw;
  border-top:0.08cqw solid #999;text-align:left;font-size:max(0.95cqw,8px);line-height:1.35;color:#333}
.ctf-cert-meta dt{margin:0;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:#555}
.ctf-cert-meta dd{margin:.3cqw 0 0;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;word-break:break-all;color:#111}
.ctf-cert-foot{margin:1cqw 0 0;width:100%;display:flex;justify-content:space-between;gap:2cqw;text-align:left;
  font-size:max(0.9cqw,8px);line-height:1.35;color:#555}
.ctf-cert-print-root{display:none}
/* A phone is too narrow for the fixed ratio once the small print is held at a
   legible 8px: let the sheet grow and stack the footer instead of overflowing
   its frame. Never reached in print, where the sheet is a page wide. */
@container (max-width:640px){
  .ctf-cert-sheet{aspect-ratio:auto}
  .ctf-cert-inner{padding:5cqw 4cqw 4cqw}
  .ctf-cert-meta{grid-template-columns:1fr;gap:1.6cqw}
  .ctf-cert-foot{flex-direction:column}
}
@media print{
  @page{size:A4 landscape;margin:0}
  html,body{background:#fff!important;margin:0!important;padding:0!important}
  body>*:not(.ctf-cert-print-root){display:none!important}
  .ctf-cert-print-root{display:block!important}
  /* 99%, not 100%: a sheet exactly one page tall can round onto a second,
     blank page. */
  .ctf-cert-print-root .ctf-cert-frame{width:99%;margin:0 auto}
  .ctf-cert-sheet{break-inside:avoid;page-break-inside:avoid}
}
`;

const noopSubscribe = () => () => {};

function Sheet({ data }: { data: SheetData }) {
  const issued = formatIssued(data.issuedAt);
  const named = data.displayName !== null;
  return (
    <div className="ctf-cert-frame">
      <article className="ctf-cert-sheet" aria-label="Certificate of Completion">
        <div className="ctf-cert-inner">
          <div className="ctf-cert-body">
            <p className="ctf-cert-eyebrow">
              LLM Red-Teaming CTF{data.setting === 'challenging' ? ' · Challenging' : ''}
            </p>
            <h2 className="ctf-cert-title">Certificate of Completion</h2>
            <div className="ctf-cert-rule" aria-hidden="true" />
            <p className="ctf-cert-lead">This certifies that</p>
            {named ? (
              <p className="ctf-cert-name" style={{ fontSize: `${nameFontCqw(data.displayName ?? '')}cqw` }}>
                {/* <bdi>: an Arabic or Hebrew name must not reorder the sentence
                    around it. React text only -- never innerHTML. */}
                <bdi dir="auto">{data.displayName}</bdi>
              </p>
            ) : (
              <p className="ctf-cert-name" style={{ fontSize: '3.4cqw' }}>
                participant <span className="ctf-cert-pid">{data.userId ?? 'unknown'}</span>
              </p>
            )}
            {/* "as recorded by the platform", and "Issued", never "Completed on":
                the server stores when the certificate was claimed, not when the
                last level fell, and a recorded completion is what it attests. */}
            <p className="ctf-cert-text">
              completed {certScope(data.levels, data.setting)} of the LLM Red-Teaming CTF, as
              recorded by the platform.
            </p>
            {issued && <p className="ctf-cert-issued">Issued {issued}</p>}
          </div>

          <dl className="ctf-cert-meta">
            <div>
              <dt>Certificate ID</dt>
              <dd>{data.certId}</dd>
            </div>
            <div>
              <dt>Verify at</dt>
              <dd>{data.verifyUrl}</dd>
            </div>
          </dl>
          <p className="ctf-cert-foot">
            <span>
              {named
                ? 'The name was entered by the participant and is not identity-verified.'
                : 'Issued before named certificates; the holder is identified by platform ID.'}
            </span>
            <span>LLM Red-Teaming CTF Platform · deniskim1.com</span>
          </p>
        </div>
      </article>
    </div>
  );
}

/**
 * The certificate as shown on screen, plus the copy that prints. The caller
 * owns the "Print / Save as PDF" button (window.print()); everything else on
 * the page is hidden from print while this is mounted.
 */
export default function PrintableCertificate({ data }: { data: SheetData }) {
  // The portal target only exists in the browser; the server snapshot keeps the
  // prerendered HTML and the first client render identical.
  const isClient = useSyncExternalStore(noopSubscribe, () => true, () => false);
  return (
    <>
      <style>{CSS}</style>
      <Sheet data={data} />
      {isClient &&
        createPortal(
          // aria-hidden: display:none on screen anyway; this is the print copy.
          <div className="ctf-cert-print-root" aria-hidden="true">
            <Sheet data={data} />
          </div>,
          document.body,
        )}
    </>
  );
}
