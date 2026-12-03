# Differentiation, isolation and product variety by need-cluster age (age.py), one panel per
# cluster level: the level of each measure -> <measure>.png; relative to the year's mean
# -> <measure>_rel.png; against earlier launches in the cluster -> earlier.png; within bins of
# comparison launches -> peers.png; in large clusters and without AI launches -> checks.png;
# entrants and incumbents -> entrants.png, entrant_share.png; clusters born each year
# -> births.png.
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
	differentiation = "Differentiation: product distance to earlier launches of other senders\nwithin 0.4 in need distance, net of what need distance predicts",
	isolation = "Isolation: need distance to the 5 nearest earlier launches of other senders",
	variety = "Product variety: mean product distance between a cluster-year's launches\nof different senders, net of what need distance predicts")
SAMPLES <- c("all clusters" = "grey55", "born 2013+" = "grey10", "born 2013-2016" = "#9ec5f0", "born 2017-2020" = "#2a78d6", "born 2021+" = "#123f7a")
MIN_N <- c(launches = 100, cluster_years = 20, clusters = 10)
CLUSTERS <- "95% intervals from bootstrap resamples of the level's clusters, shown for the pooled lines."

d <- fread("age.csv", colClasses = c(bin = "character"))
d[, level := factor(paste(level, "clusters"), paste(c(128, 512, 2048, 8192), "clusters"))]
d <- d[n >= fifelse(measure %like% "variety", MIN_N[["cluster_years"]], MIN_N[["launches"]]) & clusters >= MIN_N[["clusters"]]]
age <- d[x == "age"][, age := as.integer(bin)]

for (m in names(MEASURES)) for (rel in c(FALSE, TRUE)) {
	s <- age[measure == paste0(m, if (rel) "_rel") & sample %in% names(SAMPLES)]
	s[, sample := factor(sample, names(SAMPLES))]
	unit <- if (m == "variety") "cluster-years" else "launches"
	ggplot(s, aes(age, mean, colour = sample)) +
		geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
		geom_ribbon(data = s[sample %in% c("all clusters", "born 2013+")], aes(ymin = lo, ymax = hi, fill = sample), colour = NA, alpha = 0.15) +
		geom_line(aes(linetype = sample %in% c("all clusters")), linewidth = 0.6) +
		geom_point(size = 1) +
		facet_wrap(~level, nrow = 1) +
		scale_colour_manual(values = SAMPLES) + scale_fill_manual(values = SAMPLES, guide = "none") +
		scale_linetype_manual(values = c(`FALSE` = "solid", `TRUE` = "22"), guide = "none") +
		labs(x = if (m == "variety") "Cluster age: calendar year minus birth year" else "Cluster age: whole years since the cluster's first launch",
			y = if (rel) "Relative to the year's mean" else "Mean",
			title = paste0(sub(":.*", "", MEASURES[[m]]), " by age of the need cluster", if (rel) ", relative to the year's mean"),
			subtitle = MEASURES[[m]],
			caption = paste(
				"Clusters at four levels; a cluster's birth is its first launch. Born 2013+: the main sample, clusters first seen after two full years of data. All clusters (dashed) includes clusters present from 2010, left-censored.",
				sprintf("Coloured lines: birth cohorts. Points with at least %d %s from %d clusters. %s", if (m == "variety") MIN_N[["cluster_years"]] else MIN_N[["launches"]],
					unit, MIN_N[["clusters"]], if (m == "variety") "Cluster-years with at least 5 launches from at least 3 senders; pairs of different senders only." else ""),
				CLUSTERS, sep = "\n"))
	ggsave(paste0(m, if (rel) "_rel", ".png"), width = 13, height = 5, dpi = 150, device = ragg::agg_png)
}

s <- d[x == "earlier" & (measure %in% c("differentiation_rel", "isolation_rel") | (measure == "differentiation_within" & sample == "born 2013+")) & sample %in% names(SAMPLES)]
s[, bin := factor(gsub("-", "–", bin), gsub("-", "–", c("0", "1-2", "3-9", "10-29", "30-99", "100-299", "300-999", "1000+")))]
s[, sample := factor(sample, names(SAMPLES))]
s[, measure := factor(measure, c("differentiation_rel", "differentiation_within", "isolation_rel"),
	c("Differentiation", "Differentiation,\nless the cluster's mean", "Isolation"))]
