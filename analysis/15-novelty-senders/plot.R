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
definition <- "Similarity: cosine between product descriptions, counted from 0.5 up and between different senders."
sample <- "Launches of 2016 to 2024 by operating companies. Releases are those on the wire before the launch; age is known for 43% of launches."
interval <- "Lines are 95% bootstrap intervals over senders."

d <- fread("bins.csv", colClasses = c(bin = "character"))
d[, bin := factor(gsub("-", "–", bin), unique(gsub("-", "–", bin)))]
d[, feature := factor(feature, c("releases_prior", "age"), c("Sender's earlier releases", "Sender's age in years"))]
d[, known := bin != "unknown"]

s <- d[measure %in% c("novelty", "impact", "importance")]
s[, measure := factor(measure, c("novelty", "impact", "importance"), c(
	"Novelty: low similarity to\nlaunches of the previous 5 years",
	"Impact: high similarity to\nlaunches of the next 2 years",
	"Importance: impact plus novelty"))]
ggplot(s, aes(bin, mean, colour = known)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_linerange(aes(ymin = lo, ymax = hi), linewidth = 0.5) +
	geom_point(size = 2) +
	facet_grid(measure ~ feature, scales = "free", switch = "y") +
	scale_colour_manual(values = c(`TRUE` = "#2a78d6", `FALSE` = "grey55"), guide = "none") +
	theme(strip.placement = "outside", strip.text.y.left = element_text(angle = 90, hjust = 0.5)) +
	labs(x = NULL, y = NULL,
		title = "Novelty, impact and importance of launches by the sender's release history and age",
		subtitle = "Mean score relative to all launches of the same year (log points)",
		caption = paste(definition, sample, interval, sep = "\n"))
ggsave("scores.png", width = 11, height = 8, dpi = 150, device = ragg::agg_png)

ggplot(d[measure == "isolated"], aes(bin, mean, colour = known)) +
	geom_linerange(aes(ymin = lo, ymax = hi), linewidth = 0.5) +
	geom_point(size = 2.2) +
	facet_wrap(~feature, scales = "free_x") +
	scale_colour_manual(values = c(`TRUE` = "#2a78d6", `FALSE` = "grey55"), guide = "none") +
	scale_y_continuous(limits = c(0, NA), expand = expansion(mult = c(0, 0.05))) +
	labs(x = NULL, y = "Share of the group's launches (%)",
		title = "Launches with no similar launch in the previous 5 years",
		caption = paste(definition, sample, interval, sep = "\n"))
ggsave("isolated.png", width = 11, height = 4.8, dpi = 150, device = ragg::agg_png)

groups <- c(top_isolated = "No similar earlier launch", top_ai = "AI launch with a similar earlier launch", top_other = "Other")
t <- d[measure %in% names(groups)]
t[, group := factor(groups[measure], rev(groups))]
ggplot(t, aes(bin, mean)) +
	geom_col(aes(fill = group), width = 0.7) +
	geom_hline(yintercept = 10, colour = "grey30", linewidth = 0.4, linetype = "dashed") +
	geom_linerange(data = d[measure == "top"], aes(ymin = lo, ymax = hi), colour = "grey20", linewidth = 0.5) +
	facet_wrap(~feature, scales = "free_x") +
	scale_fill_manual(values = setNames(c("#2a78d6", "#eb6834", "grey75"), groups), breaks = unname(groups)) +
	scale_y_continuous(expand = expansion(mult = c(0, 0.05))) +
	labs(x = NULL, y = "Share of the group's launches (%)",
		title = "Launches in the top decile of importance among the launches of their year",
		caption = paste(definition, sample, "The dashed line is the share over all launches; lines are 95% bootstrap intervals over senders for the whole bar.", sep = "\n"))
ggsave("top.png", width = 11, height = 5.2, dpi = 150, device = ragg::agg_png)

p <- fread("persistence.csv")
p[, gap := factor(gap, gap)]
ggplot(p, aes(gap, corr)) +
	geom_hline(yintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_linerange(aes(ymin = lo, ymax = hi), colour = "#2a78d6", linewidth = 0.5) +
	geom_point(colour = "#2a78d6", size = 2.2) +
	labs(x = "Time between the launch and the sender's earlier launches", y = "Correlation",
		title = "Importance of a launch and mean importance of the sender's earlier launches",
		caption = paste(definition, "Launches of 2016 to 2024 by operating companies with an earlier launch in the range.", interval, sep = "\n"))
ggsave("persistence.png", width = 8, height = 4.8, dpi = 150, device = ragg::agg_png)
