# Slide figure: quadrant shares of the launches of young and old senders, laid out as the
# 2x2 of need (rows) by technology (columns), median rule -> slide_age.png.
# Shares and 95% intervals are those of senders.csv (quadrants.py); the diagonal cells are
# drawn in full colour, the other two faded.
#
#     Rscript slide_age.R
library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
AGES <- c("0-5" = "Firms 0 to 5 years old", "21+" = "Firms over 20 years old")

d <- fread("senders.csv")[feature == "age" & rule == "median" & group %in% names(AGES) & category != "no peers"]
d[, `:=`(age = factor(AGES[group], rev(AGES)),
	need = factor(fifelse(category %in% c("niche", "architectural"), "New need", "Familiar need"), c("New need", "Familiar need")),
	tech = factor(fifelse(category %in% c("revolutionary", "architectural"), "New technology", "Familiar technology"), c("Familiar technology", "New technology")),
	diagonal = category %in% c("incremental", "architectural"))]

ggplot(d, aes(share, age, fill = age, alpha = diagonal)) +
	geom_col(width = 0.7) +
	geom_linerange(aes(xmin = lo, xmax = hi), colour = "grey25", linewidth = 0.6) +
	geom_text(aes(x = hi + 0.8, label = sprintf("%.0f%%", share)), hjust = 0, size = 6, fontface = "bold", colour = "grey20") +
	facet_grid(need ~ tech, switch = "y") +
	scale_fill_manual(values = setNames(c("#2a78d6", "#eb6834"), AGES), breaks = unname(AGES)) +
	scale_alpha_manual(values = c(`TRUE` = 1, `FALSE` = 0.3), guide = "none") +
	scale_x_continuous(limits = c(0, 40), expand = c(0, 0)) +
	labs(x = "Share of the group's launches", y = NULL) +
	theme_minimal(base_size = 17) + theme(
		legend.position = "top", legend.title = element_blank(), legend.text = element_text(size = 16),
		axis.text.y = element_blank(), axis.text.x = element_blank(), axis.title.x = element_text(colour = "grey40", size = 14),
		panel.grid = element_blank(), panel.border = element_rect(colour = "grey75", fill = NA),
		strip.text = element_text(face = "bold", size = 17), strip.placement = "outside",
		panel.spacing = unit(0, "lines"), plot.background = element_rect(fill = "white", colour = NA))
ggsave("slide_age.png", width = 11, height = 7, dpi = 150, device = ragg::agg_png)
