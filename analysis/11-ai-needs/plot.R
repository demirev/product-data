library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank(),
	axis.title = element_text(face = "bold"), plot.background = element_rect(fill = "white", colour = NA)
))
SELF <- "build, run and govern AI systems"

for (f in c("ai_needs", "ai_needs_post_nov2022")) {
	d <- as.data.table(readxl::read_excel(paste0(f, ".xlsx"), sheet = "128"))
	top <- as.data.table(readxl::read_excel(paste0(f, ".xlsx"), sheet = "8"))[order(-ai)]
	# Scatter carries three hues at most: the three largest top-level needs, the rest grey
	cols <- setNames(c("#2a78d6", "#eb6834", "#1baf7a", "#b5b3ab"), c(top$name[1:3], "Other needs"))
	d[, group := factor(fifelse(c8 %in% top$c8[1:3], top$name[match(c8, top$c8)], "Other needs"), names(cols))]
	d[, total := ai + nonai]
	zero <- d[ai == 0]
	d <- d[ai > 0]
	big_low <- d[lift < 0.25][order(-total)][1:4, name]
	d[, label := fifelse(rank(-ai, ties.method = "first") <= 10 | rank(-lift, ties.method = "first") <= 3 | name %in% big_low,
		fifelse(name == SELF, paste0(name, "\n(needs that exist because of AI)"), sapply(strwrap(name, 26, simplify = FALSE), paste, collapse = "\n")), "")]
	ggplot(d, aes(ai_share_of_all, lift)) +
		geom_hline(yintercept = 1, colour = "grey60", linewidth = 0.4) +
		geom_point(aes(size = total, fill = group), shape = 21, colour = "white", stroke = 0.6, alpha = 0.9) +
		ggrepel::geom_text_repel(aes(label = label, point.size = total), size = 3.2, colour = "grey15", lineheight = 0.9,
			point.padding = 0.3, box.padding = 0.5, force = 10, force_pull = 0.3, max.iter = 1e6, max.time = 20, min.segment.length = 0.2, segment.colour = "grey60", max.overlaps = Inf, seed = 1) +
		annotate("text", x = min(d$ai_share_of_all), y = c(1.12, 0.89), hjust = 0, vjust = c(0, 1), size = 3, colour = "grey45",
			label = c("more common among AI launches than among other launches", "less common among AI launches")) +
		scale_x_log10(breaks = c(0.0003, 0.001, 0.003, 0.01, 0.03, 0.1), labels = c("0.03%", "0.1%", "0.3%", "1%", "3%", "10%"), expand = expansion(mult = c(0.03, 0.15))) +
		scale_y_log10(breaks = c(0.01, 0.03, 0.1, 0.3, 1, 3, 10, 30), labels = scales::label_number(drop0trailing = TRUE)) +
		continuous_scale(aesthetics = c("size", "point.size"), palette = scales::area_pal(c(1, 12)), guide = "none") +
		scale_fill_manual(values = cols, drop = FALSE, guide = guide_legend(override.aes = list(size = 5))) +
		labs(x = "Share of AI launches with a need in the cluster (log scale)  →",
			y = "Lift: AI share over the share among non-AI launches of the same years (log scale)  →",
			title = sprintf("Needs served by AI launches, %s", if (f == "ai_needs") "2017–2026" else "December 2022 – October 2026"),
			subtitle = "One point per need cluster (128 clusters); colour gives the top-level cluster it belongs to",
			caption = paste(c(
				"Point area: all launches in the cluster. Labelled: the 10 clusters with the most AI launches, the 3 with the highest lift, and the 4 largest with lift below 0.25.",
				strwrap(sprintf("Not shown (no AI launches): %s.", paste(zero$name, collapse = "; ")), 190)), collapse = "\n")) +
		theme(plot.caption = element_text(hjust = 0, colour = "grey40"))
	ggsave(paste0(f, ".png"), width = 12, height = 8.5, dpi = 150, device = ragg::agg_png)

	# Cluster size against AI share within the cluster, with the AI share of all launches with needs
	r <- as.data.table(arrow::read_parquet("../08-need-map/releases.parquet", col_select = c("date", "ai", "needs")))
	overall <- r[lengths(needs) > 0 & date >= if (f == "ai_needs") "2017-01-01" else "2022-12-01", mean(ai)]
	a <- rbind(d, zero, fill = TRUE)[is.na(label), label := ""]
	ggplot(a, aes(total, ai_share_in_cluster)) +
		geom_hline(yintercept = overall, colour = "grey60", linewidth = 0.4, linetype = "dashed") +
		annotate("text", x = min(a$total), y = overall, hjust = 0, vjust = -0.5, size = 3, colour = "grey45",
			label = sprintf("all launches: %.0f%% AI", 100 * overall)) +
		geom_point(aes(fill = group), size = 3.2, shape = 21, colour = "white", stroke = 0.6, alpha = 0.9) +
		ggrepel::geom_text_repel(aes(label = label), size = 3.2, colour = "grey15", lineheight = 0.9, point.size = 3.2,
			point.padding = 0.3, box.padding = 0.5, force = 10, force_pull = 0.3, max.iter = 1e6, max.time = 20, min.segment.length = 0.2, segment.colour = "grey60", max.overlaps = Inf, seed = 1) +
		scale_x_log10(labels = scales::label_comma(), expand = expansion(mult = c(0.03, 0.1))) +
		scale_y_sqrt(breaks = c(0, 0.01, 0.05, 0.1, 0.25, 0.5, 0.75), labels = scales::label_percent(accuracy = 1)) +
		scale_fill_manual(values = cols, drop = FALSE, guide = guide_legend(override.aes = list(size = 5))) +
		labs(x = "Launches with a need in the cluster (log scale)  →", y = "AI launches as a share of the cluster's launches (square-root scale)  →",
			title = sprintf("Size of need clusters and their AI share, %s", if (f == "ai_needs") "2017–2026" else "December 2022 – October 2026"),
			subtitle = "One point per need cluster (128 clusters); colour gives the top-level cluster it belongs to",
			caption = "Labelled: the 10 clusters with the most AI launches, the 3 with the highest lift, and the 4 largest with lift below 0.25. Dashed line: AI share of all launches with a need.") +
		theme(plot.caption = element_text(hjust = 0, colour = "grey40"))
	ggsave(paste0(f, "_size.png"), width = 12, height = 8.5, dpi = 150, device = ragg::agg_png)

	# AI against non-AI launches; pseudo-log keeps clusters with no AI launches on the axis
	even <- data.table(nonai = 10^seq(log10(min(a$nonai)), log10(max(a$nonai) * 1.2), length.out = 100))[, ai := nonai * overall / (1 - overall)]
	breaks <- c(0, 1, 3, 10, 30, 100, 300, 1000, 3000)
	ggplot(a, aes(nonai, ai)) +
		geom_line(data = even, colour = "grey60", linewidth = 0.4, linetype = "dashed") +
		geom_point(aes(fill = group), size = 3.2, shape = 21, colour = "white", stroke = 0.6, alpha = 0.9) +
		ggrepel::geom_text_repel(aes(label = label), size = 3.2, colour = "grey15", lineheight = 0.9, point.size = 3.2,
			point.padding = 0.3, box.padding = 0.5, force = 10, force_pull = 0.3, max.iter = 1e6, max.time = 20, min.segment.length = 0.2, segment.colour = "grey60", max.overlaps = Inf, seed = 1) +
		scale_x_continuous(transform = scales::transform_pseudo_log(), breaks = breaks, labels = scales::label_comma()) +
		scale_y_continuous(transform = scales::transform_pseudo_log(), breaks = breaks, labels = scales::label_comma()) +
		scale_fill_manual(values = cols, drop = FALSE, guide = guide_legend(override.aes = list(size = 5))) +
		labs(x = "Non-AI launches with a need in the cluster (log scale)  →", y = "AI launches with a need in the cluster (log scale)  →",
			title = sprintf("AI and non-AI launches by need cluster, %s", if (f == "ai_needs") "2017–2026" else "December 2022 – October 2026"),
			subtitle = "One point per need cluster (128 clusters); colour gives the top-level cluster it belongs to",
			caption = paste("Labelled: the 10 clusters with the most AI launches, the 3 with the highest lift, and the 4 largest with lift below 0.25.",
				sprintf("Dashed line: clusters whose AI share equals that of all launches with a need (%.0f%%). Axes are log scales extended to 0.", 100 * overall), sep = "\n")) +
		theme(plot.caption = element_text(hjust = 0, colour = "grey40"))
	ggsave(paste0(f, "_counts.png"), width = 12, height = 8.5, dpi = 150, device = ragg::agg_png)

	# Bars sorted by AI share, width proportional to all launches, so bar area is AI launches
	b <- a[order(-ai_share_in_cluster)][, `:=`(x1 = cumsum(total), x0 = cumsum(total) - total)]
	b[, bar_label := fifelse(.I <= 10, sprintf("%s (%s)", name, format(total, big.mark = ",", trim = TRUE)), "")]
	ggplot(b) +
		geom_rect(aes(xmin = x0, xmax = x1, ymin = 0, ymax = ai_share_in_cluster, fill = group), colour = "white", linewidth = 0.15) +
		geom_hline(yintercept = overall, colour = "grey40", linewidth = 0.4, linetype = "dashed") +
		annotate("text", x = max(b$x1), y = overall, hjust = 1, vjust = -0.5, size = 3, colour = "grey35",
			label = sprintf("all launches: %.0f%% AI", 100 * overall)) +
		ggrepel::geom_text_repel(aes(x = (x0 + x1) / 2, y = ai_share_in_cluster, label = bar_label), size = 3.2, colour = "grey15",
			nudge_x = max(b$x1) * 0.12, direction = "y", hjust = 0, box.padding = 0.25, min.segment.length = 0, segment.colour = "grey60",
			max.overlaps = Inf, seed = 1) +
		scale_x_continuous(labels = scales::label_comma(), limits = c(0, max(b$x1)), oob = scales::oob_keep, expand = expansion(mult = c(0.005, 0.01))) +
		scale_y_continuous(labels = scales::label_percent(accuracy = 1), expand = expansion(mult = c(0, 0.04))) +
		scale_fill_manual(values = cols, drop = FALSE) +
		labs(x = "Launches with a need in the cluster, cumulative; bar width is the cluster's launches  →", y = "AI launches as a share of the cluster's launches",
			title = sprintf("AI share of each need cluster, %s", if (f == "ai_needs") "2017–2026" else "December 2022 – October 2026"),
			subtitle = "One bar per need cluster (128 clusters), sorted by AI share; bar area is the cluster's AI launches",
			caption = "Labelled: the 10 clusters with the highest AI share, with their launches in brackets. A launch with needs in several clusters counts in each. Clusters with no AI launches have no height, at the right end.") +
		theme(panel.grid.major.x = element_blank(), plot.caption = element_text(hjust = 0, colour = "grey40"))
	ggsave(paste0(f, "_bars.png"), width = 12, height = 7, dpi = 150, device = ragg::agg_png)
}
