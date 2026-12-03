# Slide figure: premia of premia_distinct.png (premia.R) with plain names, waves coloured by
# family and faded where neither premium is significant at 5% -> slide_premia.png.
#
#     Rscript slide_premia.R
library(data.table)
library(ggplot2)
pdf(NULL)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
OVERLAP <- c("ai", "ai_classifier", "saas", "cloud_native", "nft", "metaverse", "energy_storage_broad", "ev_charging")
NAMES <- c(cloud = "Cloud", mobile = "Mobile apps", crypto = "Crypto", genai = "Generative AI", iot = "Internet of things",
	ml = "Machine learning", robotics = "Robotics", agentic = "AI agents", ev = "Electric vehicles", solar = "Solar",
	wearables = "Wearables", smart_home = "Smart home", xr = "AR/VR", `5g` = "5G", uhd_4k = "4K", `4g_lte` = "4G/LTE",
	drones = "Drones", gpu = "GPUs", autonomous_driving = "Self-driving", edge = "Edge computing", big_data = "Big data",
	telehealth = "Telehealth", api = "APIs", energy_storage = "Batteries", chatbot = "Chatbots", social_media = "Social media",
	printing_3d = "3D printing", voice_assistant = "Voice assistants", led_lighting = "LED lighting", micromobility = "E-scooters, e-bikes",
	oled = "OLED", biometrics = "Biometrics", usb_c = "USB-C", wireless_charging = "Wireless charging", low_code = "Low-code",
	contactless = "Contactless", mobile_payments = "Mobile payments", ngs = "Gene sequencing", wifi6 = "Wi-Fi 6",
	gene_cell_therapy = "Gene and cell therapy", hydrogen = "Hydrogen", lidar = "Lidar", ransomware = "Ransomware",
	quantum = "Quantum computing", digital_twin = "Digital twins", zero_trust = "Zero-trust security", glp1 = "GLP-1 drugs",
	html5 = "HTML5", heat_pump = "Heat pumps", rpa = "Process automation")
FAMILIES <- list(
	"AI and software" = c("cloud", "mobile", "crypto", "genai", "ml", "agentic", "edge", "big_data", "api", "chatbot", "social_media",
		"low_code", "mobile_payments", "ransomware", "digital_twin", "zero_trust", "html5", "rpa"),
	"Devices and networks" = c("iot", "robotics", "wearables", "smart_home", "xr", "5g", "uhd_4k", "4g_lte", "drones", "gpu",
		"printing_3d", "voice_assistant", "oled", "biometrics", "usb_c", "wireless_charging", "contactless", "wifi6", "lidar", "quantum"),
	"Energy and transport" = c("ev", "solar", "autonomous_driving", "energy_storage", "led_lighting", "micromobility", "hydrogen", "heat_pump"),
	"Health" = c("telehealth", "ngs", "gene_cell_therapy", "glp1"))
LIM <- c(-0.66, 0.6)

p <- fread("premia.csv")[!non_tech & n >= 100 & !group %in% OVERLAP]
stopifnot(setequal(p$group, names(NAMES)), setequal(p$group, unlist(FAMILIES)))
p[, `:=`(name = NAMES[group], family = factor(rep(names(FAMILIES), lengths(FAMILIES))[match(group, unlist(FAMILIES))], names(FAMILIES)),
	sig = abs(b_isolation / se_isolation) > 1.96 | abs(b_differentiation / se_differentiation) > 1.96)]

corners <- data.table(x = LIM[c(1, 2, 1, 2)], y = LIM[c(2, 2, 1, 1)] + c(0, 0, 0.01, 0.01), h = c(0, 1, 0, 1), v = c(1, 1, 0, 0),
	label = c("Familiar need,\nnew technology", "New need,\nnew technology", "Familiar need,\nfamiliar technology", "New need,\nfamiliar technology"))

ggplot(p, aes(b_isolation, b_differentiation)) +
	geom_hline(yintercept = 0, colour = "grey70", linewidth = 0.4) +
	geom_vline(xintercept = 0, colour = "grey70", linewidth = 0.4) +
	geom_abline(slope = 1, intercept = 0, colour = "grey70", linetype = "dashed", linewidth = 0.5) +
	annotate("text", x = -0.5, y = -0.47, label = "more new technology\nthan new need", angle = 45, colour = "grey50", size = 4.2, vjust = 0, lineheight = 0.9) +
	geom_text(data = corners, aes(x, y, label = label, hjust = h, vjust = v), colour = "grey55", size = 5, fontface = "bold", lineheight = 0.9) +
	geom_point(aes(size = n, colour = family, alpha = sig)) +
	ggrepel::geom_text_repel(aes(label = name, alpha = sig), size = 4, colour = "grey15", seed = 1, max.overlaps = Inf,
		min.segment.length = 0.3, segment.colour = "grey75", box.padding = 0.45, force = 2) +
	scale_colour_manual(values = c("#2a78d6", "#eb6834", "#3a9e5f", "#9b59b6")) +
	scale_alpha_manual(values = c(`TRUE` = 1, `FALSE` = 0.35), guide = "none") +
	scale_size_area(max_size = 9, guide = "none") +
	scale_x_continuous(limits = LIM, expand = c(0, 0)) + scale_y_continuous(limits = LIM, expand = c(0, 0)) +
	coord_equal(clip = "off") +
	guides(colour = guide_legend(override.aes = list(size = 5))) +
	labs(x = "High isolation (new needs) →", y = "High differentiation (new tech) →", colour = NULL) +
	theme_minimal(base_size = 17) + theme(
		panel.grid = element_blank(), axis.text = element_blank(), axis.title = element_text(face = "bold"),
		legend.position = "right", legend.text = element_text(size = 15), plot.background = element_rect(fill = "white", colour = NA))
ggsave("slide_premia.png", width = 14, height = 9, dpi = 150, device = ragg::agg_png)
