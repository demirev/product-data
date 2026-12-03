# Isolation of launches in need space against the volatility of the launching stock
# -> isolation.png, isolation_slopes.csv.
#
# Launches are the valued launches of 16-launch-value/launches.parquet with an isolation in
# 09-need-expansion/launches.parquet (`isolation_other`: mean cosine distance to the 5
# nearest launches of other senders dated in earlier calendar years). Volatility is the
# launch's `s_e`: the standard deviation of the stock's daily return over the market in the
# stock-year, net of launch-day variance, in percent. SIC is the filer's current code from
# data/sec/sic.csv.
#
# isolation_slopes.csv: coefficient of isolation on log volatility, launch-level least
# squares with standard errors clustered by stock, under each set of effects: spec, n, b,
# se, t. The bottom row of the figure shows the same regressions as binned scatters: both
# variables net of the effects plus their means, means over BINS quantile bins of
# volatility, and the fitted line. The top panel holds four-digit industries with at least
# MIN launches.
#
#     Rscript isolation.R
library(data.table)
library(fixest)
library(ggplot2)
library(patchwork)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
BINS <- 20
MIN <- 40

v <- as.data.table(arrow::read_parquet("../16-launch-value/launches.parquet", col_select = c("id", "stock", "date", "s_e", "value")))[!is.na(value)]
e <- unique(setnames(as.data.table(arrow::read_parquet("../09-need-expansion/launches.parquet", col_select = c("id", "isolation_other"))), "isolation_other", "isolation"), by = "id")
sic <- unique(fread("../../data/sec/sic.csv")[!is.na(sic)], by = "cik")[, .(stock = sprintf("%010d", cik), sic4 = sprintf("%04d", sic))]
d <- merge(merge(v, e, by = "id"), sic, by = "stock", all.x = TRUE)[!is.na(isolation) & !is.na(sic4) & sic4 != "0000"]
d[, `:=`(year = year(date), lv = log(100 * s_e), sic2 = substr(sic4, 1, 2))]
cat(nrow(d), "launches of", uniqueN(d$stock), "stocks in", uniqueN(d$sic4), "four-digit industries\n")

specs <- list("No effects" = ~1, "Year" = ~year, "Two-digit SIC by year" = ~sic2^year, "Four-digit SIC by year" = ~sic4^year, "Stock and year" = ~stock + year)
slopes <- rbindlist(lapply(names(specs), function(k) {
	f <- if (k == "No effects") isolation ~ lv else as.formula(paste("isolation ~ lv |", as.character(specs[[k]])[2]))
	m <- feols(f, d, cluster = ~stock)
	ct <- coeftable(m)["lv", ]
	data.table(spec = k, n = nobs(m), b = ct[1], se = ct[2], t = ct[3])
}))
fwrite(slopes[, lapply(.SD, function(x) if (is.double(x)) signif(x, 4) else x)], "isolation_slopes.csv")
print(slopes)

bins <- rbindlist(lapply(names(specs), function(k) {
	r <- if (k == "No effects") d[, .(lv = lv - mean(lv), isolation = isolation - mean(isolation))] else as.data.table(demean(d[, .(lv, isolation)], d[, all.vars(specs[[k]]), with = FALSE]))
	r[, `:=`(lv = lv + mean(d$lv), isolation = isolation + mean(d$isolation))]
	r[, bin := cut(lv, unique(quantile(lv, 0:BINS / BINS)), include.lowest = TRUE)]
	r[, .(lv = mean(lv), isolation = mean(isolation)), by = bin][, spec := k]
}))
s <- slopes[, .(spec, b, label = sprintf("%s\nslope %.3f (t = %.1f)", spec, b, t))]
bins <- merge(bins, s, by = "spec")
bins[, label := factor(label, s$label)]
line <- bins[, .(lv = range(lv)), by = .(label, b)][, isolation := mean(d$isolation) + b * (lv - mean(d$lv))]

theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), axis.title = element_text(face = "bold"),
	plot.background = element_rect(fill = "white", colour = NA), plot.caption = element_text(hjust = 0, colour = "grey40"),
	strip.text = element_text(face = "bold", hjust = 0), panel.spacing = unit(1.2, "lines")
))
ticks <- c(0.5, 1, 1.5, 2, 3, 4, 6)

ind <- d[, .(n = .N, stocks = uniqueN(stock), vol = exp(mean(lv)), isolation = mean(isolation)), by = sic4][n >= MIN]
top <- ggplot(ind, aes(vol, isolation)) +
	geom_smooth(aes(weight = n), method = "lm", formula = y ~ x, se = FALSE, colour = "#eb6834", linewidth = 0.8) +
	geom_point(aes(size = n), colour = "#2a78d6", alpha = 0.6, shape = 16) +
	ggrepel::geom_text_repel(aes(label = sic4), size = 3, colour = "grey30", seed = 1, max.overlaps = 30) +
	scale_x_log10(breaks = ticks) +
	scale_size_area(max_size = 9, name = "Launches") +
	labs(x = "Geometric mean daily volatility of the launching stocks (%)", y = "Mean isolation",
		title = sprintf("Four-digit SIC industries with at least %d launches (%d industries)", MIN, nrow(ind)))
bottom <- ggplot(bins, aes(exp(lv), isolation)) +
	geom_line(data = line, colour = "#eb6834", linewidth = 0.8) +
	geom_point(colour = "#2a78d6", size = 2) +
	facet_wrap(~label, nrow = 1) +
	scale_x_log10(breaks = ticks) +
	labs(x = "Daily volatility of the launching stock (%), net of the effects", y = "Isolation, net of the effects",
		title = sprintf("Launches, means over %d bins of volatility, under each set of effects", BINS))

top / bottom + plot_layout(heights = c(1.6, 1)) +
	plot_annotation(
		title = "Isolation of launches in need space and volatility of the launching stock",
		subtitle = sprintf("%s valued launches of %d listed senders, 2010 to 2026", format(nrow(d), big.mark = ","), uniqueN(d$stock)),
		caption = paste(
			"Isolation: mean cosine distance of the launch's first need to the 5 nearest launches of other senders in earlier calendar years (09-need-expansion). Higher is emptier.",
			"Volatility: standard deviation of the stock's daily return over the market in the stock-year, net of launch days (16-launch-value).",
			"Labels are four-digit SIC codes. Slopes: least squares of isolation on log volatility, standard errors clustered by stock.", sep = "\n"),
		theme = theme(plot.title = element_text(face = "bold", size = 14)))
ggsave("isolation.png", width = 13, height = 10, dpi = 150, device = ragg::agg_png)
