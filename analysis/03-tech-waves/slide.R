library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

# 16:9 slide figure: launches matching each technology per 1,000 launches, one series per panel.
# Series are chosen so none is a subset of another (e.g. Any AI without generative or agentic AI).
cv <- fread("coverage.csv")[month >= "2011-01" & month < max(month)]
labels <- c(
	mobile = "Mobile apps", big_data = "Big data", wearables = "Wearables", iot = "Internet of things",
	xr = "VR / AR", drones = "Drones", cloud = "Cloud", voice_assistant = "Voice assistants",
	telehealth = "Telehealth", metaverse = "Metaverse", crypto = "Crypto / web3", `5g` = "5G",
	ev = "Electric vehicles", energy_storage = "Energy storage", robotics = "Robotics", ai = "AI"
)
# Bottom row of the five-row version
extra <- c(`4g_lte` = "4G / LTE", uhd_4k = "4K / UHD video", autonomous_driving = "Autonomous driving", gpu = "GPUs")

m <- rbind(fread("monthly.csv"), fread("extra/monthly.csv"))[group == "launch" & series %in% c(names(labels), names(extra))]
d <- m[, .(month, series, n)][CJ(month = cv$month, series = c(names(labels), names(extra))), on = .(month, series)]
d[is.na(n), n := 0L]
d[cv, total := i.launch_kept, on = "month"]
d[, date := as.IDate(paste0(month, "-01"))]
setkey(d, series, date)
d[, smooth := 1000 * frollsum(n, 12, align = "center") / frollsum(total, 12, align = "center"), by = series]
# Panels in order of each series' peak, the extra row after the main 16
peaks <- d[!is.na(smooth), .(peak = date[which.max(smooth)]), by = series][order(series %in% names(extra), peak)]
all_labels <- c(labels, extra)
d[, label := factor(all_labels[series], all_labels[peaks$series])]

events <- data.table(
	series = c("wearables", "xr", "xr", "drones", "drones", "voice_assistant", "telehealth", "metaverse",
		"crypto", "crypto", "crypto", "5g", "ev", "ai", "ai"),
	date = as.IDate(c("2015-04-01", "2016-03-01", "2024-02-01", "2016-08-01", "2022-02-01", "2014-11-01", "2020-03-01", "2021-10-01",
		"2017-12-01", "2021-11-01", "2025-10-01", "2019-04-01", "2022-08-01", "2016-03-01", "2022-11-01")),
	text = c("Apple Watch", "Oculus Rift", "Vision Pro", "FAA drone rule", "Ukraine war", "Amazon Echo", "COVID-19", "Facebook → Meta",
		"BTC peak", "BTC peak", "BTC peak", "First 5G networks", "Inflation Reduction Act", "AlphaGo", "ChatGPT"),
	hjust = c(1.05, 1.05, 1.05, 1.05, -0.05, -0.05, 1.05, 1.05, 1.05, 1.05, 1.05, 1.05, 1.05, -0.05, 1.05)
)
events[, label := factor(all_labels[series], levels(d$label))]

# slide_waves.png: 4 rows at 16:9; slide_waves_5rows.png: the extra row added at the same width and panel height
for (rows in 4:5) {
	keep <- if (rows == 4) names(labels) else names(all_labels)
	p <- ggplot(d[series %in% keep], aes(date, smooth)) +
		geom_vline(data = events, aes(xintercept = date), linetype = "dashed", colour = "grey60", linewidth = 0.4) +
		geom_text(data = events, aes(date, Inf, label = text, hjust = hjust), vjust = 1.4, size = 2.9, colour = "grey35") +
		geom_line(colour = "#eb6834", linewidth = 0.9, na.rm = TRUE) +
		facet_wrap(~label, ncol = 4, scales = "free_y") +
		scale_x_date(breaks = as.IDate(paste0(c(2012, 2016, 2020, 2024), "-01-01")), date_labels = "%Y") +
		scale_y_continuous(limits = c(0, NA), expand = expansion(mult = c(0, 0.22))) +
		labs(x = NULL, y = "Launches mentioning the technology per 1,000 product launches",
			caption = "PRNewswire product launches, 12-month centred window. Keyword match on headline and first 1,000 characters.") +
		theme_minimal(base_size = 13) +
		theme(
			panel.grid.minor = element_blank(), panel.grid.major.x = element_blank(),
			strip.text = element_text(face = "bold", size = 13, hjust = 0),
			axis.title.y = element_text(size = 11, colour = "grey30"), plot.caption = element_text(size = 9, colour = "grey45"),
			panel.spacing.x = unit(1.2, "lines"), plot.background = element_rect(fill = "white", colour = NA)
		)
	ggsave(if (rows == 4) "slide_waves.png" else "slide_waves_5rows.png", p, width = 13.333, height = if (rows == 4) 7.5 else 9.25, dpi = 200)
}
