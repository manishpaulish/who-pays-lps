-- One row per swap, seen from the pool's side: what it paid, what it got, and what that was worth later.
-- cex is the Binance ETH/USDC price, one row per second. ASOF takes the last price at or before the time asked for.
CREATE OR REPLACE TABLE marks AS
WITH s AS (
    SELECT w.*, p.fee_bp, p.protocol_share,
           -- the fee is charged on the token the trader pays in, which is the positive amount
           CASE WHEN usdc > 0 THEN usdc ELSE weth * price_after END * p.fee_bp / 1e4 AS fee_usd,
           LAG(price_after) OVER (PARTITION BY pool ORDER BY block, log_index)      AS price_before,
           ROW_NUMBER()     OVER (PARTITION BY pool, block ORDER BY log_index)      AS n_in_block
    FROM swaps w JOIN pools p USING (pool)
    WHERE usdc <> 0 AND weth <> 0
)
SELECT s.*, make_timestamp(s.ts * 1000000)::DATE AS day, abs(usdc) AS volume, fee_usd * (1 - protocol_share) AS lp_fee,
       c0.price AS cex0, c12.price AS cex12, c60.price AS cex60, c300.price AS cex300,
       -- what LPs keep: the pool's change in value, less the protocol's cut of the fee
       usdc + weth * c0.price   - fee_usd * protocol_share AS lp0,
       usdc + weth * c12.price  - fee_usd * protocol_share AS lp12,
       usdc + weth * c60.price  - fee_usd * protocol_share AS lp60,
       usdc + weth * c300.price - fee_usd * protocol_share AS lp300
FROM s
ASOF JOIN cex c0   ON s.ts       >= c0.ts
ASOF JOIN cex c12  ON s.ts + 12  >= c12.ts
ASOF JOIN cex c60  ON s.ts + 60  >= c60.ts
ASOF JOIN cex c300 ON s.ts + 300 >= c300.ts;
