# Figures of the shock event studies:
#   raw_<shock>.png        monthly means of the measures around the shock (monthly.csv)
#   event.png              event-study coefficients of isolation and differentiation, all
#                          launches, both shocks (event.csv)
#   event_versions.png     the same for every version: without the shock's group, the
#                          group alone, sender effects
#   event_checks.png       the same with the other isolation and differentiation measures
#   placebo.png            window means at the real and the placebo dates (windows.csv)
#   composition.png        monthly shares of COVID-related launches, AI launches and
#                          launches by first-time senders (panel.parquet); the log gives the
#                          shares over the windows around each shock
#
#     Rscript plot.R
library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), panel.grid.major.x = element_blank(), legend.position = "top", legend.title = element_blank(),
	axis.title = element_text(face = "bold"), plot.background = element_rect(fill = "white", colour = NA),
	plot.caption = element_text(hjust = 0, colour = "grey40"), strip.text = element_text(face = "bold", hjust = 0),
	panel.spacing = unit(1.5, "lines")
))
MEASURES <- c(
	isolation_day = "Isolation: need distance to the 5 nearest launches\nof other senders dated on earlier days",
	isolation_lag365 = "Isolation against launches dated more\nthan a year earlier",
	isolation_other = "Isolation against launches of earlier\ncalendar years (09)",
	percentile = "Isolation percentile against the stock\nof earlier calendar years (09)",
	differentiation = "Differentiation: product distance to need peers,\nnet of what need distance predicts",
	differentiation_raw = "Differentiation without the netting")
COLOURS <- c(isolation_day = "#2a78d6", isolation_lag365 = "#9ec5f0", differentiation = "#eb6834")
SHOCKS <- data.table(shock = c("covid", "chatgpt", "gdpr"), date = as.IDate(c("2020-03-01", "2022-12-01", "2018-05-01")),
	from = as.IDate(c("2016-01-01", "2019-01-01", "2014-06-01")), to = as.IDate(c("2023-12-01", "2026-10-01", "2020-02-01")),
	label = c("COVID-19, March 2020", "ChatGPT release, December 2022", "GDPR enforcement, May 2018"))
LABELS <- setNames(SHOCKS$label, SHOCKS$shock)
VERSIONS <- c(all = "All launches", not_group = "Without COVID-related or AI launches", group = "COVID-related or AI launches only",
	sender = "Sender effects, senders active before and after", sender_not_group = "Sender effects, without COVID-related or AI launches")
coef_caption <- paste(
	"Launch-level least squares of each measure, in standard deviations over the 24 months before the shock, on a dummy per month from -12 to +36,",
	"a linear trend in the log of the number of earlier launches and month-of-year effects, both estimated on months -60 to -13 (without March 2020 to February 2021).",
	"Coefficients are deviations from that trend; bands are 95% intervals, standard errors clustered by sender. Launches of operating companies.", sep = "\n")

m <- fread("monthly.csv")
m[, month := as.IDate(month)]
for (i in seq_len(nrow(SHOCKS))) {
	s <- m[group == "all" & month >= SHOCKS$from[i] & month <= SHOCKS$to[i] & measure %in% names(MEASURES)]
	s[, measure := factor(MEASURES[measure], MEASURES)]
	ggplot(s, aes(month, mean)) +
		geom_vline(xintercept = SHOCKS$date[i], colour = "grey30", linetype = "dashed", linewidth = 0.4) +
		geom_ribbon(aes(ymin = lo, ymax = hi), fill = "#2a78d6", alpha = 0.2) +
		geom_line(colour = "#2a78d6", linewidth = 0.5) +
		geom_point(data = s[month(month) == 1], colour = "grey30", size = 0.8) +
		facet_wrap(~measure, scales = "free_y", ncol = 2) +
		labs(x = NULL, y = "Monthly mean (cosine distance; percentile)", title = paste("Monthly means of the novelty measures around", SHOCKS$label[i]),
			caption = paste("Bands are 95% bootstrap intervals over the month's senders; grey points mark January, when the measures of 09 change stock.",
				"Launches of operating companies; the dashed line is the shock's month.", sep = "\n"))
	ggsave(paste0("raw_", SHOCKS$shock[i], ".png"), width = 11, height = 8, dpi = 150, device = ragg::agg_png)
}

