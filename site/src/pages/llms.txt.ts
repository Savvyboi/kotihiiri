// /llms.txt (https://llmstxt.org/): a plain-Markdown map of the site for language models and AI
// search, so an assistant can find the right page, the data downloads and how to cite them.
// Built from the same data as the pages; English, with the Finnish URL words explained.
import type { APIRoute } from 'astro';
import { cities, cityStats, regions } from '../lib/data';
import { absUrl } from '../lib/seo';

export const GET: APIRoute = () => {
  const enabled = cities().filter((c) => c.enabled);
  const stats = enabled.map((c) => ({ c, s: cityStats(c.id) }));
  const total = stats.reduce((a, { s }) => ({ meetings: a.meetings + s.meetings, items: a.items + s.items, votes: a.votes + s.votes }), { meetings: 0, items: 0, votes: 0 });
  const n = (x: number) => x.toLocaleString('en-GB');
  const rstats = regions().filter((c) => c.enabled).map((c) => ({ c, s: cityStats(c.id) }));
  const link = (name: string, p: string, note?: string) => `- [${name}](${absUrl(p)})${note ? `: ${note}` : ''}`;
  const body = `# Kotihiiri

> Kotihiiri (kotihiiri.eu) shows what the councils, municipal boards and committees of ${enabled.length} Finnish municipalities decide, how each member votes and what they say: agendas, minutes, decisions, roll-call votes, councillors, council initiatives and budgets, gathered from the municipalities' own public minutes every week. Independent and non-commercial; not run by any municipality.

- Coverage: ${n(total.meetings)} meetings, ${n(total.items)} agenda items and ${n(total.votes)} votes since 2025-01-01, refreshed weekly. Helsinki, Espoo, Tampere, Vantaa, Oulu and Turku with all their committees; the other municipalities with council and municipal board.
- Languages: the interface is in Finnish (site root), Swedish (/sv/) and English (/en/). Documents are shown as the municipality publishes them, mostly in Finnish, some in Swedish. Item and person pages exist once, at the Finnish URL; ?lang=sv or ?lang=en only translates the interface.
- Every agenda item page links to the municipality's original document. Quote the decision text from the page and cite that page's URL; the original minutes are the authoritative source.
- "AI brief" boxes are machine-written summaries of the minutes, labelled as such on the page. Prefer the decision and vote sections for facts.
- Licence: data CC BY 4.0, attribution "Kotihiiri (kotihiiri.eu)". The city documents themselves are public records of the municipalities.

## URL structure

- \`/{municipality}/\`: municipality page (council composition, latest meetings and votes), e.g. ${absUrl('/helsinki/')}
- \`/{municipality}/{body}/\`: a council (kaupunginvaltuusto / kunnanvaltuusto), board (hallitus) or committee (lautakunta) and its meetings
- \`/{municipality}/{body}/{yyyy-mm-dd}/\`: one meeting: agenda or minutes, attendance
- \`/{municipality}/{body}/{yyyy-mm-dd}/{n}/\`: one agenda item (§): decision, votes with each member's vote, motions, speeches, preparation text, history, attachments
- \`/{municipality}/aanestykset/{yyyy}/\`: every vote (äänestys) of a year
- \`/{municipality}/henkilot/{person}/\`: an elected official: party, election result, every vote cast, motions and speeches
- \`/{municipality}/talous/\`: budget and financial statements (talous = finances)
- \`/{county}/\`: the same pages for Finland's 21 wellbeing services counties (hyvinvointialueet), which run health, social and rescue services since 2023: regional council (aluevaltuusto), regional board (aluehallitus) and committees, e.g. ${absUrl('/pirkanmaa/')}; also \`/{county}/hankinnat/\` (procurement notices from Hilma) and campaign funding on councillors' pages
- \`/alueet/\`: the counties' front page; \`/alueet/kokoukset/\`, \`/alueet/aanestykset/\`, \`/alueet/valtuutetut/\`, \`/alueet/puolueet/\`, \`/alueet/vertailu/\`, \`/alueet/kartta/\`, \`/alueet/talous/\` and \`/alueet/ilmoitustaulu/\` are the national listings for the counties (the same paths without /alueet/ cover the municipalities)

## Main pages

${link('Meetings', '/kokoukset/', 'all meetings in every municipality, upcoming agendas first')}
${link('Votes', '/aanestykset/', 'every vote in one table, filterable by municipality, body and date')}
${link('Topics', '/aiheet/', 'agenda items by topic: budget, zoning, land, construction, traffic, schools and more')}
${link('Parties', '/puolueet/', 'how each party votes across municipalities')}
${link('Councillors', '/valtuutetut/', 'every councillor with party and election result')}
${link('Initiatives', '/aloitteet/', 'council and residents\' initiatives')}
${link('Finances', '/talous/', 'municipal budgets and financial statements compared')}
${link('Compare', '/vertailu/', 'compare municipalities side by side')}
${link('Map', '/kartta/', 'all municipalities on a map')}
${link('About', '/en/tietoa/', 'method, sources, licence and contact')}

## Data

${link('Open data downloads', '/en/data/', 'every table as Parquet and CSV (all.zip), CC BY 4.0')}
${link('kokoukset.json', '/kokoukset.json', 'all meetings')}
${link('aanestykset.json', '/aanestykset.json', 'all votes')}
${link('valtuutetut.json', '/valtuutetut.json', 'all councillors')}
${link('aloitteet.json', '/aloitteet.json', 'all initiatives')}
${link('RSS feed', '/syote.xml', 'new minutes from every municipality; each municipality also has /{municipality}/syote.xml')}
${link('alueet/kokoukset.json', '/alueet/kokoukset.json', 'all meetings of the wellbeing services counties')}
${link('alueet/aanestykset.json', '/alueet/aanestykset.json', 'all votes of the counties')}
${link('Sitemap', '/sitemap-index.xml')}

## Municipalities

${stats.map(({ c, s }) => link(c.name_sv && c.name_sv !== c.name_fi ? `${c.name_fi} (${c.name_sv})` : c.name_fi, `/${c.id}/`, s.meetings ? `${n(s.meetings)} meetings, ${n(s.votes)} votes` : undefined)).join('\n')}

## Wellbeing services counties

${rstats.map(({ c, s }) => link(c.full_fi ?? c.name_fi, `/${c.id}/`, s.meetings ? `${n(s.meetings)} meetings, ${n(s.votes)} votes` : undefined)).join('\n')}
`;
  return new Response(body, { headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
};
