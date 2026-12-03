library(data.table)
library(ggplot2)
pdf(NULL)

# Entrants of each technology wave against the random-mention benchmark of senders.py.
#
# Drawn once for all releases and once for the launch variant (files suffixed _launch), in which a sender enters
# with its first matching product launch. Reads the time sheet of by_technology.xlsx (peak month +/- 6 months). Values over a whole wave are the periods'
# values averaged with the weights each metric was computed over: senders, senders with a known listing status for
# the public share, and senders past their first month in the corpus for the percentile of returning senders.
#
# Outputs:
#   newcomers.png       share of entrants whose entry month is their first month in the corpus, observed and benchmark
#   established.png     share public and mean percentile of prior releases among returning senders, observed and benchmark
#   excess_periods.png  observed minus benchmark of the same three metrics, by technology and period
#   newcomers_launch.png, established_launch.png, excess_periods_launch.png
#
#   Rscript plot.R

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
metrics <- c(
	pct_first_month_in_corpus = "Entering in first month in corpus (%)",
	pct_public = "Publicly listed (%)",
	releases_prior_rank_mean_returning = "Prior releases, percentile among active senders\n(returning senders)"
)
cols <- c(observed = "#2a78d6", benchmark = "grey55")
source_labels <- c(observed = "Observed entrants", benchmark = "Random-mention benchmark")
theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), panel.grid.major.y = element_blank(),
	legend.position = "top", legend.title = element_blank(),
	plot.background = element_rect(fill = "white", colour = NA)
))
dumbbell <- function(x) ggplot(x, aes(y = technology)) +
	geom_segment(aes(x = benchmark, xend = observed, yend = technology), colour = "grey75", linewidth = 1.2) +
	geom_point(aes(x = benchmark, colour = "benchmark"), size = 3) +
	geom_point(aes(x = observed, colour = "observed"), size = 3) +
	geom_text(aes(x = observed, label = sprintf("%.0f", observed), hjust = fifelse(observed > benchmark, -0.7, 1.7)), size = 3, colour = "grey20") +
	geom_text(aes(x = benchmark, label = sprintf("%.0f", benchmark), hjust = fifelse(observed > benchmark, 1.7, -0.7)), size = 3, colour = "grey45") +
	scale_colour_manual(values = cols, labels = source_labels, breaks = names(cols)) +
	scale_x_continuous(expand = expansion(mult = 0.12))

for (suffix in c("", "_launch")) {
	unit <- if (suffix == "") "release" else "product launch"
	d <- as.data.table(readxl::read_excel(paste0("by_technology", suffix, ".xlsx"), sheet = "time"))[!grepl("^All", technology)]
	l <- rbindlist(lapply(names(metrics), function(k) rbindlist(lapply(c("observed", "benchmark"), function(src) {
		sfx <- if (src == "benchmark") "_benchmark" else ""
		col <- function(x) d[[paste0(x, sfx)]]
		w <- col("senders") * switch(k, pct_public = col("known_public"), releases_prior_rank_mean_returning = 100 - col("pct_first_month_in_corpus"), 100)
		data.table(technology = d$technology, period = d$period, metric = k, source = src, value = col(k), w = w)
	}))))
	whole <- l[!is.na(value), .(value = sum(value * w) / sum(w)), by = .(technology, metric, source)]
	whole <- dcast(whole, technology + metric ~ source)[, excess := observed - benchmark]

	caption <- paste(
		sprintf("PRNewswire, operating companies. A sender enters a wave in the month of its first matching %s.", unit),
		sprintf("Benchmark: every %s matches with that month's corpus-wide share of matching %ss, whoever the sender.", unit, unit), sep = "\n")

	x <- whole[metric == "pct_first_month_in_corpus"]
	x[, technology := factor(technology, technology[order(excess)])]
	ggsave(paste0("newcomers", suffix, ".png"), dumbbell(x) + labs(x = metrics[["pct_first_month_in_corpus"]], y = NULL, caption = caption), width = 8, height = 5.5, dpi = 150)

	x <- whole[metric != "pct_first_month_in_corpus"]
	x[, technology := factor(technology, x[metric == "pct_public"][order(-excess), technology])]
	x[, panel := factor(metrics[metric], metrics)]
	ggsave(paste0("established", suffix, ".png"), dumbbell(x) + facet_wrap(~panel, scales = "free_x") + labs(x = NULL, y = NULL, caption = caption), width = 11, height = 5.5, dpi = 150)

	h <- dcast(l, technology + period + metric ~ source)[, excess := observed - benchmark]
	h[, `:=`(technology = factor(technology, rev(unique(d$technology))), period = factor(period, c("early", "peak", "late")), panel = factor(metrics[metric], metrics))]
	p <- ggplot(h, aes(period, technology, fill = excess)) +
		geom_tile(colour = "white", linewidth = 1.5) +
		geom_text(aes(label = fifelse(is.na(excess), "", sub("^[+-]0$", "0", sprintf("%+.0f", excess)))), size = 3, colour = "grey15") +
		facet_wrap(~panel) +
		scale_fill_gradient2(low = "#eb6834", mid = "grey96", high = "#2a78d6", midpoint = 0, limits = c(-50, 50), oob = scales::squish, na.value = "white", name = "Observed minus benchmark, points") +
		scale_x_discrete(position = "top") +
		labs(x = NULL, y = NULL, caption = paste(caption, "Periods: before, within and after the peak month +/- 6 months. Blank: no entrants.", sep = "\n")) +
		theme(panel.grid = element_blank(), legend.position = "bottom", legend.title = element_text(size = 9), legend.key.width = unit(1.4, "cm"), legend.key.height = unit(0.3, "cm"))
	ggsave(paste0("excess_periods", suffix, ".png"), p, width = 11, height = 6, dpi = 150)
}
