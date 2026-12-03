# Launch-level regressions of isolation and differentiation on features of the launch and
# its sender -> regress.csv, regress.png, regress_top.png.
#
# Launches are those of launches.parquet (correlates.py). Outcomes:
#   isolation_other  isolation against earlier launches of other senders (09-need-expansion)
#   isolation        the same with the sender's own earlier launches included
#   differentiation  net differentiation at radius 0.4 (09-need-expansion)
# Each outcome is taken minus its year mean and divided by the standard deviation of the
# result, so coefficients are in standard deviations. The `top` form is 100 times a dummy
# for the top decile of the outcome among the launches of the year that have it, so its
# coefficients are in percentage points (10 on average).
#
# Regressors: releases and age as log10(1 + x), so a coefficient is per tenfold more;
# revenue as log10; R&D and gross margin over revenue per 10 percentage points, R&D capped
# at 100%; ai the classifier's flag. Need cluster: the 64-cluster level of 13-need-herding.
# Industry: three-digit SIC of 17-competition-innovation/launch_sic.parquet.
#
# VERSIONS gives each version's regressors, effects and the columns its sample must have.
# Least squares with standard errors clustered by sender.
# regress.csv: form, outcome, version, term, n, senders, b, se, t
#
#     Rscript regress.R
library(data.table)
library(fixest)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), panel.grid.major.y = element_blank(), legend.position = "top", legend.title = element_blank(),
	axis.title = element_text(face = "bold"), plot.background = element_rect(fill = "white", colour = NA),
	plot.caption = element_text(hjust = 0, colour = "grey40"), strip.text = element_text(face = "bold", hjust = 0),
	panel.spacing = unit(1.5, "lines")
))
VERSIONS <- list(
	"1 All launches" = list("rel + ai", "year", NULL),
	"2 + need cluster" = list("rel + ai", "year + c64", NULL),
	"3 + sender" = list("rel + ai", "year + c64 + sender", NULL),
	"4 Age known" = list("rel + ai + lage", "year + c64", "lage"),
	"5 SEC filers" = list("rel + ai + lrev + rd", "year + c64 + sic3", c("lrev", "sic3")),
	"6 SEC filers, gross margin" = list("rel + ai + lrev + rd + gross", "year + c64 + sic3", c("lrev", "sic3", "gross")))
TERMS <- c(rel = "Earlier releases (tenfold)", lage = "Age (tenfold)", ai = "AI launch", lrev = "Revenue (tenfold)",
	rd = "R&D over revenue (+10 points)", gross = "Gross margin (+10 points)")
OUTCOMES <- c(isolation_other = "Isolation (other senders' launches)", isolation = "Isolation (own launches included)",
	differentiation = "Differentiation")

d <- as.data.table(arrow::read_parquet("launches.parquet", col_select = c("id", "date", "uploader_link", "differentiation",
	"ai", "releases_prior", "age", "revenue", "rd_firm", "gross_firm")))
d <- merge(d, as.data.table(arrow::read_parquet("../09-need-expansion/launches.parquet", col_select = c("id", "isolation", "isolation_other"))), by = "id")
d <- merge(d, as.data.table(arrow::read_parquet("../13-need-herding/launches.parquet", col_select = c("id", "c64"))), by = "id")
d <- merge(d, as.data.table(arrow::read_parquet("../17-competition-innovation/launch_sic.parquet", col_select = c("id", "sic"))), by = "id", all.x = TRUE)
d[, `:=`(year = year(date), sender = uploader_link, rel = log10(1 + releases_prior), lage = log10(1 + age), ai = as.numeric(ai),
	lrev = log10(revenue), rd = 10 * pmin(rd_firm, 1), gross = 10 * gross_firm, sic3 = substr(sic, 1, 3))]
for (y in names(OUTCOMES)) {
	d[, (y) := get(y) - mean(get(y), na.rm = TRUE), by = year]
	d[, (y) := get(y) / sd(get(y), na.rm = TRUE)]
	d[!is.na(get(y)), (paste0("top_", y)) := 100 * (frank(get(y)) / .N > 0.9), by = year]
}

out <- rbindlist(lapply(c("score", "top"), function(form) rbindlist(lapply(names(OUTCOMES), function(y) rbindlist(lapply(names(VERSIONS), function(v) {
	x <- VERSIONS[[v]]
	s <- if (is.null(x[[3]])) d else d[complete.cases(d[, x[[3]], with = FALSE])]
	m <- feols(as.formula(sprintf("%s ~ %s | %s", if (form == "top") paste0("top_", y) else y, x[[1]], x[[2]])), s, cluster = ~sender)
	ct <- coeftable(m)
	data.table(form = form, outcome = y, version = v, term = rownames(ct), n = nobs(m), senders = uniqueN(s[obs(m), sender]),
		b = ct[, 1], se = ct[, 2], t = ct[, 3])
}))))))
fwrite(out[, lapply(.SD, function(x) if (is.double(x)) signif(x, 4) else x)], "regress.csv")
print(dcast(out[form == "score"], version + term ~ outcome, value.var = "b")[, lapply(.SD, function(x) if (is.double(x)) round(x, 3) else x)])
print(dcast(out[form == "score"], version + term ~ outcome, value.var = "t")[, lapply(.SD, function(x) if (is.double(x)) round(x, 1) else x)])
print(unique(out[form == "score", .(outcome, version, n, senders)]))

p <- out[outcome != "isolation"]
p[, `:=`(term = factor(TERMS[term], rev(TERMS)), outcome = factor(OUTCOMES[outcome], OUTCOMES), version = factor(version, rev(names(VERSIONS))))]
for (f in c("score", "top")) {
	ggplot(p[form == f], aes(b, term, colour = version)) +
		geom_vline(xintercept = 0, colour = "grey60", linewidth = 0.4) +
		geom_pointrange(aes(xmin = b - 1.96 * se, xmax = b + 1.96 * se), position = position_dodge(width = 0.7), size = 0.25, linewidth = 0.5) +
		facet_wrap(~outcome, scales = "free_x") +
		scale_colour_manual(values = setNames(rev(c("#9ec5f0", "#5a9be0", "#2a78d6", "#123f7a", "#eb6834", "#a8431c")), rev(names(VERSIONS))),
			breaks = names(VERSIONS)) +
		guides(colour = guide_legend(nrow = 2)) +
		labs(x = if (f == "score") "Coefficient, in standard deviations of the outcome" else "Coefficient, in percentage points of the chance of being in the year's top tenth",
			y = NULL, title = if (f == "score") "Isolation and differentiation regressed on features of the launch and its sender"
				else "Chance of a launch being among the year's most isolated or most differentiated tenth",
			caption = paste(
				"Least squares with year effects; 2 adds need-cluster effects (64 clusters), 3 also sender effects. 4 to 6 keep need-cluster effects and restrict the sample:",
				"to launches with a known sender age, and to SEC filers with three-digit SIC effects. Lines are 95% intervals, standard errors clustered by sender.", sep = "\n"))
	ggsave(if (f == "score") "regress.png" else "regress_top.png", width = 11, height = 6.5, dpi = 150, device = ragg::agg_png)
}
