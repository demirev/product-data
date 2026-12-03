# Isolation of launches in need space against the R&D intensity of the sender's industry
# -> isolation_rd.csv, isolation_rd.png.
#
# Launches and isolation as in isolation_competition.R. A launch takes the R&D intensity of
# its sender's two-, three- or four-digit industry in its calendar year (`rd` of lerner.csv: total
# R&D over total revenue of the industry's filers) and the two competition measures, 1 minus
# the mean operating and the mean gross margin. The sample is the industry-years where at
# least MIN_FIRMS filers are behind both margins, so every regression of a level uses the
# same launches.
#
# Regressions: least squares of isolation on R&D intensity, on each competition measure, and on both together, with year effects; R&D
# alone also with industry and year and with sender and year effects. Standard errors
# clustered by industry. isolation_rd.csv: digits, model, term, effects, n, industries, sd
# (of the term net of the same effects), b, se, t, per_sd (b times sd).
#
# isolation_rd.png: left, four-digit industries with at least MIN_LAUNCHES launches, mean
# isolation against mean R&D intensity, with a fit weighted by launches; right, per_sd with
# its 95% interval for every term.
#
#     Rscript isolation_rd.R
library(data.table)
library(fixest)
library(ggplot2)
library(patchwork)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
YEARS <- 2012:2025
MIN_FIRMS <- 5
MIN_LAUNCHES <- 40
MODELS <- list(
	"R&D alone" = c("rd", "year"), "R&D within industry" = c("rd", "ind + year"), "R&D within sender" = c("rd", "sender + year"),
	"Gross margin alone" = c("gross", "year"), "Operating margin alone" = c("operating", "year"),
	"Gross margin with R&D" = c("gross + rd", "year"), "Operating margin with R&D" = c("operating + rd", "year"))
TERMS <- c(rd = "R&D intensity", gross = "Competition (gross margin)", operating = "Competition (operating margin)")
ROWS <- c("R&D intensity, alone", "R&D intensity, with gross margin", "R&D intensity, with operating margin", "R&D intensity, within industry",
	"R&D intensity, within sender", "Competition (gross margin), alone", "Competition (gross margin), with R&D",
	"Competition (operating margin), alone", "Competition (operating margin), with R&D")

e <- merge(as.data.table(arrow::read_parquet("launch_sic.parquet")),
	unique(setnames(as.data.table(arrow::read_parquet("../09-need-expansion/launches.parquet", col_select = c("id", "date", "isolation_other"))), "isolation_other", "isolation"), by = "id"), by = "id")
e <- e[!is.na(isolation)][, year := year(date)][year %in% YEARS & !substr(sic, 1, 2) %in% 60:67]
l <- fread("lerner.csv", colClasses = c(sic = "character"))[firms >= MIN_FIRMS & gross_firms >= MIN_FIRMS,
	.(digits, ind = sic, year, rd, operating = 1 - lerner, gross = 1 - gross)]

out <- rbindlist(lapply(2:4, function(dg) {
	d <- merge(e[, .(sender, year, isolation, ind = substr(sic, 1, dg))], l[digits == dg], by = c("ind", "year"))
	rbindlist(lapply(names(MODELS), function(k) {
		f <- MODELS[[k]]
		ct <- coeftable(feols(as.formula(paste("isolation ~", f[1], "|", f[2])), d, cluster = ~ind))
		rbindlist(lapply(rownames(ct), function(x) {
			sdw <- sd(resid(feols(as.formula(paste(x, "~ 1 |", f[2])), d)))
			data.table(digits = dg, model = k, term = x, effects = sub("ind", "sic", f[2]), n = nrow(d), industries = uniqueN(d$ind),
				sd = sdw, b = ct[x, 1], se = ct[x, 2], t = ct[x, 3], per_sd = ct[x, 1] * sdw)
		}))
	}))
}))
fwrite(out[, lapply(.SD, function(x) if (is.double(x)) signif(x, 4) else x)], "isolation_rd.csv")
print(out[, .(digits, model, term, n, industries, b = signif(b, 3), t = round(t, 2), per_sd = round(per_sd, 4))])

theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), axis.title = element_text(face = "bold"), legend.position = "top", legend.title = element_blank(),
	plot.background = element_rect(fill = "white", colour = NA), plot.caption = element_text(hjust = 0, colour = "grey40"),
	strip.text = element_text(face = "bold", hjust = 0), panel.spacing = unit(1.5, "lines")
))
ind <- merge(e[, .(year, isolation, ind = substr(sic, 1, 4))], l[digits == 4], by = c("ind", "year"))[,
	.(n = .N, rd = mean(rd), isolation = mean(isolation)), by = ind][n >= MIN_LAUNCHES]
w <- cov.wt(ind[, .(rd, isolation)], wt = ind$n, cor = TRUE)$cor[1, 2]
left <- ggplot(ind, aes(100 * rd, isolation)) +
	geom_smooth(aes(weight = n), method = "lm", formula = y ~ x, se = FALSE, colour = "#eb6834", linewidth = 0.8) +
	geom_point(aes(size = n), colour = "#2a78d6", alpha = 0.6, shape = 16) +
	ggrepel::geom_text_repel(aes(label = ind), size = 3, colour = "grey30", seed = 1, max.overlaps = 30) +
	scale_size_area(max_size = 9, name = "Launches") +
	labs(x = "R&D expense over revenue of the industry's filers (%), mean over years", y = "Mean isolation",
		title = sprintf("Four-digit SIC industries with at least %d launches", MIN_LAUNCHES),
		subtitle = sprintf("%d industries, correlation weighted by launches %.2f", nrow(ind), w))

out[, `:=`(row = factor(paste0(TERMS[term], ", ", fcase(model %like% "within", sub("R&D ", "", model), model %like% "alone", "alone",
	term == "rd", sub(" with R&D", "", sub("^(\\w+)", "with \\L\\1", model, perl = TRUE)), default = "with R&D")), rev(ROWS)),
	level = factor(digits, 2:4, c("Two-digit SIC", "Three-digit SIC", "Four-digit SIC")))]
right <- ggplot(out, aes(per_sd, row, colour = TERMS[term])) +
	geom_vline(xintercept = 0, colour = "grey50") +
	geom_pointrange(aes(xmin = per_sd - 1.96 * se * sd, xmax = per_sd + 1.96 * se * sd), size = 0.3) +
	facet_wrap(~level, ncol = 1) +
	scale_colour_manual(values = c("#2a78d6", "#eb6834", "#3a9e5f"), guide = "none") +
	labs(x = "Change in isolation per standard deviation of the term", y = NULL,
		title = "Launch-level regressions of isolation")

left + right + plot_layout(widths = c(1.2, 1)) +
	plot_annotation(
		title = "Isolation of launches in need space and R&D intensity of the sender's industry",
		subtitle = sprintf("%s launches of %s SEC-registered operating companies, %d to %d, finance left out",
			format(nrow(e), big.mark = ","), format(uniqueN(e$sender), big.mark = ","), min(YEARS), max(YEARS)),
		caption = paste(
			"Isolation: mean cosine distance of the launch's first need to the 5 nearest launches of other senders in earlier calendar years (09-need-expansion). Higher is emptier.",
			"R&D intensity: total R&D expense over total revenue of the industry's SEC filers in the year, a filer without R&D counted as zero (lerner.csv).",
			"Competition: 1 minus the industry's mean operating or gross margin. Regressions with year effects unless the row says otherwise;",
			"standard deviations are net of the same effects.",
			"Labels are four-digit SIC codes. Intervals: 95%, standard errors clustered by industry.", sep = "\n"),
		theme = theme(plot.title = element_text(face = "bold", size = 14)))
ggsave("isolation_rd.png", width = 15, height = 12, dpi = 150, device = ragg::agg_png)
