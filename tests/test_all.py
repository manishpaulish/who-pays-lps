import sys, pathlib, duckdb, pandas as pd, pytest
R = pathlib.Path(__file__).parents[1]; sys.path.insert(0, str(R))
import ingest

# A real log: USDC/WETH 0.05%, block 0x1942bb4, tx 0xef0bb2fc...
LOG = {"logIndex": "0x66", "transactionHash": "0xef0bb2fc002a37376ccbd889bd169d7e4142adf3a27112e01197f993b97657d0",
       "blockNumber": "0x1942bb4", "blockTimestamp": "0x6b06027f", "address": "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640",
       "data": "0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffed3f1cf6900000000000000000000000000000000000000000000000029a14d579a3558cc0000000000000000000000000000000000005f562dac5e332a68a8e9f38518ba0000000000000000000000000000000000000000000000000e7ea1551403b39a000000000000000000000000000000000000000000000000000000000003154d",
       "topics": [ingest.SWAP, "0x" + "0" * 24 + "a4bc389e87011fed8e902166bf421a29fa6ef633", "0x" + "0" * 24 + "e41c726421007e133a59365432fe886a73b45126"]}

def test_signed():
    assert ingest.signed("f" * 64) == -1 and ingest.signed("0" * 63 + "5") == 5 and ingest.signed("8" + "0" * 63) == -2 ** 255

def test_decode_real_log():
    s = ingest.decode_swap(LOG)
    assert s["usdc"] < 0 < s["weth"]                                   # the trader sold ether to the pool
    assert abs(1.0001 ** -s["tick"] * 1e12 / s["price_after"] - 1) < 2e-4   # tick and square-root price agree
    paid = -s["usdc"] / s["weth"]
    assert 0 < 1 - paid / s["price_after"] < 0.0006                    # price paid is worse than the pool price by the 5 bp fee

def con_with(swaps, cex, fee=5.0, share=0.25):
    c = duckdb.connect(); c.execute("CREATE TABLE pools AS SELECT 'p' AS pool, ?::DOUBLE AS fee_bp, ?::DOUBLE AS protocol_share", [fee, share])
    df = pd.DataFrame(swaps, columns=["pool", "block", "ts", "log_index", "tx", "sender", "recipient", "usdc", "weth", "price_after", "tick"]); c.execute("CREATE TABLE swaps AS SELECT * FROM df")
    px = pd.DataFrame(cex, columns=["ts", "price"]); c.execute("CREATE TABLE cex AS SELECT * FROM px")
    c.execute((R / "sql/01_marks.sql").read_text()); return c

def test_mark_by_hand():
    # The trader pays 2001 USDC for 1 ether at a pool price of 2000. A minute later ether is 2010.
    c = con_with([("p", 1, 100, 0, "t", "s", "r", 2001.0, -1.0, 2000.0, 0)], [(99, 2000.0), (160, 2010.0), (161, 9999.0)])
    lp0, lp60, fee = c.execute("SELECT lp0, lp60, fee_usd FROM marks").fetchone()
    assert fee == pytest.approx(2001 * 0.0005)
    assert lp0 == pytest.approx(1 - fee / 4)                           # gained 1 dollar, less the protocol's quarter of the fee
    assert lp60 == pytest.approx(-9 - fee / 4)                         # and no price from after the 60 seconds is used

def test_fee_side_when_ether_comes_in():
    c = con_with([("p", 1, 100, 0, "t", "s", "r", -1999.0, 1.0, 2000.0, 0)], [(100, 2000.0)])
    assert c.execute("SELECT fee_usd FROM marks").fetchone()[0] == pytest.approx(1.0)
