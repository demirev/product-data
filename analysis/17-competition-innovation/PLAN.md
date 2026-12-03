# 17-competition-innovation plan

Test of the inverted-U relationship between competition and innovation of Aghion, Bloom,
Blundell, Griffith and Howitt (2005) on the launch data. Written 2026-11-26. Measurements
quoted here come from the launches extracted at that date (about 55k of 183k).

## The paper and its translation

The paper regresses citation-weighted patents on competition in a panel of UK industries
and years, with industry and year effects and a quadratic term in competition. Competition
is 1 minus the Lerner index (operating profit over sales), averaged over the listed firms of
the industry. Two further predictions concern the technology gap between leaders and
followers: the gap widens with competition, and the inverted U is steeper in industries
where firms are neck and neck.

| paper | here |
|---|---|
| industry | SIC industry of the sender (track A); need cluster of `08-need-map` (track B) |
| patents, weighted by citations | launches; launches in the top decile of importance (`14-product-novelty`) |
| 1 minus Lerner index | built from SEC filings (track A); built in need space (track B) |
| technology gap | a sender's trailing launch record in the market, a weak proxy |

## Measurements behind the design

- Concentration by launch shares is degenerate. At 64 clusters the median three-year
  Herfindahl index of sender launch shares is 0.010 and the median top-four share 0.10; the
  index correlates -0.4 to -0.5 with the number of launches in the cell. Three quarters of
  senders have one launch.
- About 79% of the launches of a cluster and year come from senders new to the cluster. The
  theory describes incumbents, so incumbents and entrants are reported separately.
- SIC is known for 12% of launches and a CIK for 23% (sample of `15-novelty-senders`).
  `company_enrichment` holds each filer's latest-year financials only.
- Novelty and impact correlate at -0.94 (`14-product-novelty/NOTES.md`): both measure
  crowding. A competition measure built from crowding in the same space gives a negative
  slope by construction.

## Track A: listed firms, SIC industries

Needs no need extraction.

1. Competition: 1 minus the Lerner index by SIC industry and year, over all SEC filers and
   not only senders, from SEC's XBRL data (operating income over revenue).
2. Innovation: launches per SIC industry and year, over all classifier-positive launches of
   senders with a SIC code. Second version: launches in the top decile of importance.
3. Panel of two-digit and three-digit SIC industries, 2011 to 2025.

## Track B: need-space markets, all firms

After extraction finishes and 08, 11 and 14 are rerun on all launches.

1. Panel of need clusters and years at 32, 64 and 128 clusters.
2. Competition over the three years before the outcome year:
   - substitutability: mean similarity of `what_it_is` descriptions between launches of
     different senders in the cluster (closest to the model's parameter, and independent of
     the number of launches in expectation);
   - log number of active rival senders;
   - entry rate: share of launches by senders new to the cluster.
3. Innovation in the outcome year: launches per incumbent sender; launches in the top decile
   of importance; both split by incumbents and entrants.
4. Validation: the track B measures aggregated to SIC, against the track A Lerner index.

## Estimation, both tracks

- Poisson regression with market and year effects and a quadratic in lagged competition;
  standard errors clustered by market.
- Lind and Mehlum (2010) test: slopes of opposite sign at the two ends of the data, turning
  point inside the range. Simonsohn (2018) two-lines test. Spline plot of the relationship
  after removing the fixed effects.
- Robustness: cluster level, window length, without 2020, without the clusters dominated by
  AI or crypto launches.

## Mechanism checks

- Neck and neck: the inverted U by the dispersion of senders' standing in the market
  (trailing launch count and mean past importance), split at the median.
- Leaders and laggards: a sender's next launch in the market on lagged competition
  interacted with its standing.
- The gap widening with competition, with the same proxy.

No productivity data exists for most senders, so these are suggestive.

## Risks

- Mechanical correlation between outcome and regressor. Competition and innovation come from
  different windows and different spaces (needs against descriptions), with flexible
  controls for earlier crowding. Split-half check: competition from one random half of the
  launches, innovation from the other; the extraction queue is a random sample by design.
- Launches are flows. A dominant firm that stops launching is not seen, and only firms that
  issue on PR Newswire are counted. Track A is the check.
- No instrument. Technology waves move entry and launches together. The descriptive shape
  comes first; tariff changes by industry are a candidate instrument for track A.
- The result is fragile in the literature: Hashmi (2013) finds a negative relationship in US
  data, Correa and Ornaghi (2014) a positive one. A monotone relationship is a result too.

## Order of work

1. Track A data and regressions.
2. Track B panel and a binned plot, once extraction is complete. Checkpoint: within-market
   variation in competition and a visible shape.
3. Tests and robustness, both tracks.
4. Mechanism checks.
