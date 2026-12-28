// /robots.txt: every crawler is welcome, search engines and AI search / answer engines alike (the
// data is CC BY 4.0 and meant to be found and cited). Only the Pagefind index is kept out: it is
// thousands of binary chunks with no pages in them. The sitemap index is written after the build by
// scripts/sitemaps.mjs. Named AI crawlers get their own group so the welcome is explicit; a crawler
// that matches a named group ignores the `*` group, so every group carries the same rules.
import type { APIRoute } from 'astro';
import { absUrl } from '../lib/seo';

// /ops/ is the operations dashboard (PLAN.md §25), uploaded beside the site by ops.yml: not content.
// Search and answer engines' crawlers and user agents (fetches made when a person asks a question).
const AI_AGENTS = [
  'GPTBot', 'OAI-SearchBot', 'ChatGPT-User',
  'ClaudeBot', 'Claude-SearchBot', 'Claude-User',
  'PerplexityBot', 'Perplexity-User',
  'Google-Extended', 'Applebot-Extended', 'Applebot',
  'Bingbot', 'DuckAssistBot', 'Amazonbot', 'meta-externalagent', 'MistralAI-User', 'CCBot',
];
const RULES = ['Allow: /', 'Disallow: /pagefind/', 'Disallow: /ops/'];

export const GET: APIRoute = () => {
  const body = [
    '# Kotihiiri: decisions, votes and minutes of Finnish municipal councils. Data: CC BY 4.0.',
    '# Search engines and AI assistants are welcome to read and cite these pages. See /llms.txt.',
    '',
    'User-agent: *', ...RULES,
    '',
    ...AI_AGENTS.map((a) => `User-agent: ${a}`), ...RULES,
    '',
    `Sitemap: ${absUrl('/sitemap-index.xml')}`,
    '',
  ].join('\n');
  return new Response(body, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
};
