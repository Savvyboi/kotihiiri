# Kotihiiri look: "Vir Heroicus"

Since 2026-12-06 the site takes its look from Barnett Newman's colour-field paintings (*Vir
Heroicus Sublimis*, *Onement*): large flat fields of one colour, cut by a narrow vertical stripe,
the "zip". It replaced the heraldic "vaakuna" look. Five decisions, made once; change them here
first, then in `src/styles/`.

1. **Theme.** Every page opens on a colour field: the page header (`.hero`) is one flat colour, a
   10 px zip at about three quarters of the width, and a darker field beyond it. No gradients, no
   shading, no texture. Below the field the page is plain paper and ink, read like a printed
   register.
2. **Colour.** Since 2026-12-21 every colour comes from the koti look ([KOTI.md](KOTI.md)): the
   field is the municipality's own colour (Suomi's lake blue `#1d4a80` on national pages), the zip
   its second colour (`--c-accent` as `--c-zip`). The cadmium-red national field and the city
   colours of `themes.css` are gone. On city pages the city photo sits in the
   darker field beyond the zip. Paper is white `#fff`, ink a warm black `#1c0b09`, a warm grey band
   (`--c-surface2`) under the city row. Vote colours stay green (jaa) and red (ei) and always come
   with their numbers and words.
3. **Type.** Schibsted Grotesk (heavy, 800–900, tight) for headings, the brand and figures;
   Source Sans 3 for text and tables. Both self-hosted from npm (`@fontsource-variable/*`), so no
   font request leaves the site. Schibsted's tabular figures space out dots and commas, so figures
   in it use proportional digits.
4. **Layout.** One 1120 px column beside a sidebar menu. Header: the name on the left; the "Oma
   kunta" picker, the search button (Ctrl/⌘ K) and the languages on the right. The menu is a
   sidebar (see *Sidebar menu* below). The meetings of a city are a **ledger**
   (`CityLedger.astro`), the first thing under the city tabs: one row per meeting with the day in
   large figures, the body, stage and item count, up to three main items (the meeting brief's
   highlights, else the voted and non-formal items), and the meeting's vote with its score in large
   figures. The home page has the same ledger with one row per large city (`HomeLedger.astro`), its
   colour field on the left.
5. **Tone and themes.** Square corners, 1 px rules instead of shadows, a 4 px ink rule under a
   ledger's title, no hover lift, no all-caps. Light and dark themes: the system setting decides,
   and the button in the header switches between them and remembers the pick in this browser only
   (`localStorage`, no cookie). Stylesheets write dark colours once in
   `@media (prefers-color-scheme: dark)`; `postcss.config.mjs` makes the button able to override
   them.

**Long text (added 2026-11-26).** Minutes text is never shown as one pre-formatted block:
`src/lib/structure.ts` splits it into headings, paragraphs, lists, label rows and quotes, and
`Prose.astro` renders them. On item pages the decision and the votes come first; the paperwork
follows as folded sections (`details.fold`, a one-line excerpt when closed), earlier stages as a
timeline. Meeting pages list items as cards with a decision badge and a two-line preview; opening
formalities fold into one row. `public/enhance.js` (one file, cached) adds agenda search, sortable
tables (`data-sortable`), table search boxes (`data-filterable`) and open/close-all; every page
works without it.

**Disclosures and lists (added 2026-11-26).** A `<details>` is a row of a register, not a boxed
widget: rules above and below, the label, and a plus that becomes a minus. Section heads that
introduce a list carry its count on the right over a 2 px ink rule (`.section-head`). Whole city
cards are links. Filter bars (`form[data-row-filter]`) sit between two 1 px rules.

