# Slide figure: isolation (how new the need is) and differentiation (how new the technology
# is) of launches against the sender's age -> slide_age_scores.png.
#
# Launches with a known age in launches.parquet. Both measures are year-demeaned there and
# are divided here by their standard deviation. Points: means over the age groups of
# BREAKS, at the group's mean age, with 95% intervals clustered by sender. Lines: least
# squares on log10(1 + age), so the slope is per tenfold age; t in the legend, clustered by
# sender.
#
#     Rscript slide_age_scores.R
library(data.table)
library(fixest)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
BREAKS <- c(0, 2, 4, 7, 11, 16, 20, Inf)
MEASURES <- c(isolation = "How new the need is", differentiation = "How new the technology is")

d <- as.data.table(arrow::read_parquet("launches.parquet", col_select = c("uploader_link", "age", "isolation", "differentiation")))[!is.na(age)]
d[, `:=`(la = log10(1 + age), group = cut(age, BREAKS, right = FALSE))]
cat(nrow(d), "launches of", uniqueN(d$uploader_link), "senders\n")

pts <- rbindlist(lapply(names(MEASURES), function(y) {
	s <- d[!is.na(get(y))]
	s[, v := get(y) / sd(get(y))]
	m <- feols(v ~ 0 + group, s, cluster = ~uploader_link)
	fit <- feols(v ~ la, s, cluster = ~uploader_link)
	cat(y, ": slope", round(coef(fit)["la"], 3), "t", round(tstat(fit)["la"], 1), "n", nobs(fit), "\n")
	data.table(measure = sprintf("%s (t = %.1f)", MEASURES[y], tstat(fit)["la"]), la = s[, mean(la), keyby = group]$V1,
		v = coef(m), se = se(m), a = coef(fit)[1], b = coef(fit)[2])
}))

ticks <- c(0, 2, 5, 10, 20, 50, 100, 200)
ggplot(pts, aes(la, v, colour = measure)) +
	geom_hline(yintercept = 0, colour = "grey60") +
	geom_abline(aes(intercept = a, slope = b, colour = measure), linewidth = 0.9, alpha = 0.6) +
	# Points of the two measures offset sideways so they don't overlap
	geom_pointrange(aes(x = la + fifelse(measure == measure[1], -0.012, 0.012), ymin = v - 1.96 * se, ymax = v + 1.96 * se), size = 0.7, linewidth = 0.8) +
	scale_colour_manual(values = c("#2a78d6", "#eb6834")) +
	scale_x_continuous(breaks = log10(1 + ticks), labels = ticks) +
	labs(x = "Age of the firm at launch (years)", y = "Standard deviations from the year's average") +
	theme_minimal(base_size = 17) + theme(
		legend.position = "top", legend.title = element_blank(), legend.direction = "vertical",
		panel.grid.minor = element_blank(), axis.title = element_text(face = "bold"),
		plot.background = element_rect(fill = "white", colour = NA))
ggsave("slide_age_scores.png", width = 11, height = 7, dpi = 150, device = ragg::agg_png)
