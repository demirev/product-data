library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

HORIZON <- "2y"
MIN_POOLED <- 100
MIN_YEAR <- 30
labels <- c(mobile = "Mobile apps", cloud = "Cloud", saas = "SaaS", big_data = "Big data", iot = "Internet of things",
	printing_3d = "3D printing", wearables = "Wearables", xr = "VR / AR", metaverse = "Metaverse", crypto = "Crypto",
	genai = "Generative AI", agentic = "Agentic AI", ai = "Any AI (keywords)", ai_model = "AI (classifier)")
theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank(),
	axis.title = element_text(face = "bold"), plot.background = element_rect(fill = "white", colour = NA),
	plot.caption = element_text(hjust = 0, colour = "grey40"), strip.text = element_text(face = "bold", hjust = 0)
))
definition <- "Similarity: cosine between product descriptions, counted from 0.5 up and between different senders. Scores are logs, centred on the launches of the same calendar year."

d <- fread("technologies.csv")[horizon == HORIZON & n >= MIN_POOLED]
d[, label := factor(labels[technology], labels[d[score == "importance"][order(mean), technology]])]
d[, measure := factor(score, c("novelty", "impact", "importance"), c(
	"Novelty: low similarity to launches\nof the previous 5 years",
	"Impact: high similarity to launches\nof the next 2 years",
	"Importance: impact plus novelty\n(forward over backward similarity)"))]
ggplot(d, aes(mean, label)) +
	geom_vline(xintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_linerange(aes(xmin = lo, xmax = hi), colour = "#2a78d6", linewidth = 0.5) +
	geom_point(colour = "#2a78d6", size = 2) +
	facet_wrap(~measure) +
	theme(panel.grid.major.y = element_blank(), panel.spacing.x = unit(1.5, "lines")) +
	labs(x = "Mean score of the technology's launches, relative to all launches of the same years (log points)", y = NULL,
		title = "Novelty, impact and importance of launches by technology",
		caption = paste(definition,
			sprintf("Launches of 2016 to 2024; technologies with at least %d launches in those years. Lines are 95%% bootstrap intervals over senders.", MIN_POOLED), sep = "\n"))
ggsave("technologies.png", width = 12, height = 5.5, dpi = 150, device = ragg::agg_png)

series <- c("Novelty (previous 5 years)", "Impact (next 2 years)", "Importance (impact plus novelty)")
y <- fread("yearly.csv")[score %in% c("novelty", paste0(c("impact_", "importance_"), HORIZON)) & technology %in% names(labels) & n >= MIN_YEAR]
y <- y[technology %in% y[, uniqueN(year), by = technology][V1 >= 4, technology]]
y[, label := factor(labels[technology], labels)]
y[, measure := factor(sub("_.*", "", score), c("novelty", "impact", "importance"), series)]
ggplot(y, aes(year, mean, colour = measure)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_line(linewidth = 0.8) +
	geom_point(size = 1.4) +
	facet_wrap(~label, ncol = 4) +
	scale_x_continuous(breaks = seq(2012, 2026, 4)) +
	scale_colour_manual(values = setNames(c("#2a78d6", "#eb6834", "#1baf7a"), series)) +
	labs(x = NULL, y = "Mean score relative to all launches of the year (log points)",
		title = "Novelty, impact and importance of each technology's launches by year",
		caption = paste(definition,
			sprintf("Years in which the technology has at least %d launches. Novelty starts in 2016, when five earlier years are in the data; impact ends in 2024, and importance needs both.", MIN_YEAR), sep = "\n"))
ggsave("yearly.png", width = 12, height = 7, dpi = 150, device = ragg::agg_png)

o <- fread("overall.csv")[, horizon := factor(horizon, c("1y", "2y", "5y"), c("Next 1 year", "Next 2 years", "Next 5 years"))]
ggplot(o, aes(year, mean, colour = horizon, fill = horizon)) +
	geom_ribbon(aes(ymin = lo, ymax = hi), alpha = 0.15, colour = NA) +
	geom_line(linewidth = 0.8) +
	geom_point(size = 1.6) +
	scale_x_continuous(breaks = 2016:2025) +
	scale_colour_manual(values = c("#eb6834", "#2a78d6", "#1baf7a"), aesthetics = c("colour", "fill")) +
	labs(x = NULL, y = "Mean importance of the year's launches (log points)",
		title = "Importance of launches by year",
		subtitle = "Similarity to later launches over similarity to launches of the previous 5 years, each per launch in its window",
		caption = paste("Similarity: cosine between product descriptions, counted from 0.5 up and between different senders. Bands are 95% bootstrap intervals over senders.",
			"The level of a line depends on the length of its forward window; the comparison is between years along one line.", sep = "\n"))
ggsave("overall.png", width = 10, height = 5.5, dpi = 150, device = ragg::agg_png)
