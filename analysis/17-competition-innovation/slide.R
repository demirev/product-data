# Slide figures: isolation of launches against R&D intensity (left) and the volatility of
# the launching stock (right), over four-digit SIC industries with at least MIN launches.
# R&D intensity is that of the sender's four-digit industry, or in the _firm files the
# sender's own (rd_firm of 18-isolation-vs-differentiation, capped at 100%).
#
# slide_industries[_firm].png: one point per industry, mean isolation against mean R&D
# intensity and against geometric mean volatility, with a least-squares fit weighted by
# launches.
# slide_launches[_firm].png: the launches of the same industries, means over BINS quantile
# bins of the regressor, with the launch-level least-squares fit; standard errors clustered
# by industry.
#
# Samples and measures as in isolation_rd.R (R&D) and isolation.R (volatility).
#
#     Rscript slide.R
library(data.table)
library(fixest)
library(ggplot2)
library(patchwork)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
MIN <- 40
BINS <- 20

iso <- unique(setnames(as.data.table(arrow::read_parquet("../09-need-expansion/launches.parquet", col_select = c("id", "date", "isolation_other"))), "isolation_other", "isolation"), by = "id")

e <- merge(as.data.table(arrow::read_parquet("launch_sic.parquet")), iso, by = "id")[!is.na(isolation)][, year := year(date)][year %in% 2012:2025 & !substr(sic, 1, 2) %in% 60:67]
l <- fread("lerner.csv", colClasses = c(sic = "character"))[digits == 4 & firms >= 5 & gross_firms >= 5, .(ind = sic, year, x = 100 * rd)]
r <- merge(e[, .(year, isolation, ind = sic)], l, by = c("ind", "year"))
rf <- merge(e[, .(id, isolation, ind = sic)], as.data.table(arrow::read_parquet("../18-isolation-vs-differentiation/launches.parquet", col_select = c("id", "rd_firm"))), by = "id")[!is.na(rd_firm)][, x := 100 * pmin(rd_firm, 1)]

v <- as.data.table(arrow::read_parquet("../16-launch-value/launches.parquet", col_select = c("id", "stock", "date", "s_e", "value")))[!is.na(value)]
sic <- unique(fread("../../data/sec/sic.csv")[!is.na(sic)], by = "cik")[, .(stock = sprintf("%010d", cik), ind = sprintf("%04d", sic))]
s <- merge(merge(v, iso[, .(id, isolation)], by = "id"), sic, by = "stock")[!is.na(isolation) & ind != "0000"][, x := 100 * s_e]

# Volatility enters in logs, R&D intensity in levels
sides <- list(rd = list(d = r, log = FALSE, title = "R&D intensity of the industry", x = "R&D over revenue (%)"),
	rd_firm = list(d = rf, log = FALSE, title = "R&D intensity of the firm", x = "R&D over revenue (%)"),
	vol = list(d = s, log = TRUE, title = "Volatility of the launching stock", x = "Daily volatility (%)"))
for (k in names(sides)) {
	d <- sides[[k]]$d
	d[, lx := if (sides[[k]]$log) log(x) else x]
	ind <- d[, .(n = .N, lx = mean(lx), isolation = mean(isolation)), by = ind][n >= MIN]
	sides[[k]]$ind <- ind
	keep <- ind$ind
	sides[[k]]$launches <- d[ind %in% keep]
	sides[[k]]$fit_ind <- coef(summary(lm(isolation ~ lx, ind, weights = n)))["lx", ]
	sides[[k]]$fit_launch <- coeftable(feols(isolation ~ lx, sides[[k]]$launches, cluster = ~ind))["lx", ]
}

theme_set(theme_minimal(base_size = 15) + theme(
	panel.grid.minor = element_blank(), axis.title = element_text(face = "bold"), legend.position = "none",
	plot.background = element_rect(fill = "white", colour = NA), plot.title = element_text(face = "bold"),
	plot.subtitle = element_text(colour = "grey35")
))
ticks <- c(0.5, 1, 1.5, 2, 3, 4, 6)

industries <- lapply(sides, function(p) ggplot(p$ind, aes(lx, isolation)) +
	geom_smooth(aes(weight = n), method = "lm", formula = y ~ x, se = FALSE, colour = "#eb6834", linewidth = 1) +
	geom_point(aes(size = n), colour = "#2a78d6", alpha = 0.6, shape = 16) +
	ggrepel::geom_text_repel(aes(label = ind), size = 3.2, colour = "grey40", seed = 1, max.overlaps = 30) +
	scale_size_area(max_size = 10) + scale_x_continuous(breaks = if (p$log) log(ticks) else waiver(), labels = if (p$log) ticks else waiver()) +
	labs(title = p$title, x = p$x, y = "Mean isolation",
		subtitle = sprintf("%d industries, %s launches; t = %.1f", nrow(p$ind), format(sum(p$ind$n), big.mark = ","), p$fit_ind[3])))
for (k in c("rd", "rd_firm")) {
	print(industries[[k]] + industries$vol)
	ggsave(sprintf("slide_industries%s.png", sub("rd", "", k)), width = 14, height = 7, dpi = 150, device = ragg::agg_png)
}

launches <- lapply(sides, function(p) {
	b <- p$launches[, bin := cut(lx, unique(quantile(lx, 0:BINS / BINS)), include.lowest = TRUE)][, .(lx = mean(lx), isolation = mean(isolation)), by = bin]
	ggplot(b, aes(lx, isolation)) +
		geom_line(data = data.table(lx = range(b$lx))[, isolation := mean(p$launches$isolation) + p$fit_launch[1] * (lx - mean(p$launches$lx))], colour = "#eb6834", linewidth = 1) +
		geom_point(colour = "#2a78d6", size = 3) +
		scale_x_continuous(breaks = if (p$log) log(ticks) else waiver(), labels = if (p$log) ticks else waiver()) +
		labs(title = p$title, x = p$x, y = "Isolation",
			subtitle = sprintf("%s launches in %d industries, means over %d bins; t = %.1f", format(nrow(p$launches), big.mark = ","), nrow(p$ind), nrow(b), p$fit_launch[3]))
})
for (k in c("rd", "rd_firm")) {
	print(launches[[k]] + launches$vol)
	ggsave(sprintf("slide_launches%s.png", sub("rd", "", k)), width = 14, height = 7, dpi = 150, device = ragg::agg_png)
}
