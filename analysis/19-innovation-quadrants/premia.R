# Isolation and differentiation premium of each technology wave within need area -> premia.csv,
# premia.png.
#
# Launches and measures are those of launches.parquet (quadrants.py). Each measure is taken
# minus its year mean and divided by its standard deviation, as in
# 18-isolation-vs-differentiation/regress.R. For each group of waves_full.csv (the narrow series,
# the AI classifier and the extra series of 03-tech-waves), least squares of the measure on the
# group's dummy with year and need-cluster effects (64 clusters of 13-need-herding), standard
# errors clustered by sender, one group at a time.
#
# premia.csv: group, non_tech, n (the group's launches with isolation), b_isolation,
#   se_isolation, b_differentiation, se_differentiation (standard deviations of the measure)
# premia.png: differentiation premium against isolation premium with 95% intervals,
#   technologies with at least 100 launches, NON_TECH series left out.
# premia_distinct.png: the same without OVERLAP, so that no plotted series has half its launches
#   in another.
#
#     Rscript premia.R
library(data.table)
library(fixest)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), plot.background = element_rect(fill = "white", colour = NA),
	axis.title = element_text(face = "bold"), plot.caption = element_text(hjust = 0, colour = "grey40")
))

d <- as.data.table(arrow::read_parquet("launches.parquet", col_select = c("id", "date", "uploader_link", "isolation", "differentiation", "waves", "waves_extra", "ai")))
d <- merge(d, as.data.table(arrow::read_parquet("../13-need-herding/launches.parquet", col_select = c("id", "c64"))), by = "id")
d[, year := year(date)]
for (y in c("isolation", "differentiation")) {
	d[, (y) := get(y) - mean(get(y), na.rm = TRUE), by = year]
	d[, (y) := get(y) / sd(get(y), na.rm = TRUE)]
}
g <- unique(fread("waves_full.csv")[!group %in% c("none", "all"), .(group, non_tech)])
out <- rbindlist(lapply(g$group, function(s) {
	d[, w := if (s == "ai_classifier") as.numeric(ai) else as.numeric(vapply(waves, function(v) s %in% v, TRUE) | vapply(waves_extra, function(v) s %in% v, TRUE))]
	r <- lapply(c(isolation = "isolation", differentiation = "differentiation"), function(y)
		feols(as.formula(sprintf("%s ~ w | year + c64", y)), d, cluster = ~uploader_link, notes = FALSE))
	data.table(group = s, n = d[w == 1 & !is.na(isolation), .N],
		b_isolation = coef(r$isolation)[["w"]], se_isolation = se(r$isolation)[["w"]],
		b_differentiation = coef(r$differentiation)[["w"]], se_differentiation = se(r$differentiation)[["w"]])
}))
out <- merge(g, out, by = "group", sort = FALSE)
fwrite(out[, lapply(.SD, function(x) if (is.double(x)) signif(x, 4) else x)], "premia.csv")

out[, `:=`(t_iso = b_isolation / se_isolation, t_diff = b_differentiation / se_differentiation)]
tech <- out[!non_tech & group != "ai_classifier"]
print(out[order(-b_differentiation), .(group, non_tech, n, iso = round(b_isolation, 2), t_iso = round(t_iso, 1),
	diff = round(b_differentiation, 2), t_diff = round(t_diff, 1))], nrows = 200)
cat("\ntechnologies (keyword series, NON_TECH left out):", nrow(tech), "\n")
cat("differentiation premium above isolation premium:", tech[b_differentiation > b_isolation, .N], "\n")
print(tech[, .N, by = .(pattern = fifelse(t_iso > 1.96 & t_diff > 1.96, "both", fifelse(t_diff > 1.96, "differentiation only",
	fifelse(t_iso > 1.96, "isolation only", "neither"))))])

# One series of each pair where half the smaller one's launches are in the other
OVERLAP <- c("ai", "ai_classifier", "saas", "cloud_native", "nft", "metaverse", "energy_storage_broad", "ev_charging")
p <- out[!non_tech & n >= 100]
for (f in c("premia.png", "premia_distinct.png")) {
	fig <- ggplot(if (f == "premia.png") p else p[!group %in% OVERLAP], aes(b_isolation, b_differentiation)) +
		geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
		geom_vline(xintercept = 0, colour = "grey60", linewidth = 0.4) +
		geom_abline(slope = 1, intercept = 0, colour = "grey75", linetype = "dashed", linewidth = 0.4) +
		geom_errorbar(aes(ymin = b_differentiation - 1.96 * se_differentiation, ymax = b_differentiation + 1.96 * se_differentiation), colour = "grey70", width = 0, linewidth = 0.3) +
		geom_errorbar(aes(xmin = b_isolation - 1.96 * se_isolation, xmax = b_isolation + 1.96 * se_isolation), orientation = "y", colour = "grey70", width = 0, linewidth = 0.3) +
		geom_point(aes(size = n), colour = "#257de0", alpha = 0.8) +
		ggrepel::geom_text_repel(aes(label = group), size = 2.7, colour = "grey20", max.overlaps = Inf, min.segment.length = 0.2, segment.colour = "grey80") +
		scale_size_area(max_size = 6, breaks = c(300, 1000, 3000, 10000), labels = scales::comma) +
		coord_equal() +
		labs(x = "Isolation premium (sd)", y = "Differentiation premium (sd)", size = "Launches",
			title = "Isolation and differentiation of technology waves within need area",
			caption = paste(c("Coefficients on the wave's dummy with year and need-cluster effects (64 clusters), 95% intervals clustered by sender.",
				"Measures as in 18-isolation-vs-differentiation, in standard deviations. Waves with at least 100 launches; non-technology series left out.",
				if (f == "premia.png") NULL else "Overlapping series left out: ai, ai_classifier, saas, cloud_native, nft, metaverse, energy_storage_broad, ev_charging.",
				"Above the dashed line the wave leans more to new means than to new needs."), collapse = "\n"))
	ggsave(f, fig, width = 11, height = 10, dpi = 150, device = ragg::agg_png)
}
