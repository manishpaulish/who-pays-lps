"""Download the raw data into DuckDB: Uniswap v3 Swap events from an Ethereum node, and Binance prices.

Every Swap event is decoded by hand from its hex data (see decode_swap). Nothing comes from an indexer.
Safe to stop and restart: finished block ranges and finished days are skipped.
"""
import argparse, datetime as dt, io, json, os, time, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
import duckdb, pandas as pd

RPC = "https://rpc.mevblocker.io"
SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"   # keccak of the Swap event signature
POOLS = {  # USDC/WETH on Ethereum: token0 = USDC (6 decimals), token1 = WETH (18 decimals)
    "0xe0554a476a092703abdb3ef35c80e0d76d32939f": 1,
    "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640": 5,
    "0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8": 30,
}

def http(url, body=None, tries=12, wait=12):
    for k in range(tries):
        try:
            r = urllib.request.Request(url, body, {"content-type": "application/json", "user-agent": "research"})
            return urllib.request.urlopen(r, timeout=wait).read()
        except Exception as e:
            err = e; time.sleep(min(20, 1 + k))
    raise RuntimeError(f"{url}: {err}")

def rpc(method, params, url=RPC):
    for k in range(6):
        d = json.loads(http(url, json.dumps(dict(jsonrpc="2.0", id=1, method=method, params=params)).encode()))
        if "result" in d and d["result"] is not None: return d["result"]
        time.sleep(2 ** k)
    raise RuntimeError(str(d)[:300])

def signed(word):
    """A 256-bit word in two's complement, as Solidity stores int256."""
    x = int(word, 16); return x - (1 << 256) if x >> 255 else x

def decode_swap(log):
    """Swap(sender indexed, recipient indexed, amount0, amount1, sqrtPriceX96, liquidity, tick).
    Amounts are the pool's change: positive means the pool received the token."""
    d = log["data"][2:]; w = [d[i:i + 64] for i in range(0, 320, 64)]
    sqrtp = int(w[2], 16) / 2 ** 96
    return dict(pool=log["address"].lower(), block=int(log["blockNumber"], 16), ts=int(log["blockTimestamp"], 16),
                log_index=int(log["logIndex"], 16), tx=log["transactionHash"],
                sender="0x" + log["topics"][1][-40:], recipient="0x" + log["topics"][2][-40:],
                usdc=signed(w[0]) / 1e6, weth=signed(w[1]) / 1e18, price_after=1e12 / sqrtp ** 2, tick=signed(w[4]))

def block_at(ts):
    """First block with a timestamp of at least ts."""
    hi = int(rpc("eth_blockNumber", []), 16)
    lo = hi - int((time.time() - ts) / 12) - 50      # a block every 12 s or slower, so this is early enough
    while lo < hi:
        m = (lo + hi) // 2
        if int(rpc("eth_getBlockByNumber", [hex(m), False])["timestamp"], 16) < ts: lo = m + 1
        else: hi = m
    return lo

def main():
    a = argparse.ArgumentParser(); a.add_argument("--db", default="data/swaps.duckdb")
    a.add_argument("--start", default="2026-11-24"); a.add_argument("--days", type=int, default=30); a.add_argument("--step", type=int, default=1000)
    a = a.parse_args(); os.makedirs(os.path.dirname(a.db) or ".", exist_ok=True); con = duckdb.connect(a.db)
    con.execute("CREATE TABLE IF NOT EXISTS pools(pool VARCHAR PRIMARY KEY, fee_bp DOUBLE, protocol_share DOUBLE)")
    con.execute("CREATE TABLE IF NOT EXISTS done_blocks(lo BIGINT PRIMARY KEY, hi BIGINT, n INT)")
    con.execute("CREATE TABLE IF NOT EXISTS done_days(day DATE PRIMARY KEY)")
    con.execute("CREATE TABLE IF NOT EXISTS swaps(pool VARCHAR, block BIGINT, ts BIGINT, log_index INT, tx VARCHAR, sender VARCHAR, recipient VARCHAR, usdc DOUBLE, weth DOUBLE, price_after DOUBLE, tick INT)")
    con.execute("CREATE TABLE IF NOT EXISTS cex(ts BIGINT, price DOUBLE)")
    for p, fee in POOLS.items():      # slot0().feeProtocol: the protocol keeps 1/N of the fee
        s = rpc("eth_call", [dict(to=p, data="0x3850c7bd"), "latest"])[2:]; n = int(s[5 * 64:6 * 64], 16) % 16
        con.execute("INSERT OR REPLACE INTO pools VALUES (?,?,?)", [p, fee, 1 / n if n else 0.0])
    t0 = int(dt.datetime.fromisoformat(a.start).replace(tzinfo=dt.timezone.utc).timestamp()); t1 = t0 + 86400 * a.days
    lo, hi = block_at(t0), block_at(t1) - 1; print("blocks", lo, hi, flush=True)
    seen = {r[0] for r in con.execute("SELECT lo FROM done_blocks").fetchall()}
    def fetch(b):
        e = min(b + a.step - 1, hi)
        return b, e, rpc("eth_getLogs", [dict(address=list(POOLS), topics=[SWAP], fromBlock=hex(b), toBlock=hex(e))])
    with ThreadPoolExecutor(4) as pool:
        for b, e, logs in pool.map(fetch, [b for b in range(lo, hi + 1, a.step) if b not in seen]):
            df = pd.DataFrame([decode_swap(l) for l in logs if not l.get("removed")])
            con.execute("BEGIN")
            if len(df): con.execute("INSERT INTO swaps SELECT * FROM df")
            con.execute("INSERT INTO done_blocks VALUES (?,?,?)", [b, e, len(df)]); con.execute("COMMIT")
            if (b - lo) // a.step % 25 == 0: print(b, len(df), flush=True)
    for k in range(-1, a.days + 1):     # one extra day each side, for prices around midnight
        day = dt.date.fromisoformat(a.start) + dt.timedelta(days=k)
        if con.execute("SELECT 1 FROM done_days WHERE day=?", [day]).fetchone(): continue
        z = zipfile.ZipFile(io.BytesIO(http(f"https://data.binance.vision/data/spot/daily/klines/ETHUSDC/1s/ETHUSDC-1s-{day}.zip", wait=90)))
        df = pd.read_csv(z.open(z.namelist()[0]), header=None, usecols=[0, 4], names=["o", "c"], dtype=str)
        df = df[df.o.str.isdigit()]; o = df.o.astype("int64"); o = o // (1_000_000 if o.iloc[0] > 1e14 else 1000)
        df = pd.DataFrame(dict(ts=o + 1, price=df.c.astype(float)))      # the close is known one second after the open
        con.execute("BEGIN"); con.execute("INSERT INTO cex SELECT * FROM df"); con.execute("INSERT INTO done_days VALUES (?)", [day]); con.execute("COMMIT")
    print(con.execute("SELECT fee_bp, protocol_share, count(*), sum(abs(usdc))/1e6 FROM swaps JOIN pools USING(pool) GROUP BY 1,2 ORDER BY 1").fetchall(), con.execute("SELECT count(*) FROM cex").fetchall())

if __name__ == "__main__": main()