**Accessibility (added 2026-12-07).** Target WCAG 2.2 AA; the statement is `/saavutettavuus/`.
Themes (since 2026-12-21): koti light, dark and soft from the header buttons (localStorage), else
the system decides (`prefers-color-scheme`; `prefers-contrast: more` gives high contrast,
`prefers-contrast: less` soft). High-contrast colours are written
once in `@media (prefers-contrast: more)` and `postcss.config.mjs` scopes them like the dark ones.
Vote bars are decorative (`aria-hidden`) and carry a pattern per choice (ei hatched, tyhjä dotted);
the numbers and words always sit beside them. Every vote has a plain-language "Mitä tapahtui?"
sentence (`src/lib/votePlain.ts`) linking to the glossary `/sanasto/` (`src/lib/glossary.ts`).
Targets are at least 24 × 24 px; `prefers-reduced-motion` turns transitions off.

**Koti theme (added 2026-12-10; the only look since 2026-12-21).** The colours, a drawing along
the foot of the page header and the pattern of section rules follow the municipality being read,
from its architecture, cityscape and nature. The six cities are drawn by hand; the other
municipalities get a palette from their coat of arms' colour and one of six landscapes. At
Savvas's request (2026-12-21) koti became the main theme and the old light, dark and high-contrast
buttons went: the header now offers koti light, dark and soft (low contrast). High contrast stays
for readers whose system asks for more contrast, without a button. Details, palettes and sources:
[KOTI.md](KOTI.md).

**Sidebar menu (added 2026-12-17).** At Savvas's request the header's eleven links and city band
became a "Reddit-style" sidebar like vahtikissa.fi's (`SiteNav.astro`, `public/nav.js`): each row
has a line icon (one cached sprite, `/nav-icons.svg`), a name and a one-line explanation; rows sit
in five folding groups (Päätöksenteko, Toimijat, Talous ja vertailu, Kunnat, Data ja tietoa), with
Etusivu and Haku above them and the theme buttons below. The six cities show their coats of arms.
From 1200 px the sidebar stands beside the page and scrolls on its own; narrower windows open it as
a drawer from the Valikko button. Group heads are the one place with capitals (small, spaced
Schibsted), as in the reference. The page being read has the 4 px field-colour bar. Groups are
`<details>`, so the menu works without JavaScript; the groups a reader shut stay shut
(localStorage). Ctrl/⌘ K opens Pagefind in a dialog on every page.

**Oma kunta (added 2026-12-17).** The header picker pins a municipality in this browser
(`localStorage kotihiiri_pinned_municipality`); the menu then starts with it, and the national
lists (kokoukset, äänestykset, aloitteet, valtuutetut) open filtered to it with a note offering all
municipalities again.

**Explainers and vote bars (added 2026-12-17).** Council terms can carry a "?" (`GlossaryTerm.astro`):
dotted underline, a small round ?, the definition from `/sanasto.json` in a popover on hover, focus
or tap, and a plain link to `/sanasto/` without JavaScript. Votes show one bar per side split by
council group in party colours (`PartyVoteBar.astro`) against the whole body, and say which side
won and which lost in words; the bars stay `aria-hidden` beside written numbers.

**Calendar and noticeboard (added 2026-12-19).** The noticeboard (`Noticeboard.astro`) heads each
day like a ledger (the day in large figures over a 4 px ink rule) and lays its notices out as cards
in a grid; each card has a 6 px zip on its left in the colour of its kind: gold for an agenda (still
to come), the page colour for decisions, green or red for a vote by its result, a broken stripe for a
council initiative, grey for a municipal initiative. The calendar is a grid of square days with one
chip per meeting (a 4 px rule in the body's group colour: council and board, committees, others) and
the month's meetings as a list under it; on phones the chips become dots and the list carries the
detail. Today is ringed in gold. Neither page depends on the build date: the browser marks what is
ahead.

**Quizzes (added 2026-12-19).** `/visat/`, after vahtikissa.fi's games: a civics quiz on how a
municipality decides (`src/lib/quiz.ts`), every answer citing a section of kuntalaki 410/2015 or
the glossary. Without JavaScript it is a study list with each answer in a fold; `public/quiz.js`
draws three questions per section at random, one at a time, and keeps nothing (no storage, no
requests).
