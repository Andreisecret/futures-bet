"""Plots for the frozen case study and for subsequent intraday files."""
from datetime import datetime
import json
from itertools import groupby

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from .study import ROOT, read

INK = "#14334A"
TEAL = "#00796E"
RED = "#BD4F26"
GREY = "#526C7E"
RULE = "#DFE7EB"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "text.color": INK, "axes.labelcolor": INK,
                     "xtick.color": GREY, "ytick.color": INK})


def fmt(x):
    return f"{x:,.0f}".replace(",", " ")


def canvas(height, left=.21, bottom=.16):
    fig, ax = plt.subplots(figsize=(8.55, height))
    fig.subplots_adjust(left=left, right=.965, top=.94, bottom=bottom)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0, pad=7)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: fmt(x)))
    ax.grid(axis="x", color=RULE, lw=.7)
    ax.set_axisbelow(True)
    return fig, ax


def save(fig, path):
    fig.savefig(path, facecolor="white", dpi=230)
    plt.close(fig)


def draw():
    base = ROOT / "outputs"
    first = read(base / "daily.csv")[0]
    proof = json.loads((base / "summary.json").read_text())["launch"]
    raw = json.loads((ROOT / "data" / "launch.json").read_text())
    am = raw["through_1022"]
    fig, ax = canvas(2.57, .197, .2)
    lo, hi = float(first["low"]), float(first["high"])
    ax.axvspan(lo, hi, color="#D8EEEB")
    ax.text((lo+hi)/2, 1.84, "BET", color=TEAL, weight="bold", ha="center", size=12)
    ax.text((lo+hi)/2, 1.51, "minim și maxim", color=TEAL, ha="center", size=9)
    ax.text((lo+hi)/2, 1.16, "33 349,27    33 637,51", ha="center", color=TEAL, size=9)
    for y, a, b in [(2, am["low"], am["high"]), (1, raw["low"], proof["intermediate_ceiling"])]:
        ax.plot([a,b],[y,y],color=INK,lw=6,solid_capstyle="round")
        ax.text((a+b)/2,y+.24,f"{fmt(a)} la {fmt(b)}",ha="center",weight="bold",size=9.4)
    last = float(first["last"])
    ax.scatter(last, 0, s=90, color=RED, zorder=5)
    ax.text(last, .27, fmt(last), ha="center", color=RED, weight="bold")
    ax.set(yticks=[2,1,0], yticklabels=["Primele 6", "Următoarele 4", "Ultimul contract"],
           ylim=(-.40,2.64), xlim=(32860,33900), xticks=[32900,33100,33300,33500,33700,33900])
    save(fig, base / "launch.png")

    rows = [r for r in read(base / "daily.csv") if r["last"]]
    fig, ax = canvas(2.86, .14, .2)
    ax.axvline(0,color=INK,lw=1)
    for i,r in enumerate(rows):
        low, high, proxy = (float(r[k]) for k in ("min_basis_bp", "max_basis_bp", "last_close_bp"))
        col = {"premium": TEAL, "ambiguous": GREY, "discount": RED}[r["sign"]]
        ax.plot([low,high],[i,i],color=col,lw=3.2,solid_capstyle="round")
        ax.scatter(proxy,i,s=52,color=col,edgecolor="white",lw=1,zorder=3)
        ax.text(low-6,i,fmt(low),ha="right",va="center",size=9,color=col)
        ax.text(high+6,i,fmt(high),ha="left",va="center",size=9,color=col)
    ax.set(yticks=range(5), yticklabels=["26 nov.", "27 nov.", "2 dec.", "3 dec.", "11 dec."],
           xlim=(-219,207),ylim=(4.5,-.5), xticks=[-200,-100,0,100,200])
    save(fig, base / "basis.png")

    prices = read(base / "replication.csv")
    fig, ax = canvas(2.78, .192, .19)
    bid, ask = float(prices[0]["bid"]), float(prices[0]["ask"])
    for x,label,align in [(bid,"Bid  34 000","left"),(ask,"Ask  35 500","right")]:
        ax.axvline(x,lw=1.6,color=RED,ymax=.84)
        ax.text(x,3.8,label,ha=align,va="center",color=RED,weight="bold",size=9)
    for y,r in enumerate([prices[4],prices[2],prices[0]]):
        a,b=float(r["lower"]),float(r["upper"])
        ax.plot([a,b],[y,y],lw=6,color=TEAL,solid_capstyle="round")
        ax.text(b+35,y,f"{fmt(a)} la {fmt(b)}",va="center",color=TEAL,weight="bold",size=9)
    ax.plot([bid,ask],[3,3],color=RED,lw=3.1)
    ax.set(yticks=[3,2,1,0],yticklabels=["BET26DEC","Coș fără costuri","Dobândă 6%","Cu fricțiuni"],
           ylim=(-.48,4.2),xlim=(33920,35580),xticks=[34000,34300,34600,34900,35200,35500])
    save(fig, base / "BET26DEC.png")


def plot_replay(rows, out):
    for symbol, group in groupby(rows, key=lambda x:x["symbol"]):
        points = list(group)
        fig, ax = plt.subplots(figsize=(10,4),layout="constrained")
        for key, col in [("bid", INK), ("ask", GREY), ("lower", TEAL), ("upper", RED)]:
            x, y = [], []
            previous = None
            for r in points:
                stamp = datetime.fromisoformat(r["ts"])
                if previous and stamp.date() != previous.date():
                    x.append(stamp)
                    y.append(None)
                x.append(stamp)
                y.append(r[key] if r["fresh"] else None)
                previous = stamp
            ax.plot(x, y, marker=".", lw=1, ms=3, label=key, color=col)
        ax.set_title(symbol)
        ax.legend(ncol=4, frameon=False)
        ax.set_ylabel("Puncte de indice")
        ax.set_xlabel("Timp UTC")
        fig.autofmt_xdate()
        save(fig, out / (symbol + ".png"))
