# Technologies in need space

Two questions about each technology (mobile apps, cloud, IoT, crypto, AI and the other
keyword series of `03-tech-waves`, plus AI as flagged by the classifier):

1. How widespread is it across needs: wide or narrow reach?
2. Does it serve needs that had no products before: new or existing needs?

Both start from the same picture. Every launch is a point in need space, placed by its
first need statement. Two launches serve the same need if their points are within a fixed
distance of each other, the radius. Results are computed for three radii (0.3, 0.4 and
0.5 in cosine distance).

A technology's launches are the launches that match it during its wave: from the first to
the last month in which its launch rate is at least half its peak. The comparison launches
are launches of the same period that match no technology.

`measures.py` computes both measures and documents the output columns; `plot.R` draws
`technologies.png`.

## Wide or narrow reach

The question: how much of the map does this technology touch?

1. Take all launches up to the end of the technology's wave. This is the map of needs.
2. Pick m launches of the technology at random (say 100).
3. Count the share of the map that has one of those launches within the radius. Say it is
   6%.
4. Do the same with m random comparison launches, with the same number from each year as
   in step 2. Say they cover 10%.
5. Reach is the ratio: 6 / 10 = 0.6.

A ratio near 1 means the technology's launches are spread over the map like launches in
general (wide). A ratio well below 1 means they are bunched in a few areas (narrow).

The number m is the same for every technology, because more launches always cover more of
the map. Steps 2 to 4 are repeated 200 times and averaged, and reach is reported for m =
25, 50, 100, 200 and 400 where the technology has that many launches.

A second version uses as the map only the launches from before the wave: how much of the
need space that already existed did the technology go on to touch?

## New or existing needs

The question: how many of this technology's launches serve a need that nobody served
before?

1. Take all launches from before the technology's wave began. These are the needs already
   served.
2. For each launch of the technology, check two things:
   - Nothing before: no launch from step 1 is within the radius.
   - Something after: a launch from another sender appears within the radius in the
     following year. This drops one-off oddities.
3. A launch that passes both checks counts as a new need. Compute the share of the
   technology's launches that do. Say it is 8%.
4. Compute the same share for the comparison launches, weighted so that each year counts
   as much as it does among the technology's launches. Say it is 5%.
5. The result is the ratio: 8 / 5 = 1.6. The technology's launches are 1.6 times as likely
   to open a new need as other launches of the same years.

A ratio near 1 means the technology serves new needs as often as any launch does. A ratio
clearly above 1 means it opens new ones.

Launches from the last year of the data cannot be checked for followers and are left out
of this share. The share that passes the first check alone (`outside`) is reported for
all launches, and the same measure with two years for followers is reported as `new_2y`.

The followers of a large wave are often launches of the same technology, so the share of
followers that match the technology is reported next to the ratio.

## Needs about the technology itself

Some needs exist only because of the technology ("protect enterprise AI applications",
"store cryptocurrency safely"). Every number is reported twice: for all of the
technology's launches, and leaving out those whose need names the technology.

## Why both compare with other launches of the same years

The share of the map that m launches cover, and the share of launches that look new, both
depend on how many launches are in the data and on the radius. Other launches of the same
years face the same conditions, so the ratio removes that dependence.

## Reading the two together

| | mostly existing needs | many new needs |
|---|---|---|
| wide reach | a new way to serve needs everywhere | broad, and opens new needs |
| narrow reach | an improvement within a few areas | opens its own corner |
