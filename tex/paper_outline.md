# Paper outline

Working title: *New Means to Old Ends: Technology Diffusion in Product Markets*

Central question: when a new technology arrives, does it create new markets or new ways to serve existing ones, and who brings it? Isolation measures new needs (horizontal innovation), differentiation measures new means (vertical innovation), technology waves supply the new means, and the firm-level results answer who. Schumpeter is the synthesis.

Numbers in brackets refer to folders in `analysis/`; "fable" refers to `fable/work/phase2/REPORT.md`.

## 1. Introduction

- The question, and why product launches can answer it where patents cannot: patents describe technologies rather than the customer jobs they serve, and they miss most products that use a technology without inventing it.
- Preview of the three facts and the Schumpeter synthesis.

## 2. Data and measurement

- Launches: PR Newswire releases and the classifier that identifies new-product announcements.
- Need extraction: need statements written without naming the technology, embedded and clustered into need space [07, 08, 11].
- Technology tags: keyword lists [03], cross-checked against an independently built dictionary (fable).
- Isolation and differentiation [09], including net differentiation, which removes the part of differentiation that need distance predicts. The two measures have rank correlation of about 0.01.
- Validation with two shocks [21]:
  - COVID, a shock to needs: isolation rises in the first six months (+0.09 sd against needs served more than a year earlier) while differentiation stays flat.
  - ChatGPT, a shock to means: differentiation rises (+0.05 sd overall, +0.26 among AI launches) while isolation does not.
  - Caveats: the COVID rise is entirely the new product mix, and the AI-only estimates sit inside a wide placebo range.

## 3. Fact 1: Technology arrives in waves, and AI is an outlier

- Most waves are small and short: median peak about 1% of launches; most lose half their peak within a few years [03, fable].
- Launches lead the commentary: technology mentions in other corporate news reach half their peak about one quarter after launches, market-research reports about 2.5 quarters after (fable). Launches are an early indicator.
- AI reaches about a quarter of launches in 2026. Its label shifts from machine learning to generative to agentic; a measure built on a single label would show a wave that peaked in 2024.

## 4. Fact 2: New technologies mostly bring new means to existing needs

- Within the same need area, AI products are more differentiated and no more isolated [18, fable].
- Derived-need share, the share of a technology's launches whose need names the technology itself: 11% for AI and 6% for cloud, against 46% for blockchain and 52% for CBD. Broad technologies serve existing jobs; narrow ones create their own markets.
- AI spreads by deepening: 82–95% of its rise is within need clusters it already served, and its footprint across needs follows where cloud software went in 2011–17 (fable).
- Within a need, AI launches replace other launches roughly one for one: needs where AI rose most show no extra growth in launches (fable).
- Most waves lean toward new means [19, extended keyword set pending]. Crypto and VR/AR are the exceptions; crypto created needs that exist only inside its own economy.

## 5. Fact 3: Who innovates on which dimension

- Newcomers and young firms are over-represented at the top of both measures [15, 18].
- Within a firm, experience shifts launches toward emptier need space and less distinct products [18]: a relative move from vertical to horizontal innovation.
- Across industries, horizontal innovation concentrates where R&D intensity and gross margins are high [17, 18].
- Waves are carried disproportionately by entrants [05, fable]. Much of the gap reflects which needs entrants serve: for the same need in the same year, earlier firms adopt AI at 0.88 times the rate of new arrivals.
- Need-cluster life cycle [20]: entrants stay more differentiated than incumbents at every age of a cluster, with no convergence to a dominant design and no handover from entrants to incumbents.

## 6. Schumpeter in need space

- Mark II (R&D-intensive, high-margin industries and experienced firms) explains where new needs are opened.
- Mark I (entrants) explains how new means diffuse.

## 7. Conclusion

- What launch-level data measure that patents cannot; open questions.

## Moved to appendix or a companion paper

- Geography [04, fable]: the need served explains far more of AI adoption than place, and there is no evidence of spread between neighbouring places.
- Stock-market value of launches [16, fable]: AI launches earn +0.31% on the day; the market does not price novelty. One paragraph or an appendix.
- Competition and innovation [17]: the inverted-U test is mostly null and depends on which firms file with the SEC. Appendix note.
- Macro correlates [02]: at most a line on cyclicality in the data section.

## Weak points to address before writing

1. The within-firm experience result depends on leaving the firm's own earlier launches out of isolation; with them included the effect is zero. It is the main firm-level Mark II evidence and needs a robustness section.
2. Distances may not be comparable across need areas: the same distance may separate different jobs in food than in enterprise software. A blind rating of need pairs would settle it.
3. Pending checks on the extended keyword list: the ~9% ceiling, the majority in at most 3 clusters, and "most waves are vertical".
4. The embedding model was trained on text up to about 2021, so later technologies are placed by a model that has not seen them.
5. PR Newswire coverage and the launch classifier's recall: the representativeness section.
