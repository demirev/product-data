# Monthly event studies of isolation and differentiation around demand and supply shocks
# -> event.csv, windows.csv, detrended.parquet.
#
# Launches are those of panel.parquet (panel.py). For a shock dated in month E, event time k
# is the number of months from E. Each measure is regressed, launch by launch, on a dummy
# for every k from -LEAD to +LAG (k above LAG in one dummy), a linear trend and
# month-of-year effects. Launches with k from -REF to -LEAD - 1 form the reference period, so
# the trend and the month-of-year effects are estimated on it alone, and each coefficient is
# the month's deviation from the reference period's trend, extrapolated. Months of OTHER (the
# first year of COVID) that fall in a reference period get a dummy each and so do not enter
# the trend. Trends are linear in the log of the number of launches dated on an earlier day
# (`lstock`, the main one) or in calendar months (`k`). Measures are divided by their
# standard deviation over the launches of k = -24 to -1. Standard errors are clustered by
# sender.
#
# SHOCKS gives each shock's month and the last month of its sample, which ends before the
# next shock. PLACEBOS are the same model at fake dates whose samples end before a real
# shock.
#
# Versions:
#   all        all launches
#   not_group  without the launches of the shock's group: COVID-related launches for
#              COVID, AI launches for ChatGPT
#   group      the shock's group alone (COVID-related launches number about 40 a month
#              before 2020)
#   sender     sender effects, on the senders with a launch in k = -24 to -1 and one in
#              k = 0 to LAG
#   sender_not_group  the same without the shock's group
#
# event.csv: shock, date, placebo, version, measure, trend, k, n, senders, b, se
# windows.csv: the same keys, window, b (mean coefficient over the window), se, and d, d_se
#   (the same less the mean over k = -12 to -1)
# detrended.parquet: shock, measure, id, k, y (the standardised measure less the trend and
#   month-of-year effects), for version all of the real shocks
#
#     Rscript event.R
library(data.table)
library(fixest)
setFixest_nthreads(4)

setwd(dirname(normalizePath(sub("--file=", "", grep("--file=", commandArgs(), value = TRUE)))))
LEAD <- 12
LAG <- 36
REF <- 60
OTHER <- as.IDate(c("2020-03-01", "2021-02-01"))
MEASURES <- c("isolation_day", "isolation_lag365", "isolation_other", "percentile", "differentiation", "differentiation_raw")
MAIN <- c("isolation_day", "isolation_lag365", "differentiation")
WINDOWS <- list(`-12 to -1` = -12:-1, `0 to 6` = 0:6, `7 to 18` = 7:18, `19 to 36` = 19:36)
SHOCKS <- data.table(
	shock = c("covid", "chatgpt", "gdpr", "gdpr_adopted"),
	date = as.IDate(c("2020-03-01", "2022-12-01", "2018-05-01", "2016-04-01")),
	end = as.IDate(c("2022-11-01", "2026-10-01", "2020-02-01", "2018-04-01")),
	placebo = FALSE)
PLACEBOS <- data.table(
	shock = rep(c("covid", "chatgpt"), c(4, 5)),
	date = as.IDate(c(sprintf("%d-03-01", 2016:2019), sprintf("%d-12-01", c(2016:2018, 2020, 2021)))),
	end = as.IDate(c(rep("2020-02-01", 7), rep("2022-11-01", 2))),
	placebo = TRUE)
GROUP <- c(covid = "covid", chatgpt = "ai", gdpr = NA, gdpr_adopted = NA)

d <- as.data.table(arrow::read_parquet("panel.parquet", col_select = tidyselect::all_of(c("id", "month", "sender", "ai", "covid", "stock", MEASURES))))
d[, month := as.IDate(month)]
d[, `:=`(moy = month(month), lstock = log(stock))]

fit <- function(s, y, trend, fe) {
	s <- s[!is.na(get(y))]
	s[, yy := get(y) / sd(get(y)[k %in% -24:-1])]
	s[, ev := factor(fifelse(k < -LEAD, fifelse(month %between% OTHER, paste0("other", month), "ref"), fifelse(k > LAG, "post", as.character(k))))]
	m <- feols(as.formula(sprintf("yy ~ i(ev, ref = 'ref') + %s | %s", trend, fe)), s, cluster = ~sender)
	list(m = m, s = s)
}

