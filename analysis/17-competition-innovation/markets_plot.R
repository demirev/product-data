library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank(),
	axis.title = element_text(face = "bold"), plot.background = element_rect(fill = "white", colour = NA),
	plot.caption = element_text(hjust = 0, colour = "grey40"), strip.text = element_text(face = "bold", hjust = 0),
	panel.spacing = unit(1.5, "lines")
))
BINS <- 15

d <- fread("markets_points.csv")
e <- fread("markets_estimates.csv")[outcome == "launches_inc" & measure == "subst" & effects == "market"]
# Rates are shown relative to the fitted rate at the median competition
d <- merge(d, e[, .(level, b1, b2, p_u)], by = "level")
d[, mid := median(c), by = level]
d[, rate := adjusted / exp(b1 * mid + b2 * mid^2)]
d[, panel := sprintf("%d markets, %d market-years\ninverted-U test p = %.3f", level, .N, p_u), by = level]
d[, panel := factor(panel, unique(panel[order(level)]))]
curve <- d[, .(c = seq(min(c), max(c), length.out = 200)), by = .(panel, b1, b2, mid)]
curve[, rate := exp(b1 * (c - mid) + b2 * (c^2 - mid^2))]
d[, bin := cut(c, unique(quantile(c, 0:BINS / BINS)), include.lowest = TRUE), by = panel]
# Bin means weighted by incumbents, the exposure of the regression
b <- d[, .(c = weighted.mean(c, incumbents), rate = weighted.mean(rate, incumbents)), by = .(panel, bin)]

ggplot(d, aes(c, rate)) +
	geom_point(aes(size = incumbents), colour = "grey70", alpha = 0.4, shape = 16) +
	geom_line(data = curve, colour = "#eb6834", linewidth = 0.9) +
	geom_point(data = b, colour = "#2a78d6", size = 2.4) +
	facet_wrap(~panel, scales = "free_x") +
	scale_size_area(max_size = 4, guide = "none") +
	coord_cartesian(ylim = c(0, quantile(d$rate, 0.98))) +
	labs(x = "Substitutability: mean similarity of product descriptions between senders, previous three years", y = "Launches per incumbent sender, net of market and year effects",
		title = "Product launches and substitutability across need-space markets, 2014 to 2025",
		subtitle = "Rate relative to the fitted rate at median substitutability",
		caption = paste(
			"Markets: need clusters at three levels of detail. Incumbents: senders with a launch in the market in the previous three years.",
			"Grey: market-years, sized by the number of incumbents. Blue: means over quantile bins of substitutability, weighted by incumbents.",
			"Orange: Poisson regression with market and year effects and a quadratic in substitutability; the p-value is the Lind and Mehlum test.", sep = "\n"))
ggsave("markets.png", width = 13, height = 5.2, dpi = 150, device = ragg::agg_png)
