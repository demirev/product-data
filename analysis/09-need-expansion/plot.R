library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

cols <- c("By date" = "#eb6834", "Dates shuffled" = "#2a78d6")
theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), panel.grid.major.x = element_blank(),
	legend.position = "top", legend.title = element_blank(),
	plot.background = element_rect(fill = "white", colour = NA)
))
zero <- geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4)

d <- fread("territory.csv")
d[, panel := sprintf("Radius %.1f", radius)]
caption <- sprintf("%s launches with a need, placed by their first need. New territory: no earlier launch within the radius (cosine distance).",
	format(d[radius == radius[1], sum(n)], big.mark = ","))

# The first two years are mostly new territory in any order and would flatten the rest
long <- melt(d[year >= 2012], id.vars = c("year", "panel"), measure.vars = c("new", "shuffled"), variable.name = "series")
long[, series := factor(series, c("new", "shuffled"), names(cols))]
ggplot(long, aes(year, value)) +
	geom_ribbon(data = d[year >= 2012], aes(year, ymin = shuffled_lo, ymax = shuffled_hi), inherit.aes = FALSE, fill = cols[["Dates shuffled"]], alpha = 0.2) +
	geom_line(aes(colour = series), linewidth = 0.6) +
	facet_wrap(~panel, scales = "free_y") +
	scale_colour_manual(values = cols) +
	scale_y_continuous(labels = scales::percent, limits = c(0, NA)) +
	labs(x = NULL, y = "Launches on new territory", caption = paste(caption, "Band: 95% of shuffles. 2010 and 2011 not shown.", sep = "\n"))
ggsave("territory.png", width = 12, height = 4.5, dpi = 150)

setkey(d, radius, year)
d[, excess := cumsum(n * (new - shuffled)), by = radius]
ggplot(d, aes(year, excess)) +
	zero +
	geom_line(colour = cols[["By date"]], linewidth = 0.6) +
	facet_wrap(~panel) +
	labs(x = NULL, y = "Cumulative new-territory launches, by date minus shuffled", caption = caption)
ggsave("territory_cumulative.png", width = 12, height = 4.5, dpi = 150)

i <- fread("isolation.csv")
long <- melt(i, id.vars = "year", measure.vars = list(value = c("area", "tail"), lo = c("area_lo", "tail_lo"), hi = c("area_hi", "tail_hi")), variable.name = "measure")
long[, measure := factor(measure, labels = c("Area between the diagonal and the percentile CDF", "Share above the stock's 90th percentile, minus 10%"))]
iso_caption <- "Isolation: mean cosine distance to the 5 nearest launches of earlier years. Percentile of each launch among the launches of earlier years."
ggplot(long, aes(year, value)) +
	zero +
	geom_ribbon(aes(ymin = lo, ymax = hi), fill = cols[["By date"]], alpha = 0.2) +
	geom_line(colour = cols[["By date"]], linewidth = 0.6) +
	facet_wrap(~measure) +
	labs(x = NULL, y = NULL, caption = paste(iso_caption, "Band: 95% bootstrap over senders.", sep = "\n"))
ggsave("isolation.png", width = 12, height = 4.5, dpi = 150)

ggplot(fread("curves.csv"), aes(percentile, cdf)) +
	geom_abline(colour = "grey60", linewidth = 0.4) +
	geom_line(colour = cols[["By date"]], linewidth = 0.6) +
	facet_wrap(~year, ncol = 5) +
	coord_equal() +
	scale_x_continuous(breaks = c(0, 0.5, 1)) +
	scale_y_continuous(breaks = c(0, 0.5, 1)) +
	labs(x = "Isolation percentile among earlier launches", y = "Share of the year's launches at or below", caption = paste(iso_caption, "A curve below the diagonal: the year's launches are more isolated than earlier launches are from each other.", sep = "\n"))
ggsave("curves.png", width = 10, height = 7, dpi = 150)
