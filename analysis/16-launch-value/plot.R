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
blue <- "#2a78d6"
sizes <- c(small = "Small", mid = "Mid", large = "Large")
sample <- "Stocks of senders in SEC's current ticker list. Launch days within 3 trading days of an earnings release of the same stock are left out."

p <- melt(fread("profile.csv"), id.vars = c("event", "lag", "n"), variable.name = "measure")
p[, panel := factor(paste(measure, event), c("variance launch", "variance earnings", "volume launch", "volume earnings", "mean launch", "mean earnings"), c(
	"Squared return, launch days", "Squared return, earnings days", "Volume, launch days", "Volume, earnings days",
	"Mean return, launch days (basis points)", "Mean return, earnings days (basis points)"))]
ggplot(p, aes(lag, value)) +
	geom_hline(data = p[, .(y = if (measure[1] == "mean") 0 else 1), by = panel], aes(yintercept = y), colour = "grey60", linewidth = 0.4) +
	geom_line(colour = blue, linewidth = 0.8) +
	geom_point(colour = blue, size = 1.8) +
	facet_wrap(~panel, ncol = 2, scales = "free_y") +
	scale_x_continuous(breaks = -5:5) +
	labs(x = "Trading days from the event", y = NULL,
		title = "Returns and volume around launch days and earnings days",
		caption = paste("Returns are over the market (SPY). Squared return and volume are ratios to the stock's mean of the year.", sample, sep = "\n"))
ggsave("profile.png", width = 10, height = 8, dpi = 150, device = ragg::agg_png)

g <- fread("gamma.csv")[term != "earnings"]
g[, label := factor(spec, rev(spec), rev(c("1-day return", "2-day return", "3-day return", "1 day, small stocks", "1 day, mid stocks", "1 day, large stocks",
	"1 day, months with a 24-hour clock", "1 day, months with a 12-hour clock", "1 day, launch is the only release", "1 day, 10 trading days earlier (placebo)", "1 day, earnings days kept")))]