e <- fread("event.csv")
e <- e[placebo == FALSE & trend == "lstock" & k != "post"]
e[, k := as.integer(k)]
e[, label := factor(LABELS[shock], LABELS)]
ggplot(e[version == "all" & measure %in% names(COLOURS) & shock %in% c("covid", "chatgpt")], aes(k, b, colour = measure, fill = measure)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_vline(xintercept = -0.5, colour = "grey30", linetype = "dashed", linewidth = 0.4) +
	geom_ribbon(aes(ymin = b - 1.96 * se, ymax = b + 1.96 * se), alpha = 0.15, colour = NA) +
	geom_line(linewidth = 0.6) +
	facet_wrap(~label, ncol = 1) +
	scale_colour_manual(values = COLOURS, labels = MEASURES[names(COLOURS)], aesthetics = c("colour", "fill")) +
	scale_x_continuous(breaks = seq(-12, 36, 6)) +
	labs(x = "Months from the shock", y = "Deviation from the pre-period trend, in standard deviations",
		title = "Isolation and differentiation of launches around a demand shock and a supply shock", caption = coef_caption)
ggsave("event.png", width = 11, height = 8, dpi = 150, device = ragg::agg_png)

v <- e[measure %in% names(COLOURS) & shock %in% c("covid", "chatgpt")]
v[, version := factor(VERSIONS[version], VERSIONS)]
ggplot(v, aes(k, b, colour = measure, fill = measure)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_vline(xintercept = -0.5, colour = "grey30", linetype = "dashed", linewidth = 0.4) +
	geom_ribbon(aes(ymin = b - 1.96 * se, ymax = b + 1.96 * se), alpha = 0.15, colour = NA) +
	geom_line(linewidth = 0.5) +
	facet_grid(version ~ label, scales = "free_y", labeller = labeller(version = label_wrap_gen(24))) +
	scale_colour_manual(values = COLOURS, labels = MEASURES[names(COLOURS)], aesthetics = c("colour", "fill")) +
	scale_x_continuous(breaks = seq(-12, 36, 12)) +
	theme(strip.text.y = element_text(angle = 0, hjust = 0)) +
	labs(x = "Months from the shock", y = "Deviation from the pre-period trend, in standard deviations",
		title = "Event studies by version: composition and sender effects", caption = coef_caption)
ggsave("event_versions.png", width = 11, height = 11, dpi = 150, device = ragg::agg_png)

c <- e[version == "all" & shock %in% c("covid", "chatgpt", "gdpr")]
c[, measure := factor(MEASURES[measure], MEASURES)]
ggplot(c, aes(k, b)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_vline(xintercept = -0.5, colour = "grey30", linetype = "dashed", linewidth = 0.4) +
	geom_ribbon(aes(ymin = b - 1.96 * se, ymax = b + 1.96 * se), alpha = 0.2, fill = "#2a78d6") +
	geom_line(linewidth = 0.5, colour = "#2a78d6") +
	facet_grid(measure ~ label, labeller = labeller(measure = label_wrap_gen(28))) +
	scale_x_continuous(breaks = seq(-12, 36, 12)) +
	theme(strip.text.y = element_text(angle = 0, hjust = 0)) +
	labs(x = "Months from the shock", y = "Deviation from the pre-period trend, in standard deviations",
		title = "Event studies with each measure, all launches",
		caption = paste(coef_caption, "The measures of 09 change stock every January. GDPR's sample ends in February 2020.", sep = "\n"))
ggsave("event_checks.png", width = 11, height = 12, dpi = 150, device = ragg::agg_png)

w <- fread("windows.csv")
w <- w[trend == "lstock" & version == "all" & measure %in% names(COLOURS) & shock %in% c("covid", "chatgpt") & window != "-12 to -1"]
w[, window := factor(window, c("0 to 6", "7 to 18", "19 to 36"))]
w[, measure := factor(MEASURES[measure], MEASURES[names(COLOURS)])]
w[, label := factor(LABELS[shock], LABELS)]
w[, what := fifelse(placebo, paste("Placebo,", format(as.IDate(date), "%b %Y")), "Real date")]
ggplot(w, aes(window, b, colour = placebo, group = what)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_pointrange(aes(ymin = b - 1.96 * se, ymax = b + 1.96 * se), position = position_dodge(width = 0.7), size = 0.25, linewidth = 0.5) +
	facet_grid(measure ~ label, labeller = labeller(measure = label_wrap_gen(40))) +
	scale_colour_manual(values = c(`FALSE` = "#a8431c", `TRUE` = "grey55"), labels = c("Real date", "Placebo dates")) +
	theme(strip.text.y = element_text(angle = 0, hjust = 0)) +
	labs(x = "Months from the shock", y = "Mean deviation from the pre-period trend, in standard deviations",
		title = "Effects at the real shock dates and at placebo dates",
		caption = paste(
			"Placebos: March 2016 to 2019 for COVID and December 2016 to 2018 for ChatGPT, samples ending February 2020;",
			"December 2020 and 2021 for ChatGPT, samples ending November 2022. Windows without months in the sample are left out.",
			"Each point is the mean coefficient over the window, with its 95% interval; model as in event.png.", sep = "\n"))
ggsave("placebo.png", width = 11, height = 8, dpi = 150, device = ragg::agg_png)

p <- as.data.table(arrow::read_parquet("panel.parquet", col_select = c("month", "ai", "covid", "releases_prior")))
p <- p[, .(`COVID-related launches` = mean(covid), `AI launches (classifier)` = mean(ai),
	`Launches by senders with no earlier release` = mean(releases_prior == 0)), by = month]
for (i in 1:2) {
	q <- copy(p)[, k := (year(month) - year(SHOCKS$date[i])) * 12 + month(month) - month(SHOCKS$date[i])][k %between% c(-12, 36)]
	q[, window := cut(k, c(-13, -1, 6, 18, 36), c("-12 to -1", "0 to 6", "7 to 18", "19 to 36"))]
	print(q[, lapply(.SD, function(v) round(100 * mean(v), 1)), .SDcols = 2:4, by = .(shock = rep(SHOCKS$shock[i], nrow(q)), window)])
}
p <- melt(p, id.vars = "month", variable.name = "share")
p[, month := as.IDate(month)]
ggplot(p[month >= as.IDate("2016-01-01")], aes(month, 100 * value)) +
	geom_vline(xintercept = SHOCKS$date[1:2], colour = "grey30", linetype = "dashed", linewidth = 0.4) +
	geom_line(colour = "#2a78d6", linewidth = 0.5) +
	facet_wrap(~share, ncol = 1, scales = "free_y") +
	scale_y_continuous(limits = c(0, NA)) +
	labs(x = NULL, y = "% of the month's launches", title = "Composition of launches around COVID-19 and the ChatGPT release",
		caption = "Launches of operating companies. Dashed lines: March 2020 and December 2022. Earlier releases count from late 2010.")
ggsave("composition.png", width = 11, height = 8, dpi = 150, device = ragg::agg_png)
