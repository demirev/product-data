library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

theme_set(theme_minimal(base_size = 11) + theme(
	panel.grid.minor = element_blank(), legend.position = "top", legend.title = element_blank(),
	axis.title = element_text(face = "bold"), plot.background = element_rect(fill = "white", colour = NA),
	plot.caption = element_text(hjust = 0, colour = "grey40"), strip.text = element_text(face = "bold", hjust = 0)
))
TECH <- c(ai = "AI", mobile = "Mobile apps", cloud = "Cloud", iot = "Internet of things", crypto = "Crypto", xr = "VR / AR")
COLS <- setNames(c("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#6250d6"), TECH)
d <- fread("penetration.csv")[, `:=`(month = as.IDate(paste0(month, "-01")), level = factor(sprintf("At least %.0f%% of the cluster's launches", 100 * k)))]
caption <- "A cluster counts once it has at least 10 launches in the window. Windows are centred 12-month windows; the share is of all 128 need clusters."

ai <- d[technology == "ai_model"]
ggplot(ai, aes(month, share, colour = level)) +
	geom_line(linewidth = 0.8) +
	geom_text(data = ai[month == max(month)], aes(label = scales::label_percent(accuracy = 1)(share)), hjust = -0.2, size = 3.4, show.legend = FALSE) +
	scale_x_date(date_breaks = "2 years", date_labels = "%Y", expand = expansion(mult = c(0.01, 0.04))) +
	scale_y_continuous(labels = scales::label_percent(accuracy = 1), limits = c(0, NA)) +
	scale_colour_manual(values = c("#2a78d6", "#eb6834")) +
	labs(x = NULL, y = "Share of need clusters where AI launches reach the level",
		title = "AI penetration of need space", subtitle = "AI launches as flagged by the classifier; need clusters where AI launches make up at least 20% or 50% of launches",
		caption = caption)
ggsave("ai.png", width = 10, height = 6, dpi = 150, device = ragg::agg_png)

t <- d[technology %in% names(TECH)][, tech := factor(TECH[technology], TECH)][years >= -5]
ggplot(t, aes(years, share, colour = tech)) +
	geom_vline(xintercept = 0, colour = "grey60", linewidth = 0.4) +
	geom_line(linewidth = 0.8) +
	facet_wrap(~level, ncol = 1, scales = "free_y") +
	scale_x_continuous(breaks = seq(-5, 15, 1), expand = expansion(mult = c(0.01, 0.02))) +
	scale_y_continuous(labels = scales::label_percent(), limits = c(0, NA)) +
	scale_colour_manual(values = COLS, guide = guide_legend(nrow = 1, override.aes = list(linewidth = 1.5))) +
	labs(x = "Years since the start of the technology's wave", y = "Share of need clusters where the technology's launches reach the level",
		title = "Penetration of need space by technology waves",
		subtitle = "Technologies matched by keywords in the header and lede; wave start: first month at half the peak launch rate",
		caption = paste(caption, "Mobile apps and cloud start their waves in 2011, at the beginning of the data.", sep = "\n"))
ggsave("technologies.png", width = 11, height = 9, dpi = 150, device = ragg::agg_png)
