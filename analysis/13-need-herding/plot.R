library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

cols <- c("0.3" = "#2a78d6", "0.4" = "#eb6834", "0.5" = "#1baf7a")
theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), panel.grid.major.x = element_blank(),
	legend.position = "top", plot.background = element_rect(fill = "white", colour = NA)
))
one <- geom_hline(yintercept = 1, colour = "grey60", linewidth = 0.4)

g <- fread("gap.csv")
total <- g[, .(rate = sum(close) / sum(pairs)), by = radius]
# Weekly bins for the first three years, 13-week bins for all gaps up to fifteen years
long <- rbind(
	g[gap < 3 * 364, .(panel = "First three years, weekly bins", years = (gap + 3.5) / 364, pairs, close, radius)],
	g[gap < 15 * 364, .(panel = "All gaps, 13-week bins", years = (gap %/% 91 * 91 + 45.5) / 364, pairs, close, radius)]
)[, .(pairs = sum(pairs), close = sum(close)), by = .(panel, radius, years)]
long <- long[total, on = "radius"][, ratio := close / pairs / rate]
long[, panel := factor(panel, unique(panel))]
ggplot(long, aes(years, ratio, colour = factor(radius))) +
	one +
	geom_line(linewidth = 0.6) +
	facet_wrap(~panel, scales = "free_x") +
	scale_colour_manual(values = cols, name = "Radius (cosine distance)") +
	scale_x_continuous(breaks = 0:15) +
	labs(x = "Years between the two launches", y = "Share of pairs within the radius, relative to all pairs",
		caption = sprintf("%s launches with a need, placed by their first need; pairs of launches from different senders.\nA flat line at 1: needs and dates unrelated.", format(fread("index.csv")[radius == radius[1], sum(n)], big.mark = ",")))
ggsave("gap.png", width = 12, height = 4.5, dpi = 150)

# The baseline of 2011 is 2010 alone, with about 100 launches a quarter
i <- fread("index.csv")[quarter >= "2012-01-01"]
i[, panel := sprintf("Radius %.1f", radius)]
ggplot(i, aes(quarter)) +
	one +
	geom_ribbon(aes(ymin = null_4q_lo, ymax = null_4q_hi), fill = "#2a78d6", alpha = 0.2) +
	geom_line(aes(y = index), colour = "#eb6834", linewidth = 0.3, alpha = 0.45) +
	geom_line(aes(y = index_4q), colour = "#eb6834", linewidth = 0.8) +
	facet_wrap(~panel) +
	labs(x = NULL, y = "Herding index",
		caption = paste("Herding index: share of same-quarter pairs of launches within the radius, over the share for pairs with a launch of the same season one to three years earlier.",
			"Thin line: quarterly. Thick line: mean of the quarter and the three before it. Band: 95% of that mean when dates are shuffled.", sep = "\n"))
ggsave("index.png", width = 12, height = 4.5, dpi = 150)

# Launches in the quarter and the three before it, over the number expected from the baseline shares
k <- fread("clusters.csv")
setkey(k, level, cluster, quarter)
k[, total := sum(n), by = .(level, quarter)]
k[, excess := frollsum(n, 4) / frollsum(total * baseline, 4), by = .(level, cluster)]
k <- k[quarter >= "2012-01-01"]
for (lv in c(32, 64)) {
	d <- k[level == lv]
	d[, name := sub("^(.)", "\\U\\1", name, perl = TRUE)]
	peak <- d[, .(at = quarter[which.max(excess)]), by = .(cluster, name)][order(-at)]
	d[, row := factor(cluster, peak$cluster, peak$name)]
	ggplot(d, aes(quarter, row, fill = pmin(pmax(excess, 0.5), 2))) +
		geom_tile(colour = "white", linewidth = 0.2) +
		scale_fill_gradient2(low = "#1757ac", mid = "#efefef", high = "#dc3c3d", na.value = "white", midpoint = 1, transform = "log2",
			limits = c(0.5, 2), breaks = c(0.5, 0.71, 1, 1.41, 2), labels = c("half or less", "0.7", "1", "1.4", "double or more"), name = "Share of launches\nover baseline share") +
		scale_x_datetime(expand = c(0, 0), date_breaks = "2 years", date_labels = "%Y") +
		labs(x = NULL, y = NULL, caption = paste(sprintf("Need clusters (%d), ordered by the quarter of their largest excess. Each cell: the cluster's share of launches in the quarter and the three before it,", lv),
			"over its share in the same quarters one to three years earlier. White: no launches in either.", sep = "\n")) +
		theme(panel.grid = element_blank(), legend.position = "right", legend.key.height = unit(1.1, "cm"))
	ggsave(if (lv == 32) "heatmap.png" else sprintf("heatmap_%d.png", lv), width = 13, height = 1.5 + 0.2 * lv, dpi = 150)
}
