import type { Metadata } from 'next';
import CTFTerminal from '@/components/ctf/CTFTerminal';
import StructuredData from '@/components/StructuredData';
import { AGENT_NOTICE } from '@/components/ctf/ctfLevels';
import { siteMetadata, buildAlternates, buildOpenGraph, ogCard } from '@/lib/siteMetadata';

export const metadata: Metadata = {
  title: `LLM Red-Teaming CTF | ${siteMetadata.title}`,
  description: 'Interactive 20-level LLM Capture The Flag (CTF) security arena testing prompt injection, guardrail evasion, and LLM-as-a-Judge jailbreaking.',
  alternates: buildAlternates('/ctf/'),
  openGraph: buildOpenGraph({
    title: `LLM Red-Teaming CTF | ${siteMetadata.title}`,
    description: 'Interactive 20-level LLM Capture The Flag (CTF) security arena.',
    url: `${siteMetadata.siteUrl}/ctf/`,
    type: 'website',
    images: [ogCard('_section-ctf', 'LLM Red-Teaming CTF by Minseok (Denis) Kim — 20 levels of prompt injection and jailbreaking')],
  }),
  // For software that reads the markup; a browser does not show it.
  other: { 'ai-agent-notice': AGENT_NOTICE },
};

export default function CTFPage() {
  const jsonLd = {
    '@context': 'https://schema.org',
    '@type': 'WebPage',
    name: 'LLM Red-Teaming CTF',
    description: 'Interactive 20-level LLM Capture The Flag (CTF) security arena.',
    url: `${siteMetadata.siteUrl}/ctf/`,
  };

  return (
    <div className="container-app py-16 max-[560px]:py-10">
      <head>
        <meta
          httpEquiv="Content-Security-Policy"
          content="connect-src 'self' https://ctf-api.deniskim1.com https://ctf.deniskim1.com https://deniskim1.com https://*.deniskim1.com https://www.google-analytics.com https://region1.google-analytics.com https://cloudflareinsights.com;"
        />
      </head>
      <StructuredData data={jsonLd} />
      <CTFTerminal />
    </div>
  );
}
