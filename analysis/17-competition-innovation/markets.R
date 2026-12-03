# Inverted-U tests of launches on competition in the panel of need-space markets and years
# (markets.csv) -> markets_estimates.csv, markets_points.csv.
#
# Competition is one of `subst` (substitutability), `rivals` (log of `incumbents`) and
# `entry`, all measured over the three years before the outcome year. The sample is the
# market-years of YEARS with at least WINDOW launches in those three years; from ENTRY on
# for `entry`, which is 1 by construction while the window reaches the start of the data;
# and SCORED for the `top` outcomes.
#
# Each row of markets_estimates.csv is one Poisson regression of an outcome on competition
# and its square: `launches_inc` and `top_inc` with log(incumbents) as offset, a rate per
# incumbent sender; `launches_ent` and `top_ent` with log(window) as offset, a rate relative
# to the market's recent launches. `effects` is `market` for market and year effects and
# `year` for year effects alone. Standard errors are clustered by market. The columns are
# those of estimates.csv (see estimate.R), with `markets` for `industries`.
#
# markets_points.csv holds the market-years of the regressions of `launches_inc` on `subst`
# with market and year effects: level, cluster, year, c (competition), launches_inc,
# incumbents, and `adjusted`, launches over incumbents times the exponential of the fitted
# market and year effects. The fitted curve through `adjusted` is exp(b1 c + b2 c^2).
#
#     Rscript markets.R
library(data.table)
library(fixest)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
YEARS <- 2014:2025
ENTRY <- 2017
SCORED <- 2016:2024
WINDOW <- 50

p <- fread("markets.csv")
p[, rivals := log(incumbents)]
specs <- CJ(level = c(32, 64, 128), outcome = c("launches_inc", "launches_ent", "top_inc", "top_ent"), measure = c("subst", "rivals", "entry"), effects = c("market", "year"))
points <- list()
out <- rbindlist(lapply(seq_len(nrow(specs)), function(i) {
	s <- specs[i]
	d <- p[level == s$level & year %in% YEARS & window >= WINDOW]
	if (s$measure == "entry") d <- d[year >= ENTRY]
	if (grepl("top", s$outcome)) d <- d[year %in% SCORED]
	d[, `:=`(y = get(s$outcome), c = get(s$measure), exposure = if (grepl("inc", s$outcome)) incumbents else window)]
	fit <- function(rhs) fepois(as.formula(paste("y ~", rhs, if (s$effects == "market") "| cluster + year" else "| year")), d, offset = ~log(exposure), cluster = ~cluster)
	m <- fit("c + I(c^2)")
	if (s$outcome == "launches_inc" && s$measure == "subst" && s$effects == "market") {
		fe <- fixef(m)
		points[[length(points) + 1]] <<- d[, .(level, cluster, year, c, launches_inc, incumbents, adjusted = y / (incumbents * exp(fe$cluster[as.character(cluster)] + fe$year[as.character(year)])))]
	}
	b <- coef(m)
	V <- vcov(m)
	df <- length(unique(d$cluster)) - 1
	ends <- range(d$c)
	slope <- b[1] + 2 * b[2] * ends
	slope_se <- sqrt(V[1, 1] + 4 * ends^2 * V[2, 2] + 4 * ends * V[1, 2])
	turn <- -b[1] / (2 * b[2])
	g <- c(-1 / (2 * b[2]), b[1] / (2 * b[2]^2))
	brk <- if (turn > quantile(d$c, 0.1) && turn < quantile(d$c, 0.9)) turn else median(d$c)
	d[, `:=`(below = pmin(c - brk, 0), above = pmax(c - brk, 0))]
	two <- coeftable(fit("below + above"))
	lin <- coeftable(fit("c"))
	data.table(s, n = nrow(d), markets = df + 1, total = sum(d$y),
		b1 = b[1], se1 = sqrt(V[1, 1]), b2 = b[2], se2 = sqrt(V[2, 2]), lo = ends[1], hi = ends[2],
		slope_lo = slope[1], p_lo = pt(slope[1] / slope_se[1], df, lower.tail = FALSE),
		slope_hi = slope[2], p_hi = pt(slope[2] / slope_se[2], df),
		p_u = max(pt(slope[1] / slope_se[1], df, lower.tail = FALSE), pt(slope[2] / slope_se[2], df)),
		turn = turn, turn_se = sqrt(drop(g %*% V %*% g)),
		brk = brk, left = two[1, 1], p_left = two[1, 4], right = two[2, 1], p_right = two[2, 4],
		linear = lin[1, 1], linear_se = lin[1, 2])
}))
fwrite(rbindlist(points), "markets_points.csv")
fwrite(out[, lapply(.SD, function(x) if (is.double(x)) signif(x, 4) else x)], "markets_estimates.csv")
options(width = 200)
print(out[, .(level, outcome, measure, effects, n, markets, b1 = round(b1, 2), b2 = round(b2, 2), t2 = round(b2 / se2, 2), turn = round(turn, 3), lo = round(lo, 3), hi = round(hi, 3), p_u = round(p_u, 3), linear = round(linear, 2), t = round(linear / linear_se, 2))], nrows = 100)
