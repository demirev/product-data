library(data.table)
library(ggplot2)
pdf(NULL)

# Each tech hub's plain share of a technology wave's new companies, over the wave's life. A company enters a wave in
# the month of its first product launch (launch-model positive) matching the wave's terms.
#
# Time is the share of the wave's half-peak window elapsed: 0 is the window's first month and 1 the month after its
# last (half_from and half_to in the launch rows of 03-tech-waves/waves.txt), binned in tenths. A region's share in a bin is its
# placed new companies over all placed new companies of the wave in that bin; bins with fewer than 20 companies are
# dropped. The average wave is the unweighted mean of the waves' shares, drawn where at least five waves have one.
# US regions are sets of GeoNames counties, as in hubs.R; the others are sets of countries (geo.csv's cc). Western
# Europe leaves out the UK, and East Asia leaves out mainland China.
#
# Outputs:
#   hubs_share.html       hubs_share_template.html with the data inlined: every region's average wave, and every region's
#                         share in each wave, one panel per wave. Clicking a region (legend chip or line) highlights it.
#   hubs_share.png        the average wave, Silicon Valley and San Francisco against mainland China
#   hubs_share_waves.png  the same two regions, one panel per wave
#
#   Rscript hubs_share.R ../03-tech-waves/companies_<launch version>.csv

args <- commandArgs(trailingOnly = TRUE)
companies_file <- normalizePath(args[1])
setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))

labels <- c(
	mobile = "Mobile apps", cloud = "Cloud", saas = "SaaS", big_data = "Big data", iot = "Internet of things", printing_3d = "3D printing",
	wearables = "Wearables", xr = "VR / AR", metaverse = "Metaverse", crypto = "Crypto",
	genai = "Generative AI (excl. agents)", agentic = "Agentic AI", ai = "Any AI"
)
regions <- list(
	list(name = "Silicon Valley and San Francisco", counties = c("CA.085", "CA.081", "CA.075")),
	list(name = "New York area", ids = "5128581",
		counties = c(paste0("NY.", c("005", "047", "061", "081", "085", "059", "103", "119", "087", "079")),
			paste0("NJ.", c("003", "013", "017", "019", "021", "023", "025", "027", "029", "031", "035", "037", "039")), "CT.190", "CT.120")),
	list(name = "Boston area", counties = paste0("MA.", c("025", "017", "021", "009", "023"))),
	list(name = "Los Angeles area", counties = c("CA.037", "CA.059")),
	list(name = "United Kingdom", cc = "GB"),
	list(name = "Western Europe", cc = c("IE", "FR", "BE", "NL", "LU", "DE", "AT", "CH", "LI", "MC", "ES", "PT", "IT", "MT", "DK", "SE", "NO", "FI", "IS")),
	list(name = "China (mainland)", cc = "CN"),
	list(name = "East Asia", cc = c("JP", "KR", "TW", "HK", "MO"))
)

geo <- fread("geo.csv", colClasses = c(geonameid = "character"))[!org_type %in% c("law_firm", "research_publisher", "stock_commentary")]
us <- fread("../../data/geonames/cities500.txt", sep = "\t", quote = "", header = FALSE, select = c(1, 9, 11, 12),
	col.names = c("geonameid", "cc", "admin1", "admin2"), colClasses = "character")[cc == "US"]
firms <- fread(companies_file)[series %in% names(labels) & first_launch_month != ""][geo[, .(uploader_link, geonameid, cc)], on = "uploader_link", nomatch = NULL]
waves <- fread(text = grep("^ *[a-z_0-9]+ +(all|launch) ", readLines("../03-tech-waves/waves.txt"), value = TRUE),
	header = FALSE, col.names = c("series", "group", "peak_month", "peak", "half_from", "half_to", "last", "matches"))[group == "launch"]
# Months counted from year 0
waves[, `:=`(from = 12 * as.integer(substr(half_from, 1, 4)) + as.integer(substr(half_from, 6, 7)),
	to = 12 * as.integer(substr(half_to, 1, 4)) + as.integer(substr(half_to, 6, 7)))]
