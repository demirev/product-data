# Isolation and differentiation of launches by each feature of correlates.py: one figure per
# feature, isolation left and differentiation right -> <feature>.png; the same with
# isolation and differentiation on the x axis, as bin scatters over the launches that have
# the feature -> <feature>_binscatter.png; and the two against each other, launch by launch
# -> scatter.png; the share of the most isolated and most differentiated launches by how
# established the sender is (top.py) -> top_share_<feature>.png, top_rate.png.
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
FEATURES <- c(
	releases_prior = "the sender's releases before the launch",
	age = "the sender's age in years",
	rd_industry = "R&D over revenue of the sender's three-digit SIC industry",
	rd_firm = "the sender's R&D over revenue (SEC filers)",
	revenue = "the sender's revenue (SEC filers)",
	margin_firm = "the sender's operating margin (SEC filers)",
	gross_firm = "the sender's gross margin (SEC filers)",
	margin_industry = "mean operating margin of the sender's three-digit SIC industry",
	gross_industry = "mean gross margin of the sender's three-digit SIC industry",
	car = "the stock's launch-day return over the market",
	value = "the launch's stock-market value",
	public = "whether the sender is listed",
	ai = "the AI classifier's flag",
	isolation = "decile of isolation within the year")
MEASURES <- c(
	isolation = "Isolation: need distance to the 5 nearest\nearlier launches of other senders",
	differentiation = "Differentiation: product distance to earlier launches of other\nsenders within 0.4 in need distance, net of what need distance predicts")
caption <- paste(
	"Cosine distances, minus the mean over the sample's launches of the same year. Differentiation leaves out launches without such earlier launches.",
	"Launches of 2012 to 2026 by operating companies; n under each group counts launches with isolation. Unknown in grey.",
	"Lines are 95% bootstrap intervals over senders.", sep = "\n")

d <- fread("bins.csv", colClasses = c(bin = "character"))
d[, known := bin != "unknown"]
for (f in names(FEATURES)) {
	s <- d[feature == f]
	s[, bin := sub(" and over$", "+", gsub("-", "–", bin))]
	s[, label := factor(bin, unique(bin), paste0(unique(bin), "\n", format(s[measure == "isolation", n], big.mark = ",")))]
	s[, measure := factor(MEASURES[measure], MEASURES)]
	ggplot(s, aes(label, mean, colour = known)) +
		geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
		geom_linerange(aes(ymin = lo, ymax = hi), linewidth = 0.5) +
		geom_point(size = 2.2) +
		facet_wrap(~measure, scales = "free_y") +
		scale_colour_manual(values = c(`TRUE` = "#2a78d6", `FALSE` = "grey55"), guide = "none") +
		labs(x = NULL, y = "Relative to the year's mean",
			title = paste("Isolation and differentiation of launches by", FEATURES[[f]]), caption = caption)
	ggsave(paste0(f, ".png"), width = 11, height = 4.8, dpi = 150, device = ragg::agg_png)
}

l <- as.data.table(arrow::read_parquet("launches.parquet", col_select = c("isolation", "differentiation")))[!is.na(differentiation)]
ggplot(l, aes(isolation, differentiation)) +
	geom_point(size = 0.3, alpha = 0.06, colour = "#2a78d6") +
	geom_smooth(method = "lm", formula = y ~ x, colour = "grey20", linewidth = 0.6) +
	labs(x = MEASURES[["isolation"]], y = MEASURES[["differentiation"]],
		title = "Isolation and differentiation of launches",
		subtitle = sprintf("%s launches; rank correlation %.2f; line is the least-squares fit",
			format(nrow(l), big.mark = ","), cor(l$isolation, l$differentiation, method = "spearman")),
		caption = "Cosine distances, minus the mean over the sample's launches of the same year.\nLaunches of 2012 to 2026 by operating companies.")
ggsave("scatter.png", width = 8, height = 7, dpi = 150, device = ragg::agg_png)

YS <- list(
	releases_prior = list("Sender's earlier releases, log10(1 + n)", function(v) log10(1 + v)),
	age = list("Sender's age, log10(1 + years)", function(v) log10(1 + v)),
	rd_industry = list("Industry R&D over revenue (%)", function(v) 100 * v),
	rd_firm = list("Sender's R&D over revenue (%)", function(v) 100 * v),
	revenue = list("Sender's revenue, log10 USD", log10),
	margin_firm = list("Sender's operating margin (%)", function(v) 100 * v),
	gross_firm = list("Sender's gross margin (%)", function(v) 100 * v),
	margin_industry = list("Industry operating margin (%)", function(v) 100 * v),
	gross_industry = list("Industry gross margin (%)", function(v) 100 * v),
	car = list("Launch-day return over the market (%)", function(v) 100 * v),
	value = list("Launch's stock-market value, log10 $m", log10),
	public = list("Listed sender (% of launches)", function(v) 100 * v),
	ai = list("AI launch (% of launches)", function(v) 100 * v))
