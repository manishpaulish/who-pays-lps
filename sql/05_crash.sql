-- The market crashed from 3 to 7 December 2026. Were LPs paid for normal days, or only for the crash?
-- off_bp = how far the pool price was from Binance after a swap: the median, and the worst 10% of swaps.
SELECT fee_bp, CASE WHEN day BETWEEN DATE '2026-12-03' AND DATE '2026-12-07' THEN 'crash' ELSE 'other days' END AS period,
       count(DISTINCT day) AS days, sum(volume) / 1e6 AS volume_m, sum(lp60) / 1e3 AS lp_result_k,
       1e4 * sum(lp0) / sum(volume) AS edge0_bp, 1e4 * sum(lp12) / sum(volume) AS edge12_bp, 1e4 * sum(lp60) / sum(volume) AS edge60_bp, 1e4 * sum(lp300) / sum(volume) AS edge300_bp,
       1e4 * median(abs(price_after / cex0 - 1)) AS off_bp_median, 1e4 * quantile_cont(abs(price_after / cex0 - 1), 0.9) AS off_bp_p90
FROM marks GROUP BY 1, 2 ORDER BY 1, 2;
