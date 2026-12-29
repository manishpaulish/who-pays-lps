-- Totals per pool. edge_bp = LP result per 10,000 dollars traded. loss_bp = the same before any fee.
SELECT fee_bp, count(*) AS swaps, sum(volume) / 1e6 AS volume_m, sum(lp_fee) / 1e3 AS lp_fee_k,
       sum(lp60) / 1e3 AS lp_result_k, 1e4 * sum(lp60) / sum(volume) AS edge_bp,
       1e4 * sum(lp60 - lp_fee) / sum(volume) AS loss_bp,
       1e4 * sum(lp0) / sum(volume) AS edge0_bp, 1e4 * sum(lp12) / sum(volume) AS edge12_bp, 1e4 * sum(lp300) / sum(volume) AS edge300_bp
FROM marks GROUP BY fee_bp ORDER BY fee_bp;
