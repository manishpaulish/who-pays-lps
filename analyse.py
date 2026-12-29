"""Runs the SQL in sql/ on the data, adds confidence intervals, writes results.json and results.txt and draws results.png."""
import json, pathlib, sys
import duckdb, numpy as np, pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
R = pathlib.Path(__file__).parent; con = duckdb.connect(str(R / "data/swaps.duckdb"))
pd.set_option("display.width", 200, "display.max_columns", 30, "display.float_format", "{:.2f}".format)
def run(f): return con.execute((R / "sql" / f).read_text()).df()
out = open(R / "results.txt", "w")
def show(t, d): print(f"\n{t}\n{d.to_string(index=False)}", file=out); print(f"\n{t}\n{d.to_string(index=False)}")

run("01_marks.sql")
n, kept = con.execute("SELECT (SELECT count(*) FROM swaps), (SELECT count(*) FROM marks)").fetchone()
span = con.execute("SELECT min(day), max(day), max(abs(price_after / cex0 - 1)) FROM marks").fetchone()
print("swaps", n, "marked", kept, "days", span[0], "to", span[1], "largest gap between pool and Binance %.2f%%" % (100 * span[2]), file=out)
print("swaps", n, "marked", kept, span)
P, D, T, O = run("02_pools.sql"), run("03_daily.sql"), run("04_takers.sql"), run("05_crash.sql")
show("Pools", P); show("Takers, second half only", T); show("Crash (3 to 7 December) and other days", O)

rng = np.random.default_rng(0); D.to_csv(R / "daily.csv", index=False, float_format="%.4f"); res = dict(swaps=n, first=str(span[0]), last=str(span[1]), pools={}); crash = (pd.Timestamp("2026-12-03"), pd.Timestamp("2026-12-07"))
for fee, g in D.groupby("fee_bp"):     # resample whole days, because swaps within a day are not independent
    v, l, f, lf, rv = (g[c].to_numpy() for c in ("volume", "lp60", "fee", "lp_fee", "rv")); i = rng.integers(0, len(g), (5000, len(g)))
    edge = 1e4 * l[i].sum(1) / v[i].sum(1); keep = lf.sum() / f.sum()
    be = -(l - lf); bi = 1e4 * be[i].sum(1) / v[i].sum(1) / keep
    calm = ~pd.to_datetime(g.day).between(*crash).to_numpy(); j = rng.integers(0, calm.sum(), (5000, calm.sum()))
    ce = 1e4 * l[calm][j].sum(1) / v[calm][j].sum(1)
    hor = {h: 1e4 * g[h].sum() / v.sum() for h in ("lp0", "lp12", "lp60", "lp300")}
    loss = 1e4 * be / v; rc = np.corrcoef(pd.Series(loss).rank(), pd.Series(rv).rank())[0, 1]
    res["pools"][f"{fee:g}"] = dict(edge_bp=1e4 * l.sum() / v.sum(), edge_ci=np.percentile(edge, [2.5, 97.5]).tolist(), losing_days=int((l < 0).sum()), days=len(g),
        calm_edge_bp=1e4 * l[calm].sum() / v[calm].sum(), calm_edge_ci=np.percentile(ce, [2.5, 97.5]).tolist(), calm_result_usd=float(l[calm].sum()), calm_losing_days=int((l[calm] < 0).sum()), calm_days=int(calm.sum()),
        break_even_fee_bp=1e4 * be.sum() / v.sum() / keep, break_even_ci=np.percentile(bi, [2.5, 97.5]).tolist(), edge_by_horizon=hor, loss_vs_volatility_rank_corr=float(rc),
        result_usd=float(l.sum()), lp_fee_usd=float(lf.sum()), volume_usd=float(v.sum()))
json.dump(res, open(R / "results.json", "w"), indent=1); print(json.dumps(res["pools"], indent=1), file=out); print(json.dumps(res["pools"], indent=1)); out.close()

plt.rcParams.update({"font.size": 8, "axes.labelsize": 9, "legend.frameon": False, "axes.spines.top": False, "axes.spines.right": False})
fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 3), layout="constrained"); K = list(res["pools"]); C = {"1": "#0072B2", "5": "#B45F06", "30": "#555555"}; M = {"1": "o", "5": "s", "30": "^"}
for k, x in enumerate(K):
    r = res["pools"][x]
    for d, key, fill in ((-.13, "edge", C[x]), (.13, "calm_edge", "white")):
        e, c = r[key + "_bp"], r[key + "_ci"]
        a.errorbar(k + d, e, yerr=[[e - c[0]], [c[1] - e]], color=C[x], marker=M[x], mfc=fill, ms=6, lw=1.4)
        a.annotate(f"{e:+.1f}", (k + d, c[1]), xytext=(0, 3), textcoords="offset points", ha="center")
a.axhline(0, color="black", lw=.8, ls="--", zorder=0); a.set_xticks(range(len(K)), [f"{float(x) / 100:g}%" for x in K]); a.set_xlim(-.5, len(K) - .5)
a.plot([], [], "ko", ms=5, label="all 30 days"); a.plot([], [], "ko", mfc="white", ms=5, label="without the crash"); a.legend(loc="upper left")
a.set_xlabel("Pool fee"); a.set_ylabel("LP result after 60 s\n(bp of volume, 95% interval)")
b.axvspan(8.5, 13.5, color="#DDDDDD", zorder=0, lw=0); b.text(8.9, 900, "crash", va="bottom")
for x in K:
    g = D[D.fee_bp == float(x)]; b.plot(range(len(g)), g.lp60.cumsum() / 1e3, color=C[x], marker=M[x], ms=2.5, lw=1.2, label=f"{float(x) / 100:g}% pool")
b.axhline(0, color="black", lw=.8, ls="--", zorder=0); b.set_xlabel(f"Days from {res['first']}"); b.set_ylabel("Running LP result (thousand USD)"); b.legend()
a.set_title("a", loc="left", fontweight="bold", x=-.2); b.set_title("b", loc="left", fontweight="bold", x=-.16); fig.savefig(R / "results.png", dpi=300)