ggplot(g, aes(gamma, label)) +
	geom_vline(xintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_linerange(aes(xmin = gamma - 1.96 * se, xmax = gamma + 1.96 * se), colour = blue, linewidth = 0.5) +
	geom_point(colour = blue, size = 2) +
	theme(panel.grid.major.y = element_blank()) +
	labs(x = "Coefficient of log squared return on the launch-day dummy", y = NULL,
		title = "Extra return variance on launch days",
		caption = paste("Stock-year and weekday effects; lines are 95% intervals with standard errors clustered by stock.",
			"Size is the tercile of market capitalisation within the year.", sample, sep = "\n"))
ggsave("gamma.png", width = 10, height = 5, dpi = 150, device = ragg::agg_png)

r <- fread("car.csv")
r[, label := factor(sample, rev(c("all", "small", "mid", "large", "24-hour clock", "12-hour clock", "placebo")),
	rev(c("All launch days", "Small stocks", "Mid stocks", "Large stocks", "Months with a 24-hour clock", "Months with a 12-hour clock", "10 trading days earlier (placebo)")))]
r[, window := factor(window, c("0", "0 to 1", "-1 to 1"), c("Launch day", "Launch day and the next", "Day before to day after"))]
ggplot(r, aes(mean, label)) +
	geom_vline(xintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_linerange(aes(xmin = mean - 1.96 * se, xmax = mean + 1.96 * se), colour = blue, linewidth = 0.5) +
	geom_point(colour = blue, size = 2) +
	facet_wrap(~window) +
	theme(panel.grid.major.y = element_blank()) +
	labs(x = "Mean return over the market (basis points)", y = NULL,
		title = "Mean return around launch days",
		caption = paste("Lines are 95% intervals with standard errors clustered by date.", sample, sep = "\n"))
ggsave("returns.png", width = 12, height = 4.5, dpi = 150, device = ragg::agg_png)

l <- as.data.table(arrow::read_parquet("launches.parquet", col_select = c("size", "value", "value_size")))[!is.na(value)]
l <- melt(l, id.vars = "size", variable.name = "delta")[value > 0]
l[, delta := factor(delta, c("value", "value_size"), c("One signal share for all stocks", "Signal share by size tercile"))]
l[, size := factor(size, names(sizes), sizes)]
ggplot(l, aes(value, colour = size, fill = size)) +
	geom_density(alpha = 0.15, linewidth = 0.7) +
	facet_wrap(~delta) +
	scale_x_log10(labels = function(x) format(x, big.mark = ",", scientific = FALSE, drop0trailing = TRUE)) +
	scale_colour_manual(values = c("#1baf7a", blue, "#eb6834"), aesthetics = c("colour", "fill")) +
	labs(x = "Value of a launch ($ million of 2025, log scale)", y = "Density",
		title = "Estimated value of a launch by size of the stock",
		caption = sample)
ggsave("values.png", width = 11, height = 5, dpi = 150, device = ragg::agg_png)

y <- melt(fread("yearly.csv")[, .(year, `Launches with a value` = as.numeric(valued), `Total value ($ billion of 2025)` = value / 1e3, `Median value ($ million of 2025)` = median)], id.vars = "year")
ggplot(y, aes(year, value)) +
	geom_col(fill = blue, width = 0.7) +
	facet_wrap(~variable, scales = "free_y") +
	scale_x_continuous(breaks = seq(2010, 2026, 4)) +
	theme(panel.grid.major.x = element_blank()) +
	labs(x = NULL, y = NULL, title = "Launches and their estimated value by year", caption = sample)
ggsave("yearly.png", width = 12, height = 4.5, dpi = 150, device = ragg::agg_png)

waves <- c(mobile = "Mobile apps", cloud = "Cloud", saas = "SaaS", big_data = "Big data", iot = "Internet of things",
	printing_3d = "3D printing", wearables = "Wearables", xr = "VR / AR", metaverse = "Metaverse", crypto = "Crypto",
	genai = "Generative AI", agentic = "Agentic AI", ai = "Any AI (keywords)", ai_model = "AI (classifier)", none = "No wave", all = "All launches")
MIN_GROUP <- 30
panels <- c("Median value ($ million of 2025)", "Median market cap ($ billion of 2025)", "Mean launch-day return (usual daily moves)")
for (by in c("wave", "need")) {
	b <- fread(sprintf("by_%s.csv", by))
	b <- if (by == "wave") b[launches >= MIN_GROUP, .(label = waves[wave], launches, value_median, mktcap, z, z_lo, z_hi)] else
		b[level %in% c(0, 16) & launches >= MIN_GROUP, .(label = fifelse(name == "all", "All launches with a need", name), launches, value_median, mktcap, z, z_lo, z_hi)]
	b[, label := factor(sprintf("%s (%s)", label, format(launches, big.mark = ",", trim = TRUE)), sprintf("%s (%s)", label, format(launches, big.mark = ",", trim = TRUE))[order(z)])]
	m <- melt(b, id.vars = c("label", "z_lo", "z_hi"), measure.vars = c("value_median", "mktcap", "z"))
	m[, panel := factor(variable, c("value_median", "mktcap", "z"), panels)]
	ggplot(m, aes(value, label)) +
		geom_vline(data = data.table(panel = factor(panels[3], panels), x = b[grepl("^All", label), z]), aes(xintercept = x), colour = "grey60", linewidth = 0.4) +
		geom_linerange(data = m[variable == "z"], aes(xmin = z_lo, xmax = z_hi), colour = blue, linewidth = 0.5) +
		geom_point(colour = blue, size = 2) +
		facet_wrap(~panel, scales = "free_x") +
		theme(panel.grid.major.y = element_blank()) +
		labs(x = NULL, y = NULL,
			title = sprintf("Estimated value and launch-day reaction by %s", c(wave = "technology wave", need = "need")[by]),
			caption = paste(sprintf("Groups with at least %d valued launches; counts in brackets. Lines are 95%% bootstrap intervals over stocks; the grey line is the mean of all launches.", MIN_GROUP),
				"The return is measured in units of the stock's usual daily move.", sample, sep = "\n"))
	ggsave(sprintf("by_%s.png", by), width = 13, height = if (by == "wave") 5 else 6, dpi = 150, device = ragg::agg_png)
}
