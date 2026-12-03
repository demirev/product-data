# Newcomers against established senders within technology waves, by period of the wave
# -> waves_estimates.csv, waves.png.
#
# Newcomer: fewer than 10 earlier releases on the wire; young: founded at most 5 years
# before the launch (launches of unknown age left out). Outcomes in percent of launches
# (top decile, no similar earlier launch) or log points (importance).
# By wave: outcome on the group indicator within each period. Pooled: waves with at least
# MIN launches in the early and the late period, with wave-by-period effects; `gap` is the
# early-period difference and `change` its change from early to peak and late.
# Standard errors clustered by sender.
library(data.table)
library(fixest)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
MIN <- 50
LABELS <- c(cloud = "Cloud", saas = "SaaS", iot = "Internet of things", printing_3d = "3D printing", xr = "VR / AR",
	metaverse = "Metaverse", crypto = "Crypto", genai = "Generative AI")

w <- as.data.table(arrow::read_parquet("waves.parquet"))[series %in% names(LABELS)]
w[, `:=`(top = 100 * top, isolated = 100 * isolated, period = factor(period, c("early", "peak", "late")),
	newcomer = as.numeric(releases_prior < 10), young = fifelse(age <= 5, 1, 0))]
outcomes <- c(top = "Top decile of importance (pp)", isolated = "No similar earlier launch (pp)", importance = "Importance (log points)")
features <- c(newcomer = "Fewer than 10 earlier releases", young = "Founded up to 5 years earlier")

rows <- list()
for (def in c("time", "level")) for (f in names(features)) for (y in names(outcomes)) {
	d <- w[definition == def & !is.na(get(f))]
	for (s in unique(d$series)) for (p in levels(d$period)) {
		x <- d[series == s & period == p]
		if (nrow(x) < MIN || uniqueN(x[[f]]) < 2 || uniqueN(x[[y]]) < 2) next
		ct <- coeftable(feols(as.formula(paste(y, "~", f)), x, cluster = ~uploader_link))[f, ]
		rows[[length(rows) + 1]] <- data.table(definition = def, feature = f, outcome = y, series = s, period = p, term = "gap",
			n = nrow(x), share = 100 * mean(x[[f]]), b = ct[1], se = ct[2])
	}
	keep <- d[, .(early = sum(period == "early"), late = sum(period == "late")), by = series][early >= MIN & late >= MIN, series]
	x <- d[series %in% keep]
	ct <- coeftable(feols(as.formula(paste(y, "~", f, "+ i(period,", f, ", ref = 'early') | series^period")), x, cluster = ~uploader_link))
	rows[[length(rows) + 1]] <- data.table(definition = def, feature = f, outcome = y, series = paste(keep, collapse = " "),
		period = c("early", "peak", "late"), term = c("gap", "change", "change"), n = nrow(x),
		share = x[, 100 * mean(get(f)), keyby = period]$V1, b = ct[, 1], se = ct[, 2])
}
e <- rbindlist(rows)[, t := b / se]
fwrite(e[, .(definition, feature, outcome, series, period, term, n, share = round(share, 1), b = signif(b, 3), se = signif(se, 3), t = round(t, 2))], "waves_estimates.csv")
print(e[grepl(" ", series), .(definition, feature, outcome, period, term, n, share = round(share, 1), b = round(b, 3), t = round(t, 2))], nrows = 200)
cat("\nPooled waves:", unique(e[grepl(" ", series), paste(definition, series)]), sep = "\n")

# Figure: time definition, per-wave gaps and the pooled gap by period
pooled <- e[definition == "time" & grepl(" ", series)]
pooled[, b := fifelse(term == "change", b + b[term == "gap"], b), by = .(feature, outcome)]
pooled[term == "change", se := NA]
g <- rbind(e[definition == "time" & !grepl(" ", series)][, series := LABELS[series]], pooled[, series := "Pooled"])
g[, `:=`(series = factor(series, c(LABELS, "Pooled")), period = factor(period, c("early", "peak", "late")),
	outcome = factor(outcomes[outcome], outcomes), feature = factor(features[feature], features))]
ggplot(g, aes(period, b, colour = feature, group = feature)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_linerange(aes(ymin = b - 1.96 * se, ymax = b + 1.96 * se), position = position_dodge(0.5), linewidth = 0.5, na.rm = TRUE) +
	geom_point(position = position_dodge(0.5), size = 1.8) +
	geom_line(position = position_dodge(0.5), linewidth = 0.3) +
	facet_grid(outcome ~ series, scales = "free_y", switch = "y") +
	scale_colour_manual(values = setNames(c("#2a78d6", "#eb6834"), features)) +
	theme_minimal(base_size = 10) +
	theme(panel.grid.minor = element_blank(), panel.grid.major.x = element_blank(), legend.position = "top", legend.title = element_blank(),
		plot.background = element_rect(fill = "white", colour = NA), strip.text = element_text(face = "bold"),
		strip.placement = "outside", plot.caption = element_text(hjust = 0, colour = "grey40")) +
	labs(x = NULL, y = NULL,
		title = "Newer senders against the rest within technology waves, by period of the wave",
		subtitle = "Difference in means; periods are the peak month of the wave's launch rate +/- 6 months, and before and after",
		caption = paste0("Launches of 2016 to 2024 by operating companies matching a wave's terms; wave-periods with at least ", MIN,
			" launches. Lines are 95% intervals, standard errors clustered by sender.\n",
			"Pooled: waves with at least ", MIN, " launches early and late, wave-by-period effects; the pooled peak and late points carry no interval."))
ggsave("waves.png", width = 13, height = 7.5, dpi = 150, device = ragg::agg_png)
