# Launch-day returns of the launching stock and of its rivals regressed on the launch's
# isolation and differentiation -> rivals.csv, rivals.png.
#
# Launches are those of rivals.parquet (rivals.py) with both measures. Each measure is taken
# minus its year mean and divided by the standard deviation of the result. Returns are
# winsorised at WINSOR and 1 - WINSOR; R is in basis points.
#
# Own: R, z and |z| on isolation and differentiation, with year-by-size effects, then also
# stock effects; standard errors clustered by stock.
# Rivals: the rivals' mean R and z on the day (and PLACEBO trading days earlier, from
# rivals.py) on isolation, differentiation, the launch's own z, its products with each
# measure, and log rivals, over launches with at least one rival; year-by-size effects,
# then also stock effects; standard errors clustered by stock and by date.
# rivals.csv: side, outcome, spec, term, n, b, se, t
#
#     Rscript rivals.R
library(data.table)
library(fixest)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
WINSOR <- 0.01
SPECS <- c("year x size" = "year^size", "+ stock" = "year^size + stock")
TERMS <- c(isolation = "Isolation (sd)", differentiation = "Differentiation (sd)", z = "Own z",
	"isolation:z" = "Own z x isolation", "differentiation:z" = "Own z x differentiation", lrivals = "Log rivals")
OUTCOMES <- c(R = "Own R (bp)", z = "Own z", abs_z = "Own |z|", rival_R = "Rivals' R (bp)", rival_z = "Rivals' z",
	placebo_R = "Rivals' R, 10 days earlier (bp)", placebo_z = "Rivals' z, 10 days earlier")

d <- as.data.table(arrow::read_parquet("rivals.parquet"))[!is.na(isolation) & !is.na(differentiation) & !is.na(size)]
d[, year := year(date)]
for (m in c("isolation", "differentiation")) {
	d[, (m) := get(m) - mean(get(m)), by = year]
	d[, (m) := get(m) / sd(get(m))]
}
for (y in c("R", "z", "rival_R", "rival_z", "placebo_R", "placebo_z")) {
	q <- quantile(d[[y]], c(WINSOR, 1 - WINSOR), na.rm = TRUE)
	d[, (y) := pmin(pmax(get(y), q[1]), q[2])]
}
d[, `:=`(R = 1e4 * R, rival_R = 1e4 * rival_R, placebo_R = 1e4 * placebo_R, abs_z = abs(z), lrivals = log(rivals))]

fit <- function(side, y, rhs, s, cl) rbindlist(lapply(names(SPECS), function(v) {
	m <- feols(as.formula(sprintf("%s ~ %s | %s", y, rhs, SPECS[[v]])), s, cluster = cl)
	ct <- coeftable(m)
	data.table(side = side, outcome = y, spec = v, term = rownames(ct), n = nobs(m), b = ct[, 1], se = ct[, 2], t = ct[, 3])
}))
out <- rbind(
	rbindlist(lapply(c("R", "z", "abs_z"), function(y) fit("own", y, "isolation + differentiation", d, ~stock))),
	rbindlist(lapply(c("rival_R", "rival_z"), function(y) fit("rivals", y, "isolation + differentiation + z + z:isolation + z:differentiation + lrivals", d[rivals > 0], ~stock + date))),
	rbindlist(lapply(c("placebo_R", "placebo_z"), function(y) fit("rivals", y, "isolation + differentiation + z + z:isolation + z:differentiation + log(placebo_rivals)", d[placebo_rivals > 0], ~stock + date))))
out[term == "log(placebo_rivals)", term := "lrivals"]
out[, term := sub("^z:(.*)$", "\\1:z", term)]
fwrite(out[, lapply(.SD, function(x) if (is.double(x)) signif(x, 4) else x)], "rivals.csv")
print(dcast(out, outcome + term ~ spec, value.var = c("b", "t"))[, lapply(.SD, function(x) if (is.double(x)) round(x, 3) else x)])
print(unique(out[, .(outcome, spec, n)]))

p <- out[term != "lrivals"]
p[, `:=`(term = factor(TERMS[term], rev(TERMS)), outcome = factor(OUTCOMES[outcome], OUTCOMES), spec = factor(spec, rev(names(SPECS))))]
theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), panel.grid.major.y = element_blank(), legend.position = "top", legend.title = element_blank(),
	plot.background = element_rect(fill = "white", colour = NA), plot.caption = element_text(hjust = 0, colour = "grey40"),
	strip.text = element_text(face = "bold", hjust = 0), panel.spacing = unit(1.5, "lines")))
ggplot(p, aes(b, term, colour = spec)) +
	geom_vline(xintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_pointrange(aes(xmin = b - 1.96 * se, xmax = b + 1.96 * se), position = position_dodge(width = 0.6), size = 0.25, linewidth = 0.5) +
	facet_wrap(~outcome, scales = "free_x", ncol = 4) +
	scale_colour_manual(values = c("year x size" = "#2a78d6", "+ stock" = "#eb6834"), breaks = names(SPECS)) +
	labs(x = "Coefficient", y = NULL, title = "Launch-day returns of the launching stock and its rivals, by isolation and differentiation of the launch",
		caption = paste(
			"Rivals: other listed stocks that launched for a need within 0.4 of the launch's need in the 3 years before. z is the return over the stock's usual daily move.",
			"Least squares with year-by-size effects, then also stock effects. Lines are 95% intervals; standard errors clustered by stock (own) and by stock and date (rivals).", sep = "\n"))
ggsave("rivals.png", width = 13, height = 7, dpi = 150, device = ragg::agg_png)
