# Inverted-U tests of launches on competition in the panel of SIC industries and years
# -> estimates.csv, points.csv.
#
# Competition is 1 minus a margin of panel.csv: `lerner`, `lerner_median`, `lerner_agg`,
# `gross`, or `lerner_fixed` and `gross_fixed` over a fixed set of filers. The sample is the industry-years of YEARS with at least FIRMS filers behind the
# margin, in industries with at least LAUNCHES launches over YEARS, outside finance,
# insurance and real estate (SIC 60 to 67), where operating income is seldom reported. With
# lag 1 the margin is that of the previous year.
#
# Each row of estimates.csv is one Poisson regression of an outcome (`launches`, or `top`
# on the years with scored launches) on competition and its square, with industry and year
# effects and log(senders) as offset, so the outcome is a rate per sender on the wire.
# Standard errors are clustered by industry.
#
#   b1, b2            coefficients on competition and its square, with se1, se2
#   lo, hi            range of competition in the sample
#   slope_lo, slope_hi  b1 + 2 b2 c at the two ends, with one-sided p-values p_lo (slope
#                     not positive) and p_hi (slope not negative)
#   p_u               the larger of the two: the test of Lind and Mehlum (2010) for an
#                     inverted U
#   turn              -b1 / (2 b2), with delta-method se turn_se
#   brk, left, right  two-lines regression after Simonsohn (2018): slopes below and above
#                     the break, which is `turn` when it lies between the 10th and 90th
#                     percentiles of competition and the median otherwise; p_left, p_right
#                     are two-sided
#   linear            coefficient on competition without the square, with linear_se
#
# points.csv holds the industry-years of the regressions of `launches` on `lerner`, `gross`,
# `lerner_fixed` and `gross_fixed` of the same year: digits, measure, sic, year, c (competition), launches, senders,
# and `adjusted`, launches over senders times the exponential of the fitted industry and
# year effects. The fitted curve through `adjusted` is exp(b1 c + b2 c^2).
#
#     Rscript estimate.R
library(data.table)
library(fixest)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
YEARS <- 2011:2025
FIRMS <- 5
LAUNCHES <- 100
# The column that counts the filers behind each margin
COUNT <- c(lerner = "firms", lerner_median = "firms", lerner_agg = "firms", gross = "gross_firms", lerner_fixed = "fixed_firms", gross_fixed = "gross_fixed_firms")

p <- fread("panel.csv", colClasses = c(sic = "character"))
specs <- CJ(digits = 2:3, outcome = c("launches", "top"), measure = names(COUNT), lag = 0:1)
points <- list()
out <- rbindlist(lapply(seq_len(nrow(specs)), function(i) {
	s <- specs[i]
	d <- p[digits == s$digits]
	d[, c := ifelse(get(COUNT[s$measure]) >= FIRMS, 1 - get(s$measure), NA)]
	if (s$lag == 1) d <- merge(d[, !"c"], d[, .(sic, year = year + 1, c)], by = c("sic", "year"))
	d <- d[year %in% YEARS & !is.na(c) & senders > 0 & !substr(sic, 1, 2) %in% 60:67]
	if (s$outcome == "top") d <- d[scored > 0]
	d <- d[, if (sum(launches) >= LAUNCHES) .SD, by = sic]
	d[, y := get(s$outcome)]
	m <- fepois(y ~ c + I(c^2) | sic + year, d, offset = ~log(senders), cluster = ~sic)
	if (s$outcome == "launches" && s$measure %in% c("lerner", "gross", "lerner_fixed", "gross_fixed") && s$lag == 0) {
		fe <- fixef(m)
		points[[length(points) + 1]] <<- d[, .(digits, measure = s$measure, sic, year, c, launches, senders, adjusted = y / (senders * exp(fe$sic[sic] + fe$year[as.character(year)])))]
	}
	b <- coef(m)
	V <- vcov(m)
	df <- length(unique(d$sic)) - 1
	ends <- range(d$c)
	slope <- b[1] + 2 * b[2] * ends
	slope_se <- sqrt(V[1, 1] + 4 * ends^2 * V[2, 2] + 4 * ends * V[1, 2])
	turn <- -b[1] / (2 * b[2])
	g <- c(-1 / (2 * b[2]), b[1] / (2 * b[2]^2))
	brk <- if (turn > quantile(d$c, 0.1) && turn < quantile(d$c, 0.9)) turn else median(d$c)
	two <- coeftable(fepois(y ~ pmin(c - brk, 0) + pmax(c - brk, 0) | sic + year, d, offset = ~log(senders), cluster = ~sic))
	lin <- coeftable(fepois(y ~ c | sic + year, d, offset = ~log(senders), cluster = ~sic))
	data.table(s, n = nrow(d), industries = df + 1, total = sum(d$y),
		b1 = b[1], se1 = sqrt(V[1, 1]), b2 = b[2], se2 = sqrt(V[2, 2]), lo = ends[1], hi = ends[2],
		slope_lo = slope[1], p_lo = pt(slope[1] / slope_se[1], df, lower.tail = FALSE),
		slope_hi = slope[2], p_hi = pt(slope[2] / slope_se[2], df),
		p_u = max(pt(slope[1] / slope_se[1], df, lower.tail = FALSE), pt(slope[2] / slope_se[2], df)),
		turn = turn, turn_se = sqrt(drop(g %*% V %*% g)),
		brk = brk, left = two[1, 1], p_left = two[1, 4], right = two[2, 1], p_right = two[2, 4],
		linear = lin[1, 1], linear_se = lin[1, 2])
}))
fwrite(rbindlist(points), "points.csv")
fwrite(out[, lapply(.SD, function(x) if (is.double(x)) signif(x, 4) else x)], "estimates.csv")
print(out[, .(digits, outcome, measure, lag, n, industries, b1 = round(b1, 2), b2 = round(b2, 2), turn = round(turn, 2), p_u = round(p_u, 3), linear = round(linear, 2), t = round(linear / linear_se, 2))])
