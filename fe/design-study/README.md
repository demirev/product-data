# Design study: three visual directions for the explorer

Open `index.html` in a browser for the side-by-side, or any of the option pages
directly. Each page renders the Overview and Products screens from `sample.js`,
a snapshot of the live API, and has a light/dark toggle in the bottom-right
corner. `screens/` holds screenshots of each option and of the current app.

| file | role |
|---|---|
| `a-wire.html`, `b-workbench.html`, `c-index.html` | one option each: a token block plus the component styles |
| `base.css` | layout shared by all three (grids, chart plumbing), with no colour or type |
| `mock.js` | renders the two screens with the class names of the Vue components |
| `sample.js` | the data snapshot |

## What reads as "default" in the current app

- Warm off-white page (`#f9f9f7`) with near-white rounded panels (14px radius), a 1px hairline border and a faint shadow around every block.
- `system-ui` for everything, one weight step between body and headings.
- Tiny uppercase letter-spaced labels above every field and stat.
- Four KPI tiles in boxes across the top of the overview.
- Pill badges, a mid-blue accent (`#2a78d6`) for links, active tab and chart, and an underline tab bar on the right of the masthead.
- Cards in a three-column grid as the only results layout.

None of these is wrong; the combination is what every generated dashboard
looks like. Each option below replaces most of them while keeping the
information architecture, the filters and the components as they are.

## A · Wire

The look of a newswire or broadsheet, which is what the data is: press releases.

- **Type.** Newsreader (serif) for the nameplate, headings, headlines and big numbers; Source Sans 3 for body and controls. Labels use small caps instead of uppercase tracking.
- **Colour.** Paper (`#faf8f2`), warm ink, one oxblood accent (`#9e2b25`) for links and the active tab. Chart series are a slate blue and a vermilion.
- **Shape.** No boxes and no radii. Sections are separated by rules: a heavy rule above the masthead, a double rule below it, a thin ink rule on top of each section.
- **Layout change.** Product results become a single-column feed: date and dateline in a left gutter, headline and company in the middle, category, confidence and labelling controls in a right column. Headlines are the thing people scan, so this shows more of them per screen than the card grid. Under 900px the row collapses to a stack.
- **Cost.** Token block, restyle of every component's scoped CSS, and a markup change in `ReleaseCard.vue` (the meta line splits into separate date, dateline and company elements so the grid can place them). `CompanyCard.vue` needs the same treatment to match.

## B · Workbench

A research instrument: denser, more technical, still calm.

- **Type.** IBM Plex Sans for text, IBM Plex Mono for every number, date, tab, tag and the colophon. Base size drops from 15px to 14px.
- **Colour.** Cool grey page (`#eceef1`), white panels, a near-black masthead bar. Accent is teal (`#007b8a`); the AI series is amber.
- **Shape.** 3px radius, no shadows. The active tab is a folder tab that opens into the page. The KPI tiles merge into one readout strip with dividers.
- **Layout change.** Each card gets a grey header strip with date and dateline in mono, and a grey footer strip for the labelling controls. Card grid and filter sidebar stay as they are.
- **Cost.** The lowest of the three. Token block, component CSS, the same `ReleaseCard.vue` meta split as A, and a two-row masthead in `App.vue`.
- **Risk.** Dark chrome plus monospace is also a common look for developer tools, so it is distinct from the generated-dashboard style but less distinctive overall than A or C.

## C · Index

A Swiss catalogue: grotesk type, heavy black rules, one hot colour.

- **Type.** Archivo throughout, using its width axis: condensed 750–800 weight for the nameplate, headings, headlines and big numbers, normal width for text.
- **Colour.** Pure white page, black ink, orange accent (`#e0461a`) reserved for the active tab, section numbers, focus and the main chart series. The AI series and the Generative AI badge share an indigo, so "AI" is one colour across the app.
- **Shape.** No boxes and no radii. Each section and each card sits under a 2px black rule. Tabs are numbered (01 Overview, 02 Products, ...) under a full-width rule, with an orange bar on the active one. Checkboxes and buttons are black.
- **Layout change.** The card grid stays, without card borders. Confidence moves up to the date line; tags are solid uppercase blocks.
- **Cost.** Token block, component CSS, the `ReleaseCard.vue` meta split, and the tab numbers in `App.vue`.
- **Risk.** The loudest of the three. Condensed bold headlines are very legible at 21px but get heavy when a release title is in all caps, which PRN titles often are.

## Shared notes for implementation

- **Tokens.** Each option's two `:root` blocks are written as a drop-in for the token section of `fe/src/styles.css`. The mockup switches theme with a `data-theme` attribute; in the app the dark block stays under `@media (prefers-color-scheme: dark)`. A few tokens are new (`--rule`, `--link`, `--font-display`, `--mono`, `--chrome*`, `--ai`, `--on-accent`, `--on-ai`); `--radius-*` and `--shadow` would be set to the option's values or dropped.
- **Charts.** `charts.js` already reads `--series-1`, `--series-2`, `--grid` and `--ink-muted` from CSS, so line and bar colours follow the tokens. Chart.js draws in a canvas and does not inherit the page font, so `Chart.defaults.font.family` has to be set to the option's font, and the tooltip `cornerRadius` changed to match.
- **Palette checks.** Every series pair passes the colourblind-separation, chroma, lightness-band and contrast checks against its own light and dark surface (dataviz `validate_palette.js`). Body, muted and link text are all at least 5:1 against their surfaces; the current muted grey is 3.5:1. The map tokens (`--map-*`) are included per option and reuse the series hues. The eight need-map cluster colours are unchanged.
- **Fonts.** The mockups load from Google Fonts. For the container, self-host through the Fontsource packages (`@fontsource-variable/newsreader` and `@fontsource-variable/source-sans-3`; `@fontsource/ibm-plex-sans` and `@fontsource/ibm-plex-mono`; `@fontsource-variable/archivo`, checking that the width axis is included) so the app makes no third-party requests.
- **Not mocked.** Companies, Map, Needs and Blacklist. They pick up the tokens unchanged; `CompanyCard.vue` and the map legend would need the same component pass as the release card.
- **Bug seen along the way.** PRN summaries contain non-breaking spaces, so a long run of words can overflow the clamped summary box. `overflow-wrap: anywhere` on `.card__summary` fixes it and applies whichever option is chosen.

## Recommendation

A (Wire). It is the furthest from the generated-dashboard look, the newswire
idiom matches the data, and the feed layout improves the screen people use most.
B is the cheapest and most conservative. C makes the strongest impression but is
the easiest to tire of.