ggplot(s, aes(bin, mean, colour = sample, group = sample)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_ribbon(data = s[sample %in% c("all clusters", "born 2013+")], aes(ymin = lo, ymax = hi, fill = sample), colour = NA, alpha = 0.15) +
	geom_line(linewidth = 0.6) + geom_point(size = 1) +
	facet_grid(measure ~ level, scales = "free_y") +
	scale_colour_manual(values = SAMPLES) + scale_fill_manual(values = SAMPLES, guide = "none") +
	theme(axis.text.x = element_text(angle = 45, hjust = 1)) +
	labs(x = "Earlier launches in the cluster", y = "Relative to the year's mean",
		title = "Differentiation and isolation by the number of earlier launches in the need cluster",
		caption = paste("Earlier launches: launches of the cluster dated before the launch, of any sender. Middle row: clusters born 2013 or later, each launch also less its cluster's mean.",
			sprintf("Points with at least %d launches. %s", MIN_N[["launches"]], CLUSTERS), sep = "\n"))
ggsave("earlier.png", width = 13, height = 9.5, dpi = 150, device = ragg::agg_png)

PEERS <- c("1-9" = "#cde2f8", "10-29" = "#9ec5f0", "30-99" = "#2a78d6", "100+" = "#123f7a")
s <- age[measure %in% c("differentiation_rel", "differentiation_rel_peers") & (sample %like% "peers" | (sample == "born 2013+" & measure == "differentiation_rel_peers"))]
s[, line := fifelse(sample == "born 2013+", "all, relative to year and comparison bin", paste(sub(".*peers ", "", sample), "comparison launches"))]
s[, line := factor(line, c(paste(names(PEERS), "comparison launches"), "all, relative to year and comparison bin"))]
ggplot(s, aes(age, mean, colour = line)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_ribbon(data = s[sample == "born 2013+"], aes(ymin = lo, ymax = hi), fill = "grey10", colour = NA, alpha = 0.15) +
	geom_line(linewidth = 0.6) + geom_point(size = 1) +
	facet_wrap(~level, nrow = 1) +
	scale_colour_manual(values = c(setNames(PEERS, paste(names(PEERS), "comparison launches")), "all, relative to year and comparison bin" = "grey10")) +
	guides(colour = guide_legend(nrow = 2)) +
	labs(x = "Cluster age: whole years since the cluster's first launch", y = "Relative to the year's mean",
		title = "Differentiation by age of the need cluster, within bins of the number of comparison launches",
		subtitle = "Comparison launches: earlier launches of other senders within 0.4 in need distance, the launches differentiation averages over",
		caption = paste("Clusters born 2013 or later. Blue lines: launches with the given number of comparison launches, relative to the year's mean.",
			"Black: every launch relative to the mean of its year and comparison bin.",
			sprintf("Points with at least %d launches. 95%% interval for the black line from bootstrap resamples of clusters.", MIN_N[["launches"]]), sep = "\n"))
ggsave("peers.png", width = 13, height = 5.2, dpi = 150, device = ragg::agg_png)

CHECKS <- c("born 2013+" = "All launches", "born 2013+, 30+ launches" = "Clusters with 30 or more launches", "born 2013+, no AI" = "Without AI launches")
s <- age[measure %in% c("differentiation", "differentiation_rel", "differentiation_within") & sample %in% names(CHECKS)]
s[, sample := factor(CHECKS[sample], CHECKS)]
s[, measure := factor(measure, c("differentiation", "differentiation_rel", "differentiation_within"),
	c("Differentiation", "Relative to the year's mean", "Relative to the year's mean,\nless the cluster's mean"))]
ggplot(s, aes(age, mean, colour = sample, fill = sample)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_ribbon(aes(ymin = lo, ymax = hi), colour = NA, alpha = 0.15) +
	geom_line(linewidth = 0.6) + geom_point(size = 1) +
	facet_grid(measure ~ level, scales = "free_y") +
	scale_colour_manual(values = c("grey10", "#2a78d6", "#eb6834")) + scale_fill_manual(values = c("grey10", "#2a78d6", "#eb6834")) +
	labs(x = "Cluster age: whole years since the cluster's first launch", y = NULL,
		title = "Differentiation by age of the need cluster: large clusters only, and without AI launches",
		caption = paste("Clusters born 2013 or later. Without AI launches, the year's mean is over non-AI launches.", CLUSTERS, sep = "\n"))
ggsave("checks.png", width = 13, height = 10, dpi = 150, device = ragg::agg_png)

s <- age[measure %in% c("differentiation", "differentiation_rel", "isolation", "isolation_rel") & sample %in% c("born 2013+, entrants", "born 2013+, incumbents")]
s[, sample := factor(sample, c("born 2013+, entrants", "born 2013+, incumbents"), c("Entrants: sender's first launch in the cluster", "Incumbents: sender launched in the cluster before"))]
s[, measure := factor(measure, c("differentiation", "differentiation_rel", "isolation", "isolation_rel"),
	c("Differentiation", "Differentiation,\nrelative to the year", "Isolation", "Isolation,\nrelative to the year"))]
ggplot(s, aes(age, mean, colour = sample, fill = sample)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_ribbon(aes(ymin = lo, ymax = hi), colour = NA, alpha = 0.15) +
	geom_line(linewidth = 0.6) + geom_point(size = 1) +
	facet_grid(measure ~ level, scales = "free_y") +
	scale_colour_manual(values = c("#eb6834", "#2a78d6")) + scale_fill_manual(values = c("#eb6834", "#2a78d6")) +
	labs(x = "Cluster age: whole years since the cluster's first launch", y = NULL,
		title = "Differentiation and isolation of entrants and incumbents by age of the need cluster",
		caption = paste("Clusters born 2013 or later. Senders as normalised in 09-need-expansion.", sprintf("Points with at least %d launches. %s", MIN_N[["launches"]], CLUSTERS), sep = "\n"))
ggsave("entrants.png", width = 13, height = 10, dpi = 150, device = ragg::agg_png)

s <- age[measure == "entrant" & sample %in% c("all clusters", "born 2013+")]
ggplot(s, aes(age, mean, colour = sample, fill = sample)) +
	geom_ribbon(aes(ymin = lo, ymax = hi), colour = NA, alpha = 0.15) +
	geom_line(linewidth = 0.6) + geom_point(size = 1) +
	facet_wrap(~level, nrow = 1) +
	scale_colour_manual(values = SAMPLES) + scale_fill_manual(values = SAMPLES) +
	scale_y_continuous(labels = scales::percent, limits = c(0, 1)) +
	labs(x = "Cluster age: whole years since the cluster's first launch", y = "Entrants' share of launches",
		title = "Share of launches by senders new to the need cluster, by age of the cluster",
		caption = paste("Entrant: the sender has no earlier launch in the cluster. For all clusters, senders active before 2010 count as entrants at their first launch in the data.", CLUSTERS, sep = "\n"))
ggsave("entrant_share.png", width = 13, height = 4.5, dpi = 150, device = ragg::agg_png)

b <- fread("births.csv")
b[, level := factor(paste(level, "clusters"), paste(sort(unique(level)), "clusters"))]
b[, share := clusters / sum(clusters), by = level]
ggplot(b, aes(birth_year, share)) +
	geom_col(fill = "#2a78d6", width = 0.8) +
	facet_wrap(~level, nrow = 2) +
	scale_y_continuous(labels = scales::percent) +
	labs(x = "Year of the cluster's first launch", y = "Share of the level's clusters",
		title = "Birth years of need clusters by level",
		caption = "Levels 16 to 128 are the clusters of 11-ai-needs; 512 to 8192 are k-means on the launches' first needs. The data start in January 2010.")
ggsave("births.png", width = 13, height = 6, dpi = 150, device = ragg::agg_png)
