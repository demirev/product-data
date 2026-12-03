library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

RADIUS <- 0.4
M <- 100
labels <- c(mobile = "Mobile apps", cloud = "Cloud", saas = "SaaS", big_data = "Big data", iot = "Internet of things",
	printing_3d = "3D printing", wearables = "Wearables", xr = "VR / AR", metaverse = "Metaverse", crypto = "Crypto",
	genai = "Generative AI", agentic = "Agentic AI", ai = "Any AI (keywords)", ai_model = "AI (classifier)")
cols <- c("All launches of the technology" = "#2a78d6", "Without needs that name the technology" = "#eb6834")
theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), panel.grid.major.y = element_blank(),
	legend.position = "top", legend.title = element_blank(),
	plot.background = element_rect(fill = "white", colour = NA)
))

reach <- fread("reach.csv")[radius == RADIUS & m == M & target == "stock", .(technology, needs, n = n_tech, ratio, lo = ratio_lo, hi = ratio_hi,
	measure = sprintf("Reach: need space covered by %d launches,\nrelative to other launches", M))]
new <- fread("novelty.csv")[radius == RADIUS & !is.na(new_ratio), .(technology, needs, n = new_n_tech, ratio = new_ratio, lo = new_lo, hi = new_hi,
	measure = "New needs: share of launches opening a need,\nrelative to other launches")]
d <- rbind(reach, new)
d[, measure := factor(measure, unique(measure))]
d[, needs := factor(needs, c("all", "unnamed"), names(cols))]
d[, label := factor(labels[technology], rev(labels))]
# Intervals reaching zero cannot be drawn on a log axis
d[, lo := pmax(lo, 0.1)]
ggplot(d[ratio > 0], aes(ratio, label, colour = needs)) +
	geom_vline(xintercept = 1, colour = "grey60", linewidth = 0.4) +
	geom_linerange(aes(xmin = lo, xmax = hi), position = position_dodge(width = 0.5), linewidth = 0.5) +
	geom_point(position = position_dodge(width = 0.5), size = 2) +
	facet_wrap(~measure, scales = "free_x") +
	scale_x_log10(breaks = c(0.1, 0.25, 0.5, 1, 2, 4, 8)) +
	scale_colour_manual(values = cols) +
	labs(x = "Ratio to launches of the same years that match no technology (log scale)", y = NULL, caption = paste(
		sprintf("Radius %.1f (cosine distance). Reach: technologies with at least %d launches in their wave; lines span 95%% of draws.", RADIUS, M),
		"New needs: no launch before the wave within the radius, and a follower from another sender within one year; lines are 95% bootstrap intervals over senders, cut at 0.1.", sep = "\n"))
ggsave("technologies.png", width = 12, height = 6, dpi = 150)

# Two-by-two: reach against new needs, all launches of each technology
q <- merge(reach[needs == "all", .(technology, n, reach = ratio)], new[needs == "all" & n >= M, .(technology, new = ratio)], by = "technology")
q[, `:=`(label = labels[technology], family = fifelse(technology %in% c("ai", "ai_model", "genai", "agentic"), "AI", "Other technologies"),
	# Waves that start in 2011 have almost no launches before them
	judged = !technology %in% c("mobile", "cloud"))]
split <- median(q$reach)
xr <- c(0.5, 8)
yr <- c(split - 0.34, split + 0.34)
corner <- data.table(
	x = xr[c(1, 2, 1, 2)], y = yr[c(2, 2, 1, 1)], hjust = c(0, 1, 0, 1), vjust = c(1, 1, 0, 0),
	text = c("NEW WAY TO SERVE\nEXISTING NEEDS", "BROAD, AND OPENS\nNEW NEEDS", "IMPROVEMENT WITHIN\nA FEW AREAS", "OPENS ITS\nOWN CORNER"))
ggplot(q, aes(new, reach)) +
	annotate("rect", xmin = 1, xmax = xr[2], ymin = split, ymax = yr[2], fill = "#f0efec") +
	annotate("segment", x = 1, xend = 1, y = yr[1], yend = yr[2], colour = "grey60", linewidth = 0.4) +
	annotate("segment", x = xr[1], xend = xr[2], y = split, yend = split, colour = "grey60", linewidth = 0.4) +
	geom_text(data = corner, aes(x, y, label = text, hjust = hjust, vjust = vjust), colour = "grey65", fontface = "bold", size = 4.6, lineheight = 0.95) +
	geom_point(aes(size = n, fill = family, alpha = judged), shape = 21, colour = "white", stroke = 0.8) +
	ggrepel::geom_text_repel(aes(label = sprintf("%s (%s)", label, format(n, big.mark = ",", trim = TRUE)), point.size = n), size = 3.6, colour = "grey15",
		point.padding = 0.5, box.padding = 0.5, force = 2, min.segment.length = 0.3, segment.colour = "grey60", seed = 2) +
	scale_x_log10(limits = xr, breaks = c(0.5, 1, 2, 4, 8), expand = c(0.02, 0)) +
	scale_y_continuous(limits = yr, breaks = seq(0.4, 0.9, 0.1), expand = c(0.02, 0)) +
	continuous_scale(aesthetics = c("size", "point.size"), palette = scales::abs_area(22), rescaler = scales::rescale_max, guide = "none") +
	scale_fill_manual(values = c("AI" = "#eb6834", "Other technologies" = "#2a78d6"), guide = guide_legend(override.aes = list(size = 5))) +
	scale_alpha_manual(values = c(`TRUE` = 0.9, `FALSE` = 0.3), guide = "none") +
	theme(panel.grid = element_blank(), axis.title = element_text(face = "bold")) +
	labs(x = "NEW NEEDS: launches opening a need, relative to other launches of the same years (log scale)  →",
		y = "REACH: need space covered, relative to other launches  →", caption = paste(
		sprintf("Bubble area and the number in brackets: launches of the technology in its wave. Radius %.1f; reach from %d launches. Horizontal line: median reach of the technologies shown.", RADIUS, M),
		"Faded: mobile apps and cloud, whose waves start in 2011, too early to tell new needs from existing ones.",
		sprintf("Not shown: technologies with fewer than %d launches in their wave, or fewer than %d with a year of follow-up (agentic AI).", M, M), sep = "\n"))
ggsave("quadrants.png", width = 11, height = 8, dpi = 150)
