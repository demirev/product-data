# Isolation of launches in need space against the competition of the sender's industry
# -> isolation_competition.csv, isolation_competition.png.
#
# Launches are those of launch_sic.parquet with an isolation in
# 09-need-expansion/launches.parquet (`isolation_other`: mean cosine distance to the 5
# nearest launches of other senders dated in earlier calendar years), dated in YEARS,
# outside finance, insurance and real estate (SIC 60 to 67). A launch takes the competition
# of its sender's two- or three-digit industry in its calendar year, where at least
# MIN_FIRMS filers or stocks are behind the measure: 1 minus a margin of lerner.csv
# (`lerner` operating, `gross`, and the two over a fixed set of filers), or the mean or
# median idiosyncratic volatility of volatility.csv.
#
# isolation_competition.csv: one least-squares regression of isolation on competition per
# level, measure and set of effects (year; industry and year; sender and year), standard
# errors clustered by industry: digits, measure, effects, n, industries, sd (of competition
# net of the same effects), b, se, t, per_sd (b times sd).
#
# isolation_competition.png: top, three-digit industries with at least MIN_LAUNCHES
# launches, mean isolation against mean competition by operating and by gross margin, with
# a fit weighted by launches; bottom, per_sd with its 95% interval for every regression.
#
#     Rscript isolation_competition.R
library(data.table)
library(fixest)
library(ggplot2)
library(patchwork)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
YEARS <- 2012:2025
MIN_FIRMS <- 5
MIN_LAUNCHES <- 100
COUNT <- c(lerner = "firms", gross = "gross_firms", lerner_fixed = "fixed_firms", gross_fixed = "gross_fixed_firms", vol = "stocks", vol_median = "stocks")
NAMES <- c(lerner = "Operating margin", gross = "Gross margin", lerner_fixed = "Operating margin, fixed set", gross_fixed = "Gross margin, fixed set",
	vol = "Volatility, mean", vol_median = "Volatility, median")
EFFECTS <- c(year = "Year", "sic + year" = "Industry and year", "sender + year" = "Sender and year")

e <- merge(as.data.table(arrow::read_parquet("launch_sic.parquet")),
	unique(setnames(as.data.table(arrow::read_parquet("../09-need-expansion/launches.parquet", col_select = c("id", "date", "isolation_other"))), "isolation_other", "isolation"), by = "id"), by = "id")
e <- e[!is.na(isolation)][, year := year(date)][year %in% YEARS & !substr(sic, 1, 2) %in% 60:67]
cat(nrow(e), "launches of", uniqueN(e$sender), "senders\n")
l <- fread("lerner.csv", colClasses = c(sic = "character"))
v <- fread("volatility.csv", colClasses = c(sic = "character"))

data <- list()
out <- rbindlist(lapply(2:3, function(dg) rbindlist(lapply(names(COUNT), function(m) {
	src <- if (startsWith(m, "vol")) v else l
	s <- src[digits == dg & get(COUNT[m]) >= MIN_FIRMS, .(ind = sic, year, c = if (startsWith(m, "vol")) get(m) else 1 - get(m))]
	d <- merge(e[, .(sender, year, isolation, ind = substr(sic, 1, dg))], s, by = c("ind", "year"))
	if (dg == 3 && m %in% c("lerner", "gross")) data[[m]] <<- d[, measure := m]
	rbindlist(lapply(names(EFFECTS), function(fe) {
		f <- sub("sic", "ind", fe)
		ct <- coeftable(feols(as.formula(paste("isolation ~ c |", f)), d, cluster = ~ind))[1, ]
		sdw <- sd(resid(feols(as.formula(paste("c ~ 1 |", f)), d)))
		data.table(digits = dg, measure = m, effects = fe, n = nrow(d), industries = uniqueN(d$ind), sd = sdw, b = ct[1], se = ct[2], t = ct[3], per_sd = ct[1] * sdw)
	}))
}))))
fwrite(out[, lapply(.SD, function(x) if (is.double(x)) signif(x, 4) else x)], "isolation_competition.csv")
print(out[, .(digits, measure, effects, n, industries, b = signif(b, 3), t = round(t, 2), per_sd = round(per_sd, 4))])

theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), axis.title = element_text(face = "bold"), legend.position = "top", legend.title = element_blank(),
	plot.background = element_rect(fill = "white", colour = NA), plot.caption = element_text(hjust = 0, colour = "grey40"),
	strip.text = element_text(face = "bold", hjust = 0), panel.spacing = unit(1.5, "lines")
))
ind <- rbindlist(data)[, .(n = .N, c = mean(c), isolation = mean(isolation)), by = .(measure, ind)][n >= MIN_LAUNCHES]
ind[, panel := sprintf("Competition by %s: %d industries, weighted correlation %.2f", tolower(NAMES[measure]), .N, cov.wt(cbind(c, isolation), wt = n, cor = TRUE)$cor[1, 2]), by = measure]
ind[, panel := factor(panel, unique(panel[order(measure != "lerner")]))]
top <- ggplot(ind, aes(c, isolation)) +
	geom_smooth(aes(weight = n), method = "lm", formula = y ~ x, se = FALSE, colour = "#eb6834", linewidth = 0.8) +
	geom_point(aes(size = n), colour = "#2a78d6", alpha = 0.6, shape = 16) +
	ggrepel::geom_text_repel(aes(label = ind), size = 3, colour = "grey30", seed = 1, max.overlaps = 30) +
	facet_wrap(~panel, scales = "free_x") +
	scale_size_area(max_size = 9, name = "Launches") +
	labs(x = "Competition: 1 minus the industry's mean margin, mean over years", y = "Mean isolation",
		title = sprintf("Three-digit SIC industries with at least %d launches", MIN_LAUNCHES))

out[, `:=`(measure = factor(NAMES[measure], rev(NAMES)), effects = factor(EFFECTS[effects], EFFECTS), level = factor(digits, 2:3, c("Two-digit SIC", "Three-digit SIC")))]
bottom <- ggplot(out, aes(per_sd, measure, colour = effects)) +
	geom_vline(xintercept = 0, colour = "grey50") +
	geom_pointrange(aes(xmin = per_sd - 1.96 * se * sd, xmax = per_sd + 1.96 * se * sd), position = position_dodge(width = 0.6), size = 0.3) +
	facet_wrap(~level) +
	scale_colour_manual(values = c("#2a78d6", "#eb6834", "#3a9e5f")) +
	labs(x = "Change in isolation with one standard deviation of competition, net of the same effects", y = NULL,
		title = "Launch-level regressions of isolation on competition, by the effects removed")

top / bottom + plot_layout(heights = c(1.3, 1)) +
	plot_annotation(
		title = "Isolation of launches in need space and competition in the sender's industry",
		subtitle = sprintf("%s launches of %s SEC-registered operating companies, %d to %d, finance left out",
			format(nrow(e), big.mark = ","), format(uniqueN(e$sender), big.mark = ","), min(YEARS), max(YEARS)),
		caption = paste(
			"Isolation: mean cosine distance of the launch's first need to the 5 nearest launches of other senders in earlier calendar years (09-need-expansion). Higher is emptier.",
			"Competition: 1 minus the mean operating or gross margin of the industry's SEC filers in the year (lerner.csv), or the mean or median",
			"idiosyncratic volatility of its listed stocks (volatility.csv). Fixed set: filers with the margin in every year of 2011 to 2025.",
			"Labels are three-digit SIC codes. Intervals: 95%, standard errors clustered by industry.", sep = "\n"),
		theme = theme(plot.title = element_text(face = "bold", size = 14)))
ggsave("isolation_competition.png", width = 13, height = 12, dpi = 150, device = ragg::agg_png)