BIN_COUNT <- 20
l <- as.data.table(arrow::read_parquet("launches.parquet"))
for (f in names(YS)) {
	y <- YS[[f]][[2]](as.numeric(l[[f]]))
	if (!f %in% c("public", "ai")) y <- pmin(pmax(y, quantile(y, 0.01, na.rm = TRUE)), quantile(y, 0.99, na.rm = TRUE))
	s <- rbind(data.table(measure = "isolation", x = l$isolation, y = y), data.table(measure = "differentiation", x = l$differentiation, y = y))[!is.na(x) & !is.na(y)]
	s[, label := sprintf("%s\nn = %s, correlation %.3f", MEASURES[measure], format(.N, big.mark = ","), cor(x, y)), by = measure]
	s[, label := factor(label, unique(label))]
	s[, bin := ceiling(BIN_COUNT * frank(x, ties.method = "first") / .N), by = measure]
	b <- s[, .(x = mean(x), y = mean(y)), by = .(label, bin)]
	ggplot(s, aes(x, y)) +
		geom_point(size = 0.3, alpha = 0.05, colour = "grey60") +
		geom_smooth(method = "lm", formula = y ~ x, colour = "grey20", linewidth = 0.6) +
		geom_point(data = b, colour = "#2a78d6", size = 2) +
		facet_wrap(~label, scales = "free_x") +
		labs(x = "Relative to the year's mean", y = YS[[f]][[1]],
			title = paste("Isolation and differentiation of launches against", FEATURES[[f]]),
			caption = paste(
				sprintf("Blue: means over %d equal-count bins of the x variable. Grey: launches. Line: least-squares fit over the launches, with its 95%% band.", BIN_COUNT),
				"Launches without the variable are left out; continuous variables are capped at their 1st and 99th percentiles.",
				"Cosine distances, minus the mean over the sample's launches of the same year. Launches of 2012 to 2026 by operating companies.", sep = "\n"))
	ggsave(paste0(f, "_binscatter.png"), width = 11, height = 5.2, dpi = 150, device = ragg::agg_png)
}

GROUP_FEATURES <- c(releases_prior = "Sender's earlier releases", age = "Sender's age in years")
TOP_MEASURES <- c(isolation = "Most isolated tenth of the year's launches", differentiation = "Most differentiated tenth of the year's launches")
blues <- c("#9ec5f0", "#5a9be0", "#2a78d6", "#123f7a")
t <- fread("top.csv", colClasses = c(group = "character"))
t[, group := gsub("-", "–", group)]
t[, measure := factor(TOP_MEASURES[measure], TOP_MEASURES)]
t <- melt(t, measure.vars = c("share_top", "share_all"), variable.name = "of", value.name = "share")
t[, of := factor(of, c("share_top", "share_all"), c("Share of the top tenth", "Share of all launches"))]
for (f in names(GROUP_FEATURES)) {
	s <- t[feature == f]
	s[, group := factor(group, unique(group))]
	ggplot(s, aes(year, share, colour = group, linetype = of)) +
	geom_line(linewidth = 0.7) +
	facet_wrap(~measure) +
	scale_colour_manual(values = tail(blues, nlevels(s$group)), name = GROUP_FEATURES[[f]]) +
	scale_linetype_manual(values = c("solid", "22")) +
	scale_y_continuous(limits = c(0, NA), expand = expansion(mult = c(0, 0.05))) +
	guides(colour = guide_legend(title.position = "left"), linetype = guide_legend(title = NULL)) +
	theme(legend.title = element_text(face = "bold"), legend.box = "vertical") +
	labs(x = NULL, y = "% of the year's launches",
		title = paste("Who makes the most isolated and the most differentiated launches, by", tolower(GROUP_FEATURES[[f]])),
		subtitle = "Solid: the group's share of the year's top tenth. Dashed: its share of all the year's launches.\nA group above its dashed line is over-represented at the top.",
		caption = paste(
			"Top tenth: launches in the top decile of the measure among the launches of their year that have it. Groups by the sender at the launch; age is known for 44% of launches.",
			"Earlier releases count from the start of the corpus in late 2010, so early years have fewer senders with many releases.", sep = "\n"))
	ggsave(paste0("top_share_", f, ".png"), width = 11, height = 5.6, dpi = 150, device = ragg::agg_png)
}

r <- fread("top_pooled.csv", colClasses = c(group = "character"))
r[, group := gsub("-", "–", group)]
r[, group := factor(group, unique(group))]
r[, feature := factor(GROUP_FEATURES[feature], GROUP_FEATURES)]
r[, measure := factor(TOP_MEASURES[measure], TOP_MEASURES)]
ggplot(r, aes(group, rate)) +
	geom_hline(yintercept = 10, colour = "grey30", linewidth = 0.4, linetype = "dashed") +
	geom_linerange(aes(ymin = lo, ymax = hi), colour = "#2a78d6", linewidth = 0.5) +
	geom_point(colour = "#2a78d6", size = 2.2) +
	facet_grid(measure ~ feature, scales = "free_x", switch = "y") +
	theme(strip.placement = "outside", strip.text.y.left = element_text(angle = 90, hjust = 0.5)) +
	labs(x = NULL, y = "% of the group's launches in the top tenth",
		title = "Share of each group's launches that are among the most isolated or most differentiated",
		subtitle = "Pooled over 2012 to 2026. The dashed line at 10% is the rate if the measure were unrelated to the grouping.",
		caption = "Lines are 95% bootstrap intervals over senders. Launches by operating companies; age is known for 44% of launches.")
ggsave("top_rate.png", width = 11, height = 7.5, dpi = 150, device = ragg::agg_png)
