# Launches in the four quadrants by technology wave and by type of sender (quadrants.py):
# 100% stacked bars of each group's shares, left, and each quadrant's departure from the
# share among all launches with its 95% interval, right. Median rule -> waves.png,
# senders.png, with departures in points; top-quartile rule -> waves_q75.png,
# senders_q75.png, with departures as ratios.
#
#     Rscript plot.R
library(data.table)
library(ggplot2)
library(patchwork)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), panel.grid.major.x = element_blank(), legend.position = "top", legend.title = element_blank(),
	axis.title = element_text(face = "bold"), plot.background = element_rect(fill = "white", colour = NA),
	plot.caption = element_text(hjust = 0, colour = "grey40"), strip.text = element_text(face = "bold", hjust = 0),
	panel.spacing = unit(1.5, "lines")
))
CATS <- c(incremental = "Incremental\nsame need,\nsame technology", niche = "Niche\nnew need,\nsame technology",
	revolutionary = "Revolutionary\nsame need,\nnew technology", architectural = "Architectural\nnew need,\nnew technology",
	`no peers` = "No peers\nno earlier launch\nwithin 0.4")
COLOURS <- setNames(c("#257de0", "#f47230", "#00b894", "#f2a600", "grey70"), CATS)
WAVES <- c(mobile = "Mobile apps", cloud = "Cloud", saas = "SaaS", crypto = "Crypto and blockchain", iot = "Internet of things",
	wearables = "Wearables", xr = "AR and VR", big_data = "Big data", printing_3d = "3D printing", metaverse = "Metaverse",
	ai = "AI, keywords", genai = "Generative AI", agentic = "Agentic AI", ai_classifier = "AI, classifier",
	none = "No wave", all = "All launches")
FEATURES <- c(public = "Listing", releases_prior = "Earlier releases", age = "Age in years", revenue = "Revenue, SEC filers")
RULES <- list(
	median = list(x = "diff", lab = "Share minus the share among all launches (points)", ref = 0, trans = "identity", breaks = scales::breaks_extended(),
		rule = "High: above the median of the sample's launches of the same year."),
	q75 = list(x = "ratio", lab = "Share over the share among all launches (log scale)", ref = 1, trans = "log10", breaks = c(0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4),
		rule = "High: in the top quartile of the sample's launches of the same year; the quadrants are uneven by construction."))
caption <- paste(
	"New need: high isolation, the mean need distance to the 5 nearest earlier launches of other senders. New technology: high differentiation, the product distance to",
	"earlier launches of other senders within 0.4 in need distance, net of what need distance predicts. No peers: launches without such earlier launches.",
	"Launches of 2012 to 2026 by operating companies; n in brackets. Lines are 95% bootstrap intervals over senders.", sep = "\n")

draw <- function(d, rows, r, title, file, height) {
	d[, category := factor(CATS[category], CATS)]
	left <- ggplot(d, aes(share, label, fill = category)) +
		geom_col(width = 0.75, colour = "white", linewidth = 0.4, position = position_stack(reverse = TRUE)) +
		geom_text(aes(label = ifelse(share >= 8, sprintf("%.0f", share), "")), position = position_stack(vjust = 0.5, reverse = TRUE), size = 2.6, colour = "grey15") +
		scale_fill_manual(values = COLOURS, breaks = CATS) +
		scale_x_continuous(expand = expansion(0), breaks = seq(0, 100, 25)) +
		labs(x = "% of the group's launches", y = NULL) +
		guides(fill = guide_legend(nrow = 2, byrow = TRUE)) +
		theme(legend.text = element_text(size = 8), legend.key.size = unit(0.35, "cm"), plot.margin = margin(r = 18))
	right <- ggplot(d, aes(.data[[r$x]], label, colour = category)) +
		geom_vline(xintercept = r$ref, colour = "grey60", linewidth = 0.4) +
		geom_linerange(aes(xmin = xlo, xmax = xhi), linewidth = 0.5) +
		geom_point(size = 2) +
		scale_colour_manual(values = COLOURS, breaks = CATS) +
		scale_x_continuous(trans = r$trans, breaks = r$breaks) +
		labs(x = r$lab, y = NULL) +
		theme(axis.text.y = element_blank(), legend.position = "none", panel.grid.major.x = element_line(colour = "grey92"))
	if (rows) {
		left <- left + facet_grid(feature ~ ., scales = "free_y", space = "free_y", switch = "y") +
			theme(strip.placement = "outside", strip.text.y.left = element_text(angle = 0, face = "bold", hjust = 1))
		right <- right + facet_grid(feature ~ category, scales = "free_y", space = "free_y") + theme(strip.text.y = element_blank())
	} else {
		right <- right + facet_grid(. ~ category)
	}
	(left + right + plot_layout(widths = c(1, 2.4))) +
		plot_annotation(title = title, subtitle = r$rule, caption = caption)
	ggsave(file, width = 15, height = height, dpi = 150, device = ragg::agg_png)
}

w <- fread("waves.csv")
m <- w[rule == "median" & category == "architectural" & !group %in% c("none", "all")]
ord <- c("all", "none", m[order(share), group])
w[, label := factor(sprintf("%s (%s)", WAVES[group], formatC(n, big.mark = ",", format = "d")), unique(sprintf("%s (%s)", WAVES[ord], formatC(w[match(ord, group), n], big.mark = ",", format = "d"))))]
s <- fread("senders.csv", colClasses = c(group = "character"))
s[, label := factor(sprintf("%s (%s)", gsub("-", "–", sub(" and over$", "+", group)), formatC(n, big.mark = ",", format = "d")))]
s[, label := factor(label, rev(unique(label)))]
s[, feature := factor(FEATURES[feature], FEATURES)]
for (rule_name in names(RULES)) {
	r <- RULES[[rule_name]]
	sfx <- if (rule_name == "median") "" else "_q75"
	for (t in list(list(w, FALSE, "Quadrants of launches by technology wave", "waves", 6.8),
		list(s, TRUE, "Quadrants of launches by type of sender", "senders", 7.4))) {
		d <- copy(t[[1]][rule == rule_name])
		d[, c("xlo", "xhi") := if (r$x == "diff") list(lo - share_all, hi - share_all) else list(ratio_lo, ratio_hi)]
		draw(d, t[[2]], r, paste(t[[3]], if (rule_name == "median") "(median rule)" else "(top-quartile rule)"), paste0(t[[4]], sfx, ".png"), t[[5]])
	}
}