firms[, m := 12 * as.integer(substr(pmax(first_launch_month, "2010-01"), 1, 4)) + as.integer(substr(pmax(first_launch_month, "2010-01"), 6, 7))]
firms[waves, x := (m - i.from) / (i.to - i.from + 1), on = "series"]
firms <- firms[x >= -0.5 & x < 1.5]
firms[, bin := floor(x * 10) / 10 + 0.05]

d <- rbindlist(lapply(regions, function(r) {
	ids <- c(us[paste(admin1, admin2, sep = ".") %in% r$counties, geonameid], r$ids)
	firms[, .(region = r$name, n = .N, share = mean(geonameid %in% ids | cc %in% r$cc)), by = .(series, bin)]
}))[n >= 20]
avg <- d[, .(share = mean(share), waves = .N), by = .(region, bin)][waves >= 5]
w <- waves[series %in% names(labels)][order(half_from)]

data <- list(
	regions = vapply(regions, `[[`, "", "name"),
	waves = lapply(seq_len(nrow(w)), function(i) list(key = w$series[i], label = labels[[w$series[i]]], from = w$half_from[i], to = w$half_to[i])),
	avg = avg, per = d[, .(series, region, bin, share, n)]
)
html <- sub("/*__DATA__*/null", jsonlite::toJSON(data, dataframe = "columns", auto_unbox = TRUE, digits = 5),
	paste(readLines("hubs_share_template.html"), collapse = "\n"), fixed = TRUE)
writeLines(html, "hubs_share.html")

two <- d[region %in% c("Silicon Valley and San Francisco", "China (mainland)")]
two[, region := factor(region, c("Silicon Valley and San Francisco", "China (mainland)"))]
two_avg <- two[, .(share = mean(share), waves = .N), by = .(region, bin)][waves >= 5]
theme_panels <- theme_minimal(base_size = 11) + theme(panel.grid.minor = element_blank(),
	strip.text = element_text(hjust = 0, face = "bold", size = 9), plot.title.position = "plot", legend.position = "bottom")
x_window <- list(geom_vline(xintercept = c(0, 1), colour = "grey80", linewidth = 0.4),
	scale_x_continuous(breaks = seq(-0.5, 1.5, 0.25), labels = scales::percent),
	scale_y_continuous(labels = scales::percent_format(accuracy = 1), limits = c(0, NA)),
	scale_colour_manual(values = c("#2a78d6", "#eb6834")))

ggplot(two_avg, aes(bin, share, colour = region)) + x_window +
	geom_line(linewidth = 0.9) + geom_point(size = 1.4) +
	labs(x = "Share of the wave's half-peak window elapsed (0% = take-off, 100% = end of the window)",
		y = "Region's share of the wave's new companies", colour = NULL,
		title = "The average technology wave: Silicon Valley and San Francisco against mainland China",
		subtitle = "Plain share of new companies; mean over waves with 20+ new companies in a bin, drawn where at least five of the 13 waves have one") +
	theme_panels
ggsave("hubs_share.png", width = 10, height = 6, dpi = 150)

two[, label := factor(series, w$series, paste0(sub("Generative AI", "Gen. AI", labels[w$series]), "  (", w$half_from, " to ", w$half_to, ")"))]
ggplot(two, aes(bin, share, colour = region)) + x_window +
	geom_line(linewidth = 0.7) +
	facet_wrap(~label, ncol = 4) +
	labs(x = "Share of the wave's half-peak window elapsed (window in brackets)", y = "Region's share of the wave's new companies",
		colour = NULL, title = "Silicon Valley and San Francisco against mainland China: share of each technology wave's new companies",
		subtitle = "Bins of a tenth of the window with 20+ new companies") +
	theme_panels
ggsave("hubs_share_waves.png", width = 12, height = 10, dpi = 150)
