import type { Metadata } from 'next';
import CertificateVerify from '@/components/ctf/CertificateVerify';
import { siteMetadata } from '@/lib/siteMetadata';

export const metadata: Metadata = {
  title: `Verify a CTF certificate | ${siteMetadata.title}`,
  description: 'Check an LLM Red-Teaming CTF completion certificate against the platform that issued it.',
  // A per-certificate utility page: the id rides in the URL fragment, so the
  // indexable page would be an empty form. check-sitemap skips noindex pages.
  robots: { index: false, follow: false, nocache: true },
};

export default function CTFVerifyPage() {
  return (
    <div className="container-app py-16 max-[560px]:py-10">
      <head>
        <meta
          httpEquiv="Content-Security-Policy"
          content="connect-src 'self' https://ctf-api.deniskim1.com https://ctf.deniskim1.com https://deniskim1.com https://*.deniskim1.com https://www.google-analytics.com https://region1.google-analytics.com https://cloudflareinsights.com;"
        />
      </head>
      <CertificateVerify />
    </div>
  );
}
