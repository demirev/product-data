# Inverted-U tests of launches on idiosyncratic stock volatility in the panel of SIC
# industries and years -> volatility_estimates.csv, volatility.png.
#
# The x variable is a column of volatility.csv (`vol`, `vol_median`, or `vol_fixed` over a
# fixed set of stocks), merged with panel.csv by industry and year. The sample is the
# industry-years of YEARS with at least STOCKS stocks behind the measure, in industries with
# at least LAUNCHES launches over YEARS. With lag 1 the volatility is that of the previous
# year. Regressions and the columns of volatility_estimates.csv are those of estimate.R,
# with volatility in place of competition: Poisson regression of `launches` (or `top` on the
# years with scored launches) on volatility and its square, industry and year effects,
# log(senders) as offset, standard errors clustered by industry.
#
# volatility.png: three-digit industries, same-year volatility, `vol` and `vol_fixed`, for
# both outcomes. Points are industry-years at their rate net of the fitted industry and year
# effects, relative to the fitted rate at the median volatility.
#
#     Rscript volatility.R
library(data.table)
library(fixest)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
YEARS <- 2011:2025
STOCKS <- 5
LAUNCHES <- 100
BINS <- 15
COUNT <- c(vol = "stocks", vol_median = "stocks", vol_fixed = "fixed_stocks")

p <- merge(fread("panel.csv", colClasses = c(sic = "character"))[, .(digits, sic, year, senders, launches, scored, top)],
	fread("volatility.csv", colClasses = c(sic = "character")), by = c("digits", "sic", "year"))
specs <- CJ(digits = 2:3, outcome = c("launches", "top"), measure = names(COUNT), lag = 0:1)
points <- list()
out <- rbindlist(lapply(seq_len(nrow(specs)), function(i) {
	s <- specs[i]
	d <- p[digits == s$digits]
	d[, c := ifelse(get(COUNT[s$measure]) >= STOCKS, get(s$measure), NA)]
	if (s$lag == 1) d <- merge(d[, !"c"], d[, .(sic, year = year + 1, c)], by = c("sic", "year"))
	d <- d[year %in% YEARS & !is.na(c) & senders > 0]
	if (s$outcome == "top") d <- d[scored > 0]
	d <- d[, if (sum(launches) >= LAUNCHES) .SD, by = sic]
	d[, y := get(s$outcome)]
	m <- fepois(y ~ c + I(c^2) | sic + year, d, offset = ~log(senders), cluster = ~sic)
	b <- coef(m)
	V <- vcov(m)
	if (s$digits == 3 && s$measure != "vol_median" && s$lag == 0) {
		fe <- fixef(m)
		points[[length(points) + 1]] <<- d[, .(outcome = s$outcome, measure = s$measure, sic, year, c, senders,
			adjusted = y / (senders * exp(fe$sic[sic] + fe$year[as.character(year)])), b1 = b[1], b2 = b[2])]
	}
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
fwrite(out[, lapply(.SD, function(x) if (is.double(x)) signif(x, 4) else x)], "volatility_estimates.csv")
print(out[, .(digits, outcome, measure, lag, n, industries, total, b1 = round(b1, 3), b2 = round(b2, 3), turn = round(turn, 2), p_u = round(p_u, 3), linear = round(linear, 3), t = round(linear / linear_se, 2))])

theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank(),
	axis.title = element_text(face = "bold"), plot.background = element_rect(fill = "white", colour = NA),
	plot.caption = element_text(hjust = 0, colour = "grey40"), strip.text = element_text(face = "bold", hjust = 0),
	panel.spacing = unit(1.5, "lines")
))
d <- rbindlist(points)
d <- merge(d, out[digits == 3 & lag == 0, .(outcome, measure, p_u)], by = c("outcome", "measure"))
d[, mid := median(c), by = .(outcome, measure)]
d[, rate := adjusted / exp(b1 * mid + b2 * mid^2)]
d[, panel := sprintf("%s, %s: %d industries, %d industry-years\ninverted-U test p = %.3f",
	ifelse(outcome == "launches", "All launches", "Top-decile launches"), ifelse(measure == "vol", "all stocks", "fixed set of stocks"),
	uniqueN(sic), .N, p_u), by = .(outcome, measure)]
d[, panel := factor(panel, unique(panel[order(outcome, measure)]))]
curve <- d[, .(c = seq(min(c), max(c), length.out = 200)), by = .(panel, b1, b2, mid)]
curve[, rate := exp(b1 * (c - mid) + b2 * (c^2 - mid^2))]
d[, bin := cut(c, unique(quantile(c, 0:BINS / BINS)), include.lowest = TRUE), by = panel]
b <- d[, .(c = weighted.mean(c, senders), rate = weighted.mean(rate, senders)), by = .(panel, bin)]

ggplot(d, aes(c, rate)) +
	geom_point(aes(size = senders), colour = "grey70", alpha = 0.5, shape = 16) +
	geom_line(data = curve, colour = "#eb6834", linewidth = 0.9) +
	geom_point(data = b, colour = "#2a78d6", size = 2.4) +
	facet_wrap(~panel, scales = "free") +
	scale_size_area(max_size = 5, guide = "none") +
	labs(x = "Mean daily idiosyncratic volatility of the industry's stocks (%)", y = "Launches per sender, net of industry and year effects",
		title = "Product launches and stock volatility across three-digit SIC industries, 2011 to 2025",
		subtitle = "Rate relative to the fitted rate at median volatility",
		caption = paste(
			"Grey: industry-years, sized by the number of senders. Blue: means over quantile bins of volatility, weighted by senders.",
			"Orange: Poisson regression with industry and year effects and a quadratic in volatility; the p-value is the Lind and Mehlum test.",
			"Volatility: standard deviation of a stock's daily return net of its market-model fit, over the NYSE and Nasdaq stocks of SEC filers.",
			"Fixed set: stocks with a volatility in every year. Senders: SEC-registered operating companies on PR Newswire.", sep = "\n"))
ggsave("volatility.png", width = 11, height = 9, dpi = 150, device = ragg::agg_png)
