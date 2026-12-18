import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import matter from 'gray-matter';
import {
  extractDescriptionFromContent,
  inferTagsFromContent,
  isTrivialDescription,
} from './lib/extract-frontmatter.mjs';
import { repairFrontmatterEscapes } from './lib/frontmatter-escapes.mjs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.join(__dirname, '..');
const articlesDir = path.join(root, 'src', 'content', 'articles');
const indexPath = path.join(root, 'src', 'data', 'articles-index.json');

// --strict (or STRICT_INDEX=1): fail with exit 1 instead of silently rewriting
// .md files when the frontmatter-repair path fires. CI runs strict so a broken
// escape surfaces as a red check rather than mutating an uncommitted checkout
// on every run; the deploy pipeline stays lenient so a bad escape can never
// block a site deploy.
const STRICT = process.argv.includes('--strict') || process.env.STRICT_INDEX === '1';
const repairedFiles = [];
const quarantinedFiles = [];

function calculateReadingTime(content) {
  const words = content.split(/\s+/).filter(Boolean).length;
  return Math.ceil(words / 200);
}

// Repair runs proactively, not just on parse errors: invalid escapes (\m)
// crash js-yaml, but valid ones (\t in $\theta$) silently mangle the value,
// and only the raw text betrays them. See scripts/lib/frontmatter-escapes.mjs.
function parseArticle(file, raw) {
  const repaired = repairFrontmatterEscapes(raw);
  if (repaired !== null) {
    try {
      const parsed = matter(repaired);
      console.warn(`⚠ Repaired unintended frontmatter escapes in ${file}`);
      repairedFiles.push(file);
      if (!STRICT) fs.writeFileSync(path.join(articlesDir, file), repaired, 'utf8');
      return { raw: repaired, parsed };
    } catch {
      // repair didn't help; report the original file's parse error below
    }
  }
  try {
    return { raw, parsed: matter(raw) };
  } catch (err) {
    throw new Error(`Invalid frontmatter in ${file}: ${err.message}`);
  }
}

// Load existing index so curated descriptions are preserved when frontmatter
// only has a placeholder (e.g. "AI Security Digest — April 22, 2026"). When no
// curated description exists either, fall back to auto-extraction from the
// article body — daily LLM-generated digests ship with title=description, so
// without this they would land in the index as thin pages and Google would
// flag them as "Crawled - currently not indexed".
const existingIndex = fs.existsSync(indexPath)
  ? JSON.parse(fs.readFileSync(indexPath, 'utf8'))
  : [];
const existingBySlug = Object.fromEntries(existingIndex.map((a) => [a.slug, a]));

const files = fs.readdirSync(articlesDir).filter((f) => f.endsWith('.md'));

function extractSearchContent(content) {
  if (!content) return '';
  let plainText = content
    .replace(/```[\s\S]*?```/g, '')
    .replace(/`[^`]+`/g, '')
    .replace(/!\[.*?\]\(.*?\)/g, '')
    .replace(/\[([^\]]+)\]\(.*?\)/g, '$1');

  // Loop replacement until convergence to satisfy CodeQL multi-character sanitization rule
  let prevText;
  do {
    prevText = plainText;
    plainText = plainText.replace(/<[^>]*>/g, '');
  } while (plainText !== prevText);

  plainText = plainText
    .replace(/[#*_\-\\]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();

  return plainText.slice(0, 1500);
}

const articles = files
  .map((file) => {
    const slug = file.replace(/\.md$/, '');
    const raw = fs.readFileSync(path.join(articlesDir, file), 'utf8');

    let parsed;
    try {
      parsed = parseArticle(file, raw).parsed;
    } catch (err) {
      if (STRICT) throw err;
      console.warn(`⚠ Quarantined ${file}: ${err.message}`);
      quarantinedFiles.push(file);
      return null;
    }
    const { data, content } = parsed;

    if (!data.title || !data.date) return null;

    const fmDescription = data.description ? String(data.description).trim() : '';
    const fmTags = Array.isArray(data.tags) ? data.tags : [];
    const existing = existingBySlug[slug];

    let description = fmDescription;
    if (isTrivialDescription(fmDescription, data.title)) {
      description = existing?.description && !isTrivialDescription(existing.description, data.title)
        ? existing.description
        : (extractDescriptionFromContent(content) || fmDescription);
    }

    let tags = fmTags;
    if (tags.length === 0) {
      tags = existing?.tags && existing.tags.length > 0
        ? existing.tags
        : inferTagsFromContent(content);
    }

    return {
      slug,
      title: String(data.title),
      date: String(data.date),
      type: String(data.type || 'Article'),
      description,
      tags,
      readingTime: typeof data.readingTime === 'number'
        ? data.readingTime
        : calculateReadingTime(content),
      searchContent: extractSearchContent(content),
    };
  })
  .filter(Boolean)
  // Tie-break same-date entries by slug (code-unit order, not locale): without
  // it they keep readdirSync order, which differs between APFS (the generator
  // Mac), ext4 (CI) and NTFS, so every writer reshuffled ~2000 lines of this
  // file and the generator's nightly rebase hit conflicts on it.
  .sort((a, b) =>
    new Date(b.date).getTime() - new Date(a.date).getTime()
    || (a.slug < b.slug ? -1 : a.slug > b.slug ? 1 : 0));

if (STRICT && repairedFiles.length > 0) {
  console.error(
    `✖ Strict mode: frontmatter repair fired for ${repairedFiles.length} file(s): ` +
    `${repairedFiles.join(', ')}. Run \`npm run generate:index\` locally and commit ` +
    `the repaired files instead of relying on CI to rewrite them.`
  );
  process.exit(1);
}

// The quarantine file is the deploy workflow's signal to fire an ntfy alert;
// only write it when something was actually quarantined, and clear any stale
// copy left behind by a previous local run.
const quarantinePath = path.join(root, 'quarantined-articles.txt');
if (quarantinedFiles.length > 0) {
  console.warn(
    `::warning::Quarantined ${quarantinedFiles.length} unparseable article(s): ` +
    `${quarantinedFiles.join(', ')}`
  );
  fs.writeFileSync(quarantinePath, quarantinedFiles.join('\n') + '\n', 'utf8');
} else if (fs.existsSync(quarantinePath)) {
  fs.rmSync(quarantinePath);
}

fs.writeFileSync(indexPath, JSON.stringify(articles, null, 2) + '\n', 'utf8');
console.log(`Generated articles-index.json: ${articles.length} articles`);
