-- Is the damage done by the same few addresses all the time?
-- Pick the 10 recipients that cost each pool's LPs most in the first half, then look at them in the second half only.
WITH half AS (SELECT (min(ts) + max(ts)) / 2 AS mid FROM marks),
first_half AS (
    SELECT fee_bp, recipient, ROW_NUMBER() OVER (PARTITION BY fee_bp ORDER BY sum(lp60)) AS rk
    FROM marks, half WHERE ts < mid GROUP BY fee_bp, recipient
)
SELECT m.fee_bp, CASE WHEN f.rk <= 10 THEN 'worst 10 of first half' ELSE 'everyone else' END AS taker,
       count(DISTINCT m.recipient) AS addresses, count(*) AS swaps, sum(volume) / 1e6 AS volume_m,
       sum(lp60) / 1e3 AS lp_result_k, 1e4 * sum(lp60) / sum(volume) AS edge_bp
FROM marks m CROSS JOIN half LEFT JOIN first_half f USING (fee_bp, recipient)
WHERE m.ts >= half.mid GROUP BY 1, 2 ORDER BY 1, 2 DESC;
