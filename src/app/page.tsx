import fs from 'node:fs';
import path from 'node:path';
import type { Metadata } from 'next';
import Link from 'next/link';
import StructuredData from '@/components/StructuredData';
import { getRecentHandwrittenArticles } from '@/lib/articles';
import { siteMetadata, buildAlternates, buildOpenGraph } from '@/lib/siteMetadata';

export const metadata: Metadata = {
  description: siteMetadata.description,
  alternates: buildAlternates('/'),
  openGraph: buildOpenGraph({
    title: siteMetadata.title,
    description: siteMetadata.description,
    url: siteMetadata.siteUrl,
    type: 'website',
    images: [siteMetadata.ogImage],
  }),
};

interface Highlight {
  when: string;
  text: string;
  href: string | null;
}

interface Award {
  title: string;
  date: string;
}

function readData<T>(fileName: string): T {
  const filePath = path.join(process.cwd(), 'src', 'data', fileName);
  return JSON.parse(fs.readFileSync(filePath, 'utf8')) as T;
}

const COUNT_WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine'];

const accentLinkClass =
  'text-(--color-accent) hover:underline decoration-[color-mix(in_srgb,var(--color-accent)_30%,transparent)] underline-offset-2';

export default function Home() {
  const highlights = readData<Highlight[]>('highlights.json');
  const awards = readData<Award[]>('awards.json');
  // The interests paragraph states how many CVEs are credited; count them from
  // the same file the CV lists them from, so the sentence cannot go stale.
  const cveCount = readData<unknown[]>('cves.json').length;
  // Newest hand-written work and news issues get a direct anchor from the
  // strongest page on the site (same exclusions as /writing/ and /news/).
  const recentWriting = getRecentHandwrittenArticles(6)
    .filter((a) => a.type !== 'Paper Review')
    .slice(0, 3);

  const jsonLd = {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'WebSite',
        '@id': `${siteMetadata.siteUrl}#website`,
        url: siteMetadata.siteUrl,
        name: siteMetadata.siteName,
        description: siteMetadata.description,
        inLanguage: 'en-US',
        publisher: {
          '@id': `${siteMetadata.siteUrl}#person`,
        },
      },
      {
        '@type': 'Person',
        '@id': `${siteMetadata.siteUrl}#person`,
        name: siteMetadata.authorName,
        alternateName: ['김민석', 'Kim Minseok'],
        url: siteMetadata.siteUrl,
        sameAs: siteMetadata.profiles,
        jobTitle: 'Ph.D. Student & AI Security Researcher',
        knowsAbout: [
          'AI security',
          'RAG security',
          'AI agent security',
          'LLM safety',
          'AI alignment',
          'Interpretability',
          'Adversarial machine learning',
          'Data poisoning',
          'Binary analysis',
          'Vulnerability research',
        ],
        affiliation: {
          '@type': 'CollegeOrUniversity',
          name: 'Sungkyunkwan University',
        },
        alumniOf: {
          '@type': 'CollegeOrUniversity',
          name: 'Sungkyunkwan University',
        },
        // Title already carries parentheses ("… (APC’26)"), so join with a comma.
        award: awards.map((award) => `${award.title}, ${award.date}`),
      },
    ],
  };

  return (
    <div className="container-custom py-24 max-[560px]:py-16 max-[560px]:px-5">
      <StructuredData data={jsonLd} />
      <section id="about">
        <h1 className="sr-only">
          Minseok (Denis) Kim <span lang="ko">(김민석)</span>
        </h1>
        <p className="font-serif text-[26px] font-medium tracking-tight leading-[1.45] text-(--color-text) max-w-[620px] mb-[28px]">
          I am a researcher bridging computer security and machine learning — enhancing the
          safety, security, and alignment of advanced AI systems.
        </p>
        <div aria-hidden="true" className="w-10 h-px bg-(--color-text) mb-[28px]" />
        <div className="space-y-6 text-(--color-text) leading-[1.7]">
          <p>
            I am a Ph.D. student at Sungkyunkwan University, advised by{' '}
            <a
              href="https://kevinkoo001.github.io/"
              className={accentLinkClass}
              target="_blank"
              rel="noopener noreferrer"
            >
              Hyungjoon (Kevin) Koo
            </a>
            . I hold a B.A. and M.S. in software from the same institution.
          </p>
          <p>
            My research interests include the security of LLM systems that retrieve and act (RAG,
            tool-using agents, and multi-agent communication), data poisoning and backdoors in
            fine-tuned models, and the alignment and interpretability of language models. I also
            work on machine learning for binary analysis and reverse engineering, and I look for
            vulnerabilities in real-world software, with {COUNT_WORDS[cveCount] ?? cveCount}{' '}
            {cveCount === 1 ? 'CVE' : 'CVEs'} credited so far.
          </p>
          <p>
            A complete list of my{' '}
            <Link href="/papers/" className={accentLinkClass}>
              publications
            </Link>{' '}
            is online, along with some of my{' '}
            <Link href="/code/" className={accentLinkClass}>
              code
            </Link>
            , and some extra{' '}
            <Link href="/writing/" className={accentLinkClass}>
              writings
            </Link>
            . My{' '}
            <Link href="/resume/" className={accentLinkClass}>
              résumé
            </Link>{' '}
            is online as well.
          </p>
        </div>
      </section>

      <section aria-labelledby="highlights-heading" className="mt-16">
        <h2
          id="highlights-heading"
          className="text-xs font-medium text-(--color-text-muted) uppercase tracking-wider mb-3"
        >
          Recent highlights
        </h2>
        <ul className="list-none">
          {highlights.map((highlight, index) => (
            <li
              key={`${highlight.when}-${index}`}
              className="grid grid-cols-[88px_1fr] gap-3 max-[560px]:grid-cols-1 py-3 -mx-4 px-4 rounded-lg hover:bg-(--color-bg-secondary) transition-colors"
            >
              <span className="text-[13px] text-(--color-text-muted) tabular-nums">
                {highlight.when}
              </span>
              <span className="text-(--color-text) leading-[1.6]">
                {highlight.href === null ? (
                  highlight.text
                ) : highlight.href.startsWith('/') ? (
                  <Link href={highlight.href} className={accentLinkClass}>
                    {highlight.text}
                  </Link>
                ) : (
                  <a
                    href={highlight.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={accentLinkClass}
                  >
                    {highlight.text}
                  </a>
                )}
              </span>
            </li>
          ))}
        </ul>
      </section>

      {recentWriting.length > 0 && (
        <section aria-labelledby="recent-writing-heading" className="mt-16">
          <h2
            id="recent-writing-heading"
            className="text-xs font-medium text-(--color-text-muted) uppercase tracking-wider mb-3"
          >
            Recent writing
          </h2>
          <ul className="list-none">
            {recentWriting.map((article) => (
              <li
                key={article.slug}
                className="grid grid-cols-[88px_1fr] gap-3 max-[560px]:grid-cols-1 py-3 -mx-4 px-4 rounded-lg hover:bg-(--color-bg-secondary) transition-colors"
              >
                <time dateTime={article.date} className="text-[13px] text-(--color-text-muted) tabular-nums">
                  {article.date}
                </time>
                <span className="leading-[1.6]">
                  <Link href={`/writing/${article.slug}/`} className={accentLinkClass}>
                    {article.title}
                  </Link>
                  <span className="block text-sm text-(--color-text-secondary)">
                    {article.type} · {article.description}
                  </span>
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-sm">
            <Link href="/writing/" className={accentLinkClass}>
              All writing →
            </Link>
          </p>
        </section>
      )}
    </div>
  );
}
