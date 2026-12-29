-- One row per pool and day, for the confidence intervals and the link with volatility.
WITH vol AS (   -- realised volatility from one-minute returns, in percent a day
    SELECT day, 100 * sqrt(sum(r * r)) AS rv FROM (
        SELECT make_timestamp(ts * 1000000)::DATE AS day, ln(price / LAG(price) OVER (ORDER BY ts)) AS r FROM cex WHERE ts % 60 = 0
    ) GROUP BY day
)
SELECT fee_bp, day, sum(volume) AS volume, sum(lp_fee) AS lp_fee, sum(fee_usd) AS fee, sum(lp0) AS lp0, sum(lp12) AS lp12,
       sum(lp60) AS lp60, sum(lp300) AS lp300, any_value(rv) AS rv
FROM marks JOIN vol USING (day) GROUP BY fee_bp, day ORDER BY fee_bp, day;
