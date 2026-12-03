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

d <- fread("points.csv", colClasses = c(sic = "character"))[digits == 3]
e <- fread("estimates.csv")[outcome == "launches" & lag == 0 & digits == 3]
# Rates are shown relative to the fitted rate at the median competition
d <- merge(d, e[, .(measure, b1, b2, p_u)], by = "measure")
d[, mid := median(c), by = measure]
d[, rate := adjusted / exp(b1 * mid + b2 * mid^2)]
d[, measure := factor(measure, c("lerner", "lerner_fixed", "gross", "gross_fixed"),
	c("Operating margin, all filers", "Operating margin, fixed set of filers", "Gross margin, all filers", "Gross margin, fixed set of filers"))]
d[, panel := sprintf("%s: %d industries, %d industry-years\ninverted-U test p = %.3f", measure, uniqueN(sic), .N, p_u), by = measure]
d[, panel := factor(panel, unique(panel[order(measure)]))]
curve <- d[, .(c = seq(min(c), max(c), length.out = 200)), by = .(panel, b1, b2, mid)]
curve[, rate := exp(b1 * (c - mid) + b2 * (c^2 - mid^2))]
d[, bin := cut(c, unique(quantile(c, 0:BINS / BINS)), include.lowest = TRUE), by = panel]
# Bin means weighted by senders, the exposure of the regression
b <- d[, .(c = weighted.mean(c, senders), rate = weighted.mean(rate, senders)), by = .(panel, bin)]

ggplot(d, aes(c, rate)) +
	geom_point(aes(size = senders), colour = "grey70", alpha = 0.5, shape = 16) +
	geom_line(data = curve, colour = "#eb6834", linewidth = 0.9) +
	geom_point(data = b, colour = "#2a78d6", size = 2.4) +
	facet_wrap(~panel, scales = "free_x") +
	scale_size_area(max_size = 5, guide = "none") +
	coord_cartesian(ylim = c(0, quantile(d$rate, 0.98))) +
	labs(x = "Competition: 1 minus the industry's mean margin", y = "Launches per sender, net of industry and year effects",
		title = "Product launches and competition across three-digit SIC industries, 2011 to 2025",
		subtitle = "Rate relative to the fitted rate at median competition",
		caption = paste(
			"Grey: industry-years, sized by the number of senders. Blue: means over quantile bins of competition, weighted by senders.",
			"Orange: Poisson regression with industry and year effects and a quadratic in competition; the p-value is the Lind and Mehlum test.",
			"Margins: operating income or gross profit over revenue of SEC filers, limited to -1 to 1. Fixed set: filers with the margin in every year.",
			"Senders: SEC-registered operating companies on PR Newswire.", sep = "\n"))
ggsave("launches.png", width = 11, height = 9, dpi = 150, device = ragg::agg_png)