run <- function(cfg, versions, measures, trends) {
	s0 <- d[month >= cfg$date - 31 * REF & month <= cfg$end]
	s0[, k := (year(month) - year(cfg$date)) * 12 + month(month) - month(cfg$date)]
	s0 <- s0[k >= -REF]
	g <- GROUP[[cfg$shock]]
	stay <- intersect(s0[k %in% -24:-1, sender], s0[k %in% 0:LAG, sender])
	out <- list()
	for (v in versions) {
		if (is.na(g) && grepl("group", v)) next
		s <- switch(v, all = s0, not_group = s0[!get(g)], group = s0[get(g) == TRUE],
			sender = s0[sender %in% stay], sender_not_group = s0[sender %in% stay & !get(g)])
		fe <- if (startsWith(v, "sender")) "moy + sender" else "moy"
		for (y in measures) for (tr in trends) {
			f <- fit(s, y, tr, fe)
			ct <- coeftable(f$m)
			ct <- ct[grepl("^ev::", rownames(ct)) & !grepl("other", rownames(ct)), , drop = FALSE]
			kk <- sub("^ev::", "", rownames(ct))
			V <- vcov(f$m)[rownames(ct), rownames(ct)]
			key <- data.table(shock = cfg$shock, date = cfg$date, placebo = cfg$placebo, version = v, measure = y, trend = tr)
			ev <- cbind(key, k = kk, n = nobs(f$m), senders = uniqueN(f$s$sender), b = ct[, 1], se = ct[, 2])
			ks <- suppressWarnings(as.integer(kk))
			pre <- as.numeric(ks %in% WINDOWS[["-12 to -1"]]) / 12
			win <- rbindlist(lapply(names(WINDOWS), function(w) {
				a <- as.numeric(ks %in% WINDOWS[[w]])
				if (sum(a) == 0) return(NULL)
				a <- a / sum(a)
				data.table(window = w, months = sum(ks %in% WINDOWS[[w]]), b = sum(a * ct[, 1]), se = sqrt(drop(a %*% V %*% a)),
					d = sum((a - pre) * ct[, 1]), d_se = sqrt(drop((a - pre) %*% V %*% (a - pre))))
			}))
			dt <- if (!cfg$placebo && v == "all" && tr == "lstock") {
				b <- setNames(c(0, ct[, 1]), c("ref", kk))
				data.table(shock = cfg$shock, measure = y, id = f$s$id[obs(f$m)], k = f$s$k[obs(f$m)],
					y = resid(f$m) + b[as.character(f$s$ev[obs(f$m)])])
			}
			out[[length(out) + 1]] <- list(ev = ev, win = cbind(key, win), dt = dt)
		}
	}
	out
}

res <- c(
	unlist(lapply(seq_len(nrow(SHOCKS)), function(i) run(SHOCKS[i], c("all", "not_group", "group", "sender", "sender_not_group"), MEASURES, c("lstock", "k"))), recursive = FALSE),
	unlist(lapply(seq_len(nrow(PLACEBOS)), function(i) run(PLACEBOS[i], c("all", "not_group", "group", "sender"), MAIN, c("lstock", "k"))), recursive = FALSE))
ev <- rbindlist(lapply(res, `[[`, "ev"))
win <- rbindlist(lapply(res, `[[`, "win"))
fwrite(ev[, lapply(.SD, function(v) if (is.double(v)) signif(v, 4) else v)], "event.csv")
fwrite(win[, lapply(.SD, function(v) if (is.double(v)) signif(v, 4) else v)], "windows.csv")
arrow::write_parquet(rbindlist(lapply(res, `[[`, "dt")), "detrended.parquet")

options(width = 250)
p <- win[trend == "lstock" & window != "-12 to -1"]
p[, est := sprintf("%+.2f (%+.2f, %+.2f)", b, b - 1.96 * se, b + 1.96 * se)]
p[, chg := sprintf("%+.2f (%+.2f, %+.2f)", d, d - 1.96 * d_se, d + 1.96 * d_se)]
cat("\nDeviation from the reference trend, mean over the window, sd units, 95% interval\n")
print(dcast(p[placebo == FALSE], shock + version + measure ~ window, value.var = "est"))
cat("\nThe same less the mean over k = -12 to -1\n")
print(dcast(p[placebo == FALSE], shock + version + measure ~ window, value.var = "chg"))
cat("\nPre-period: mean over k = -12 to -1\n")
print(win[placebo == FALSE & window == "-12 to -1" & trend == "lstock", .(shock, version, measure, b = round(b, 3), se = round(se, 3))])
cat("\nPlacebos\n")
print(dcast(p[placebo == TRUE], shock + date + version + measure ~ window, value.var = "est"))
cat("\nTrend in calendar months instead of log stock\n")
q <- win[trend == "k" & placebo == FALSE & version == "all" & measure %in% MAIN & window != "-12 to -1"]
q[, est := sprintf("%+.2f (%+.2f)", b, se)]
print(dcast(q, shock + measure ~ window, value.var = "est"))
print(unique(ev[placebo == FALSE & trend == "lstock" & measure %in% MAIN, .(shock, version, measure, n, senders)]))
