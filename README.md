# Who pays Uniswap's liquidity providers?

Liquidity providers (LPs) on Uniswap v3 earn a fee on every trade. They also lose money whenever a faster trader takes a stale price from them. This project measures both on Ethereum's three USDC/WETH pools, from raw event logs: **717,199 swaps, 24 November to 23 December 2026, 3.35 billion dollars of volume.**

**In the 0.3% pool, LPs came out 1.31 million dollars ahead, and all of it came from a five-day crash. On the other 25 days they lost 79 thousand.**

![results](results.png)

## Findings

LP result = what the pool gained on a swap, valued at the Binance price 60 seconds later, after the protocol's share of the fee. In basis points (bp, 0.01%) of volume, with 95% intervals.

| Pool fee | All 30 days | Without 3 to 7 December | Fee needed to break even |
| --- | --- | --- | --- |
| 0.01% | +0.0 [-0.4, 0.4] | +0.3 [0.0, 0.7] | 0.97 bp |
| 0.05% | +0.2 [-0.4, 0.8] | **-0.6 [-1.0, -0.3]** | 4.7 bp |
| 0.3% | **+9.5 [1.3, 12.7]** | -1.7 [-4.8, 1.5] | 18.6 bp |

1. **On normal days, fees roughly cancel the losses to informed traders.** LPs lost money in the 0.05% pool, made very little in the 0.01% pool, and the 0.3% pool is too noisy to call.
2. **The crash paid LPs, because the pools were a bad place to sell.** Ether fell from about 1,660 to under 1,300 dollars. In the 0.3% pool, one swap in ten left the price more than 3.4% away from Binance, against 0.3% on other days. Traders accepted those prices, and LPs were on the other side.
3. **The same few addresses do the damage.** I took the 10 addresses that cost LPs most in the first half and looked only at the second half. In the 0.3% pool they made 64% of the volume and cost LPs 12.4 bp. Everyone else paid LPs 17.1 bp.

## What it means if you are evaluating a pool

- A fee yield says little without the losses next to it. In the 0.05% pool LPs collected 572 thousand dollars in fees and kept 37.
- An average over a window with a crash in it is an average of two different businesses. Ask for both.
- A pool that could charge the 10 worst addresses more, or trade less with them, is worth more to LPs than one with a higher fee for everyone. This data shows how large the gap is, not that any design closes it.

## A mistake this caught

My first totals had one day too many (the database used my local time zone) and looked wrong around the crash, with the pool up to 66% away from Binance on single swaps. I suspected the reference price. Binance's ETH/USDT pair, converted through USDC/USDT, matched ETH/USDC to within 0.03% at every hour I checked, and Coinbase showed the same level. The price was right and the pools really were off, which became finding 2.

## How it works

1. `ingest.py` reads `Swap` events with `eth_getLogs` and decodes them by hand: signed 256-bit amounts, the square-root price, indexed addresses. It also reads each pool's protocol fee from `slot0`, and one-second Binance prices. All of it goes into DuckDB. It can be stopped and restarted.
2. `sql/01_marks.sql` joins each swap to the Binance price 0, 12, 60 and 300 seconds later with `ASOF JOIN`. Files 02 to 05 are the questions.
3. `analyse.py` runs the SQL, resamples whole days for the intervals, and draws the figure.
4. `tests/` checks the decoder on a real log and the profit sums on examples worked out by hand.

The logs were compared with a second Ethereum node on 12 random ranges of 100 blocks: every swap matched.

```
pip install duckdb pandas numpy matplotlib pytest
pytest
python3 ingest.py      # about 15 minutes
python3 analyse.py
```

`results.txt` has every number above and `daily.csv` the daily totals.

## Limits

- One month, one pair, one chain. The crash dates were picked after seeing the data.
- "LP result" is for all LPs together, against Binance. It leaves out gas and hedging costs, and says nothing about one LP's position, which depends on its price range.
- The result depends on how long you wait. In the 0.3% pool without the crash it runs from -2.9 bp at 12 seconds to -0.1 bp at 300 seconds.
- Volume includes trades that push the price and return in the same block, which is why single swaps can end far from Binance.
- The break-even fee assumes the same trades would happen at any fee, which is not true.
- An address is a contract that received the tokens. It is not a person or a firm.
- The protocol's fee share was read once, at the end, and assumed constant.
- 231 swaps with a zero amount on one side were left out.

The idea of valuing LP trades at a later price is not new: see [Milionis et al., "Automated Market Making and Loss-Versus-Rebalancing"](https://arxiv.org/abs/2208.06046).

First version AI-generated.
