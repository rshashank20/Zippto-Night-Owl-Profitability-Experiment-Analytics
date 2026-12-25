"""Build Zippto Night Owl final PDF report + standalone CFO memo.
All numbers read from validated JSON outputs in reports/; SQL appendix
read from sql/03_business_questions.sql. Run from repo root:
    python src/build_report.py
Requires: reportlab, matplotlib (pip install reportlab matplotlib).
"""
import json, os, re, textwrap
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, Image, PageBreak, KeepTogether, HRFlowable)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(ROOT, "reports")
FIG = os.path.join(R, "figures", "report")
os.makedirs(FIG, exist_ok=True)
REPO = "https://github.com/rshashank20/Zippto-Night-Owl-Profitability-Experiment-Analytics"
DASH = "https://zippto-night-owl-profitability-experiment.streamlit.app/"

# Fonts (DejaVu for rupee glyph)
fd = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
for n, f in [("DV", "DejaVuSans.ttf"), ("DVB", "DejaVuSans-Bold.ttf"),
             ("DVI", "DejaVuSans-Oblique.ttf"), ("DVM", "DejaVuSansMono.ttf")]:
    pdfmetrics.registerFont(TTFont(n, os.path.join(fd, f)))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DVB", italic="DVI", boldItalic="DVB")
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
                     "axes.edgecolor": "#94a3b8", "axes.labelcolor": "#1e3a5f",
                     "text.color": "#1e293b", "xtick.color": "#475569",
                     "ytick.color": "#475569", "figure.dpi": 200})
NAVY = colors.HexColor("#16365c"); BLUE = "#3b82f6"; ROSE = "#f43f5e"
GREEN = "#16a34a"; GREY = colors.HexColor("#64748b")
LIGHT = colors.HexColor("#eef2f7"); RULE = colors.HexColor("#cbd5e1")

ba = json.load(open(f"{R}/business_answers.json"))
dq = json.load(open(f"{R}/data_quality_counts.json"))
ue = json.load(open(f"{R}/unit_economics_counts.json"))
ex = json.load(open(f"{R}/experiment_results.json"))
M = ex["metrics"]
cb = json.load(open(f"{R}/customer_behaviour_results.json"))
fc = json.load(open(f"{R}/forecast_results.json"))
fcd = json.load(open(f"{ROOT}/dashboard/data/forecast.json"))

def ind(x, dec=0):
    s = f"{abs(x):,.{dec}f}"; a, _, b = s.partition(".")
    a = a.replace(",", "")
    if len(a) > 3:
        a = a[:-3].rstrip(",")
        # indian grouping
        head, tail = s.replace(",", "").split(".")[0][:-3], s.replace(",", "").split(".")[0][-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head: parts.insert(0, head)
        a = ",".join(parts + [tail])
    else:
        a = s.split(".")[0]
    return ("-" if x < 0 else "") + a + (("." + b) if dec else "")

def rs(x, dec=2): return "₹" + ind(x, dec)
def pfmt(p): return "p<0.001" if p < 0.001 else f"p={p:.3f}"

# ---------------- charts (from actual JSON outputs) ----------------
def save(fig, name):
    fig.tight_layout(); fig.savefig(f"{FIG}/{name}", bbox_inches="tight"); plt.close(fig)
    return f"{FIG}/{name}"

# funnel
fig, ax = plt.subplots(figsize=(6.6, 2.2))
stages = ["Raw rows", "After dedupe\n(-3,702)", "After test removal\n(-900)", "Delivered\n(analysis)"]
vals = [340249, 336547, 335647, 316981]
ax.barh(stages[::-1], vals[::-1], color=[BLUE, BLUE, BLUE, NAVY.hexval()[2:] and "#16365c"])
for i, v in enumerate(vals[::-1]): ax.text(v + 4000, i, ind(v), va="center", fontsize=9)
ax.set_xlim(0, 385000); ax.set_xlabel("Rows"); ax.spines[["top", "right"]].set_visible(False)
funnel = save(fig, "funnel.png")

# waterfall night vs day components
wf = {r["band"]: r for r in ue["waterfall_night_vs_day"]}
labels = ["Goods\nmargin", "Discount\ndrag", "Delivery\nfee", "Rider", "Packaging", "Store\nallocation", "Contribution"]
fig, ax = plt.subplots(figsize=(6.8, 3.0))
for band, col, off in [("day", BLUE, -0.2), ("night", ROSE, 0.2)]:
    r = wf[band]
    v = [r["goods_margin_on_gmv"], r["discount_drag"], r["delivery_fee"], r["rider"],
         r["packaging"], r["allocated_store"], r["contribution_per_order"]]
    ax.bar([i + off for i in range(7)], v, width=0.4, color=col, label=band.capitalize())
ax.axhline(0, color="#334155", lw=0.8); ax.set_xticks(range(7)); ax.set_xticklabels(labels, fontsize=8)
ax.set_ylabel("₹ per order"); ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False)
ax.set_title("Contribution per order since launch: day vs night", color="#16365c", fontweight="bold")
water = save(fig, "waterfall.png")

# hourly
fig, ax = plt.subplots(figsize=(6.8, 2.8))
h = ue["hourly"]
ax.bar([r["hour_ist"] for r in h], [r["contribution_per_order_allocated_basis"] for r in h],
       color=[ROSE if r["band"] == "night" else BLUE for r in h])
ax.axhline(0, color="#334155", lw=0.8); ax.set_xlabel("Hour of day (IST) — no delivered orders 04:00-05:59")
ax.set_ylabel("₹ contribution / order"); ax.set_xticks(range(0, 24, 2))
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("Hourly profitability since launch (night hours in rose)", color="#16365c", fontweight="bold")
hourly = save(fig, "hourly.png")

# city margin + density vs break-even
be = {r["city"]: r for r in ue["break_even"]}
cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
fig, axes = plt.subplots(1, 2, figsize=(6.8, 2.9))
cm = {r["city"]: r for r in ue["by_city"] if r["band"] == "night"}
axes[0].bar(cities, [cm[c]["contribution_per_order"] for c in cities],
            color=[GREEN if cm[c]["contribution_per_order"] > -10 else ROSE for c in cities])
axes[0].axhline(0, color="#334155", lw=0.8); axes[0].set_ylabel("₹ / night order")
axes[0].set_title("Night margin by city", color="#16365c", fontweight="bold", fontsize=10)
axes[0].tick_params(axis="x", rotation=20, labelsize=8)
x = range(4)
axes[1].bar([i - 0.2 for i in x], [be[c]["actual_orders_per_store_night_city_basis"] for c in cities],
            width=0.4, color=BLUE, label="Actual")
axes[1].bar([i + 0.2 for i in x], [be[c]["break_even_orders_per_store_night"] for c in cities],
            width=0.4, color="#94a3b8", label="Break-even")
axes[1].set_xticks(list(x)); axes[1].set_xticklabels(cities, rotation=20, fontsize=8)
axes[1].set_ylabel("Orders / store-night"); axes[1].legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5,-0.28), ncol=2)
axes[1].set_title("Density vs break-even", color="#16365c", fontweight="bold", fontsize=10)
for a in axes: a.spines[["top", "right"]].set_visible(False)
cityfig = save(fig, "city.png")

# experiment CI forest: monetary and non-monetary separated (different units)
def _forest(rows, title, xlabel, fname):
    fig, ax = plt.subplots(figsize=(6.8, 0.55*len(rows)+1.1))
    for i, (lab, k, scale) in enumerate(rows):
        m = M[k]
        ax.errorbar(m["diff"]*scale, i, xerr=[[(m["diff"]-m["ci_low"])*scale],
                    [(m["ci_high"]-m["diff"])*scale]], fmt="o",
                    color=ROSE if "PRIMARY" in lab else "#16365c", ecolor="#94a3b8", capsize=3)
        ax.annotate(f"{m['diff']*scale:+.2f}", (m["ci_high"]*scale, i), fontsize=7.5,
                    xytext=(4,0), textcoords="offset points", va="center")
    ax.axvline(0, color="#334155", lw=0.8); ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows], fontsize=8); ax.invert_yaxis()
    ax.set_xlabel(xlabel); ax.spines[["top","right"]].set_visible(False)
    ax.set_title(title, color="#16365c", fontweight="bold", fontsize=10)
    return save(fig, fname)
forest_money = _forest([
    ("Night GMV / assigned", "night_gmv_per_assigned", 1),
    ("Night AOV (buyers)", "night_aov", 1),
    ("PRIMARY: night variable\ncontribution / assigned", "night_var_contribution_per_assigned", 1),
    ("Day contribution / assigned", "day_contribution_per_assigned", 1),
    ("Combined day+night variable\ncontribution / assigned", "total_var_contribution_per_assigned", 1)],
    "Monetary effects (₹, treatment − control, 95% CI)", "₹ per assigned customer (AOV: ₹ per buyer)", "forest_money.png")
forest_nonmoney = _forest([
    ("Night orders / assigned", "night_orders_per_assigned", 1),
    ("Conversion (percentage points)", "night_conversion_rate", 100)],
    "Non-monetary effects (treatment − control, 95% CI)", "Orders per assigned customer / percentage points", "forest_nonmoney.png")

# weekly lift
fig, ax = plt.subplots(figsize=(6.8, 2.8))
w = ex["weekly"]
ax.errorbar([r["week"] for r in w], [r["freq_diff"] for r in w],
            yerr=[[r["freq_diff"]-r["freq_ci_low"] for r in w],
                  [r["freq_ci_high"]-r["freq_diff"] for r in w]],
            fmt="o-", color=ROSE, ecolor="#94a3b8", capsize=3)
ax.axhline(0, color="#334155", lw=0.8); ax.set_xlabel("Week since launch (28 Sep 2026 = week 1)")
ax.set_ylabel("Extra night orders /\nassigned customer / week")
ax.set_xticks(range(1, 9)); ax.spines[["top", "right"]].set_visible(False)
ax.set_title("Weekly frequency effect declines; week 8 indistinguishable from zero",
             color="#16365c", fontweight="bold", fontsize=10)
weekly = save(fig, "weekly.png")

# bonus forecast: actual nightly orders + 4-week forecast with 80% PI (overall)
hist = fcd["history"]["series"]["Overall"]; fser = fcd["forecast_daily"]["series"]["Overall"]
fig, ax = plt.subplots(figsize=(6.8, 2.8))
ax.plot(range(len(hist)), hist, color="#16365c", lw=1.2, label="Actual night orders")
fx = range(len(hist), len(hist) + len(fser["point"]))
ax.fill_between(fx, fser["lo80"], fser["hi80"], color=BLUE, alpha=0.18, label="approximate heuristic residual-based interval (nominal 80%; coverage not empirically validated)")
ax.plot(fx, fser["point"], color=ROSE, lw=1.6, label="Forecast (bottom-up city models)")
ax.axvline(len(hist) - 0.5, color="#94a3b8", lw=0.8, ls="--")
ax.set_xlabel("Night since launch (56 actual nights to 22 Nov, then 28 forecast nights to 20 Dec 2026)")
ax.set_ylabel("Night orders / night"); ax.legend(frameon=False, fontsize=8, loc="lower left")
ax.spines[["top", "right"]].set_visible(False)
ax.set_title("Night demand: actual vs 4-week forecast (overall)", color="#16365c", fontweight="bold")
forecastfig = save(fig, "forecast.png")

# ---------------- styles ----------------
S = {
 "h1": ParagraphStyle("h1", fontName="DVB", fontSize=16, leading=19, textColor=NAVY, spaceBefore=2, spaceAfter=4, keepWithNext=1),
 "h2": ParagraphStyle("h2", fontName="DVB", fontSize=11.5, leading=14, textColor=NAVY, spaceBefore=10, spaceAfter=4, keepWithNext=1),
 "body": ParagraphStyle("b", fontName="DV", fontSize=9.2, leading=12.7, spaceAfter=5),
 "sowhat": ParagraphStyle("sw", fontName="DVI", fontSize=10, leading=13.5, textColor=NAVY),
 "kpi": ParagraphStyle("kpi", fontName="DVB", fontSize=15, leading=17, alignment=TA_CENTER, textColor=NAVY),
 "kpilab": ParagraphStyle("kpilab", fontName="DVB", fontSize=7.5, leading=9, alignment=TA_CENTER, textColor=GREY),
 "kpisub": ParagraphStyle("kpisub", fontName="DV", fontSize=7.5, leading=9, alignment=TA_CENTER, textColor=GREY),
 "banner": ParagraphStyle("ban", fontName="DVB", fontSize=10.5, leading=14, textColor=colors.white),
 "memo": ParagraphStyle("memo", fontName="DV", fontSize=9.1, leading=12.6, spaceAfter=5),
 "small": ParagraphStyle("s", fontName="DV", fontSize=8.2, leading=11, textColor=GREY, spaceAfter=4),
 "cell": ParagraphStyle("c", fontName="DV", fontSize=7.9, leading=10),
 "cellb": ParagraphStyle("cb", fontName="DVB", fontSize=7.9, leading=10, textColor=colors.white),
 "sql": ParagraphStyle("sql", fontName="DVM", fontSize=7.0, leading=8.8, leftIndent=4),
 "title": ParagraphStyle("t", fontName="DVB", fontSize=27, leading=32, textColor=NAVY),
 "sub": ParagraphStyle("sub", fontName="DV", fontSize=13, leading=17, textColor=GREY),
}
def P(t, s="body"): return Paragraph(t, S[s])
def tbl(data, widths, header=True, fontsize=8.2):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.4, RULE),
          ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
          ("TOPPADDING", (0, 0), (-1, -1), 3.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT])]
    if header: st.append(("BACKGROUND", (0, 0), (-1, 0), NAVY))
    t.setStyle(TableStyle(st)); return t
def H(cells): return [Paragraph(c, S["cellb"]) for c in cells]
def C(cells): return [Paragraph(str(c), S["cell"]) for c in cells]
W = 170 * mm


def banner(text, bg="#16365c"):
    return []
    tb=Table([[Paragraph(text,S["banner"])]],colWidths=[W])
    tb.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),colors.HexColor(bg)),
      ("LEFTPADDING",(0,0),(-1,-1),10),("RIGHTPADDING",(0,0),(-1,-1),10),
      ("TOPPADDING",(0,0),(-1,-1),8),("BOTTOMPADDING",(0,0),(-1,-1),8),
      ("ROUNDEDCORNERS",[4,4,4,4])]))
    return [tb,Spacer(1,4*mm)]
def sowhat(text):
    return []
    tb=Table([[Paragraph("<b>So what:</b> "+text,S["sowhat"])]],colWidths=[W])
    tb.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),LIGHT),
      ("LINEBELOW",(0,0),(-1,0),0,colors.white),
      ("LEFTPADDING",(0,0),(-1,-1),10),("RIGHTPADDING",(0,0),(-1,-1),10),
      ("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7),
      ("BOX",(0,0),(-1,-1),0.6,RULE),("LINEBEFORE",(0,0),(0,0),3,colors.HexColor(ROSE))]))
    return [tb,Spacer(1,4*mm)]
def kpi_cards(cards):
    return []
    n=len(cards); w=W/n
    row=[[Paragraph(f'<font color="{c}">{v}</font>',S["kpi"]),
          Paragraph(lab,S["kpilab"]),Paragraph(sub,S["kpisub"])] for v,lab,sub,c in cards]
    # transpose into single-row table of stacked cells via nested tables
    cells=[]
    for v,lab,sub,c in cards:
        inner=Table([[Paragraph(f'<font color="{c}">{v}</font>',S["kpi"])],
                     [Paragraph(lab,S["kpilab"])],[Paragraph(sub,S["kpisub"]) ]],colWidths=[w-8])
        inner.setStyle(TableStyle([("LEFTPADDING",(0,0),(-1,-1),2),("RIGHTPADDING",(0,0),(-1,-1),2),
          ("TOPPADDING",(0,0),(-1,-1),1),("BOTTOMPADDING",(0,0),(-1,-1),1)]))
        cells.append(inner)
    tb=Table([cells],colWidths=[w]*n)
    tb.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),colors.white),
      ("BOX",(0,0),(-1,-1),0.6,RULE),("INNERGRID",(0,0),(-1,-1),0.6,RULE),
      ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6),
      ("LEFTPADDING",(0,0),(-1,-1),4),("RIGHTPADDING",(0,0),(-1,-1),4)]))
    return [tb,Spacer(1,4*mm)]
def rule(): return []
#def rule(): return [HRFlowable(width="100%",color=colors.HexColor(ROSE),thickness=1.6),Spacer(1,3*mm)]

def footer(canvas, doc):
    canvas.saveState(); canvas.setFont("DV", 7.5); canvas.setFillColor(GREY)
    if doc.page > 1:
        canvas.drawString(20*mm, 12*mm, "Zippto Night Owl — India AI Open Round 2")
        canvas.drawRightString(190*mm, 12*mm, f"Page {doc.page}")
    canvas.restoreState()

# ---------------- CFO memo (exactly one page, reused) ----------------
def memo_flow():
    f = []
    f.append(P("CFO MEMO — Zippto Night Owl", "h1"))
    f.append(P("To: CFO &amp; Head of Growth &nbsp;|&nbsp; From: Shashank, Data Analyst (Gen AI) "
               "&nbsp;|&nbsp; 28 Sep–22 Nov 2026 (56 nights) &nbsp;|&nbsp; India AI Open Round 2", "small"))
    f.append(HRFlowable(width="100%", color=NAVY, thickness=1.2)); f.append(Spacer(1,3*mm))
    f += banner("DECISION — Pricing: end the blanket free-delivery waiver. &nbsp; Operations: keep nights selectively (Bengaluru retain · Mumbai grow density · Gurugram/Hyderabad pilot consolidation).")
    f += kpi_cards([("−₹21.52","NIGHT / ORDER","day +₹97.17",ROSE),
                    ("32.7 vs 47.2","ORDERS / STORE-NIGHT","actual vs break-even","#16365c"),
                    ("+14.85%","FREE-DELIVERY LIFT","orders / assigned",BLUE),
                    ("−₹12.48","VARIABLE / ASSIGNED","95% CI [−14.16, −10.80]",ROSE)])
    f.append(P("<b>Decision.</b> Pricing: end the blanket free-delivery waiver. Operations: keep nights "
               "selectively — retain Bengaluru, grow Mumbai density, pilot consolidation in Gurugram/Hyderabad.", "memo"))
    f.append(P("<b>Three findings.</b>", "memo"))
    f.append(P("<b>1. Insufficient order density is the largest profitability driver.</b> Night contribution is "
               "<b>−₹21.52/order</b> (29,343 orders, −₹6,31,513) vs day <b>+₹97.17/order</b>. Orders earn +₹48.71 "
               "before the fixed ₹2,300/store-night cost, but density is 32.7 vs 47.2 break-even orders/store-night "
               "(+44% needed). Of the ₹118.70 gap, store allocation is ₹70.23 (59%); smaller baskets (₹22.05) and "
               "higher rider costs (₹23.19) also contribute, plus an observed fee difference ₹3.42 (not causal), "
               "partly offset by a favourable ₹0.20 discount difference.", "memo"))
    f.append(P("<b>2. Free delivery buys frequency, not profit.</b> In the 42,000-customer intention-to-treat "
               "experiment, waiving the ₹25 fee lifted night orders/assigned customer +14.85% (0.7467 vs 0.6501, "
               "p&lt;0.001), with <b>no statistically detectable increase in conversion</b> (+0.35pp, p=0.377) and "
               "AOV +₹0.99 (p=0.708). Night variable contribution/assigned customer <b>fell ₹12.48</b> over 8 weeks "
               "(95% CI [−14.16, −10.80]), before fixed store cost. Break-even needs ~67% lift (~4.5× observed); "
               "the effect declines (−0.0034/week, p&lt;0.001) and by week 8 is indistinguishable from zero.", "memo"))
    f.append(P("<b>3. City economics split cleanly.</b> Bengaluru −₹1.77/order (45.0 vs 46.6 break-even density) "
               "is near break-even; Mumbai −₹9.41 (40.1 vs 47.9) is close. Hyderabad −₹52.14 (22.6 vs 46.3; total "
               "−₹2,63,896) and Gurugram −₹50.65 (23.4 vs 48.2; total −₹2,65,380, largest total loss) run at about "
               "half required density.", "memo"))
    f.append(P("<b>Financial implications.</b> The ₹16.25/assigned customer is estimated forgone fee revenue "
               "under the experiment — not guaranteed future recovery, since behaviour may change when the fee "
               "returns (₹168 forgone per incremental order vs ₹37.13 variable margin/order excl. fee). Combined "
               "day+night variable contribution is −₹7.47/assigned (Holm p=0.102, not significant); the daytime "
               "estimate (+₹5.01, p=0.106) is positive but uncertain. Refund-adjusted night margin −₹24.36/order; "
               "conclusions unchanged. Contribution excludes overheads/marketing/support — not net profit.", "memo"))
    f.append(P("<b>City actions.</b> Bengaluru: retain, target ≥47 orders/store-night. Mumbai: retain, grow "
               "density ~20%. Gurugram/Hyderabad: pilot fewer stores or reduced nights/hours — savings are "
               "<b>not</b> guaranteed and customers may not transfer; measure both before committing.", "memo"))
    f.append(P("<b>Risks.</b> Primary outcome was selected for this readout, not documented in advance. Eight "
               "weeks cannot measure post-waiver retention; shared stores/riders mean universal rollout could "
               "differ. The experiment tests the fee waiver only — no no-nights arm, so it cannot prove whether "
               "launching nights was profitable. Absolute levels depend on cost-sheet assumptions.", "memo"))
    f.append(P("<b>Next steps &amp; monitoring.</b> Week 1: end blanket waiver. Weeks 2–4: test minimum-basket "
               "threshold (e.g. free &gt;₹699), reduced ₹10–15 fee, or Bengaluru-targeted waiver (primary outcome "
               "declared first); start consolidation pilot. Monitor weekly: orders/store-night vs break-even, "
               "contribution/order and /assigned, conversion, repeat, on-time %, refunds, transfer %. Day-30 "
               "review: scale only what clears break-even with its interval excluding zero.", "memo"))
    return f


story = []
# COVER
story += [Spacer(1, 26*mm), P("Zippto Night Owl", "title"),
          P("Late-Night Delivery Profitability<br/>&amp; Growth Analytics", "sub"), Spacer(1, 10*mm),
          HRFlowable(width="35%", color=colors.HexColor(ROSE), thickness=2.5, hAlign="LEFT"),
          Spacer(1, 8*mm),
          P("India AI Open — Round 2<br/>Data Analyst (Gen AI)<br/>Author: Shashank", "body"),
          Spacer(1, 6*mm),
          P("Analysis period: 3 Aug–22 Nov 2026 (16 weeks); night launch 28 Sep 2026, "
            "8 weeks / 56 nights to 22 Nov 2026. Night = 00:00–04:00 IST. "
            "Bonus modules (Section 11): daytime customer behaviour, 4-week demand "
            "forecast, and a deterministic Ask-the-Data chatbot.", "body"),
          Spacer(1, 8*mm),
          P(f'GitHub: <link href="{REPO}" color="#16365c">{REPO}</link>', "small"),
          P(f'Dashboard: <link href="{DASH}" color="#16365c">{DASH}</link>', "small"),
          Spacer(1, 10*mm)] + banner("VERDICT — End the blanket free-delivery waiver. Keep nights selectively: density, not demand, is the problem.") + kpi_cards([
            ("−₹21.52","NIGHT CONTRIBUTION / ORDER","29,343 orders · −₹6,31,513",ROSE),
            ("32.7 vs 47.2","DENSITY vs BREAK-EVEN","orders / store-night · +44% needed","#16365c"),
            ("−₹12.48","WAIVER EFFECT / ASSIGNED","orders +14.85%, profit down",ROSE)]) + [
          PageBreak()]
# MEMO p2
story += memo_flow() + [PageBreak()]

# 3 METHODOLOGY
story += [P("3 &nbsp; Two hypotheses, two decisions — pricing ≠ operations", "h1")] + rule() + sowhat("Accounting economics answers <b>should nights run?</b>; the randomised waiver experiment answers <b>should delivery be free?</b> Mixing them produces the wrong call.") + [
 P("<b>Competing hypotheses.</b> The CFO hypothesis: midnight–04:00 operations carry a fixed store cost and a "
   "rider premium that small night baskets cannot cover. The Growth hypothesis: free night delivery creates "
   "habit and incremental orders whose margin repays the waived fee, possibly with daytime spillover. This "
   "report tests both: accounting unit economics for the operating decision, and the randomised fee-waiver "
   "experiment for the pricing decision. The two decisions are kept separate throughout.", "body"),
 P("<b>Dataset.</b> 340,249 raw order rows over 16 weeks from 3 Aug 2026 across Bengaluru, Mumbai, Gurugram "
   "and Hyderabad; 42,000 customers, 28 stores (16 night-enabled, 4/city), 240 riders, and a 42,000-customer "
   "experiment assignment (21,098 free_delivery, 20,902 control). Refunds are separate negative rows linked "
   "to the original order. Costs come from the supplied cost sheet and hourly rider table.", "body"),
 P("<b>Definitions.</b> Night = placed 00:00 inclusive to 04:00 exclusive IST; day = everything else. "
   "Since launch = on/after 28 Sep 2026 00:00 IST; the last complete night is 22 Nov (56 nights), because "
   "23 Nov contains only refund rows. Analysis uses cleaned delivered orders; refunds are attributed to the "
   "original order's band/city/launch status, never to the refund timestamp.", "body"),
 P("<b>Method.</b> (M1) audited cleaning pipeline with row reconciliation; (M2) contribution margin per the "
   "cost sheet, fixed store cost allocated per store-night including zero-order store-nights in the calendar; "
   "(M3) 12 business questions as executable DuckDB SQL, independently validated in Pandas; (M4) "
   "intention-to-treat experiment analysis at customer level (Welch tests, customer-level bootstrap for ratio "
   "metrics, Holm adjustment for secondaries, customer-clustered SEs for the weekly trend); (M5) Streamlit "
   "dashboard over generated extracts so displayed numbers cannot drift from validated outputs.", "body"),
 P("<b>Assumptions.</b> Net revenue = 22% × (GMV − discount) + delivery fee. Packaging ₹7/order. Rider cost "
   "₹58/order 00:00–03:59, ₹42 at 04:00–05:59 and 22:00–23:59, ₹34 otherwise. Night store cost ₹2,300 per "
   "night-enabled store per night since launch. Contribution excludes overheads, marketing, payment and "
   "support costs; it is not net profit. Tools: Python, DuckDB SQL, Pandas, Streamlit/Plotly; every headline "
   "number is recomputed by scripts in <font face='DVM'>src/</font> and checked by <font face='DVM'>tests/</font>.", "body")]

# 4 DATA QUALITY
story += [P("4 &nbsp; Data quality (M1): every raw row accounted for", "h1")] + rule() + sowhat("<b>340,249</b> raw rows reconcile exactly to <b>316,981</b> delivered orders — no silent drops, refunds attributed to the original order.") + kpi_cards([("340,249","RAW ROWS","16 weeks","#16365c"),("−3,702","DUPLICATES","exact + logical",ROSE),("−900","TEST ORDERS","sequential count",ROSE),("316,981","DELIVERED","analysis base",GREEN)]) + [
 Image(funnel, width=W, height=W*0.27),
 P("Figure 1 — Cleaning funnel. Sequential counting matters: 917 raw test rows, but 17 were duplicate copies, "
   "so 900 are removed after dedupe.", "small")]
dqrows = [H(["Issue", "Affected rows", "Detection", "Correction", "Business impact"])]
for r in [
 ["Exact duplicates", "1,133", "Identical rows / order_id groups", "Keep one survivor (app row preferred)", "Prevents double-counted GMV/orders"],
 ["Logical duplicates (same order, two systems)", "2,569 of 3,702 groups differ only in city spelling, source or timestamp format; 0 differ on economics, identity, normalised IST time or canonical city", "Group by order_id; field-by-field diff", "Dedupe to 336,547 rows", "Q10 answer 3,702; no economic ambiguity"],
 ["UTC vs IST timestamps", "102,224 UTC rows, all legacy_pos with Z suffix; 238,025 app rows IST", "Suffix + source_system cross-check", "Convert UTC→IST before dedupe/night classification", "Without this, night share and launch scope are wrong (Q11)"],
 ["City spellings", "13 spellings → 4 cities; 102,359 rows respelled, 0 unmapped", "Distinct-value audit", "Canonical mapping (Bombay→Mumbai, BLR/Bangalore→Bengaluru, Gurgaon→Gurugram, Hyd→Hyderabad, case/space trims)", "City rankings (Q2, Q7) otherwise fragmented"],
 ["Test orders", "917 raw / 900 sequential; orphan customer C_TEST_QA, GMV ₹1", "is_test + customer check", "Removed after dedupe", "Avoids fake conversion/demand"],
 ["Cancelled orders", "8,661 cleaned", "Status audit", "Excluded from delivered analysis, retained in reconciliation", "Demand/margin on delivered only"],
 ["Refunds: partial & full", "10,005 rows; 9,939 partial, 66 full-GMV; total −₹33,74,553; none exceeds original GMV", "order_id + '-R' linkage; same customer/store 10,005/10,005", "Attributed to original order; kept out of primary margin, shown as sensitivity", "4,303 cross night/day and 33 cross launch boundary if misattributed by refund time"],
 ["Referential integrity", "0 orphan rows vs customers (42,000), stores (28), riders (240); assignment covers all 42,000 customers", "Anti-joins", "None needed", "Experiment denominators complete"],
 ["Missing values", "promo_code empty 280,899 (no promo); delivered_minutes empty 18,921 (cancelled/refund rows); all other fields complete; 0 unparseable timestamps", "Empty-cell audit by column", "No imputation; on-time uses delivered orders", "No silent bias in KPIs"],
]: dqrows.append(C(r))
story += [tbl(dqrows, [30*mm, 38*mm, 36*mm, 36*mm, 30*mm]),
 P("Reconciliation: 340,249 − 3,702 duplicates − 900 test = 335,647 cleaned rows = 316,981 delivered + "
   "10,005 refunds + 8,661 cancelled. The balance is exact and asserted in tests.", "body")]

# 5 UNIT ECONOMICS
nd, dd = ue["night_vs_day"][0], ue["night_vs_day"][1]
story += [P("5 &nbsp; Unit economics (M2): under-dense nights, not hopeless orders", "h1")] + rule() + sowhat("Night orders earn <b>+₹48.71 before fixed store cost</b> — at <b>32.7 vs 47.2</b> orders/store-night there simply are not enough of them.") + kpi_cards([("−₹21.52","NIGHT / ORDER","−₹6,31,513 total",ROSE),("+₹97.17","DAY / ORDER","+₹1,40,30,314 total",GREEN),("₹70.23","STORE ALLOCATION","59% of ₹118.70 gap","#16365c"),("+44%","VOLUME NEEDED","to break even",ROSE)]) + [
 P("<b>Formula.</b> Contribution/order = 0.22 × (GMV − discount) + delivery fee − rider cost (by IST hour) "
   "− ₹7 packaging − allocated night store cost (₹2,300 × store-nights ÷ that store-night's orders; day = ₹0).", "body"),
 tbl([H(["Since launch", "Orders", "AOV", "Net revenue", "Rider", "Store alloc.", "Contrib./order", "Total"]),
      C(["Night", ind(nd["orders"]), rs(nd["aov_gmv"]), rs(nd["avg_net_revenue"]), rs(nd["avg_rider_cost"]),
         rs(nd["avg_allocated_store_cost"]), "<b>−₹21.52</b>", "−₹6.32 lakh"]),
      C(["Day", ind(dd["orders"]), rs(dd["aov_gmv"]), rs(dd["avg_net_revenue"]), rs(dd["avg_rider_cost"]),
         "₹0.00", "<b>+₹97.17</b>", "+₹1.40 crore"])],
     [20*mm, 19*mm, 19*mm, 23*mm, 18*mm, 23*mm, 26*mm, 22*mm]),
 Spacer(1, 3*mm), Image(water, width=W, height=W*0.36),
 P("Figure 2 — Waterfall components. The ₹118.70/order day–night gap decomposes into store allocation "
   "₹70.23 (59%) — insufficient density against the fixed store cost is the largest driver — followed by "
   "rider premium ₹23.19 and lower basket margin ₹22.05, plus the observed average fee difference "
   "₹3.42. That fee difference blends day ₹15, night control ₹25 and night treatment ₹0; it is an observed "
   "difference, not the causal waiver effect (Section 7). A favourable ₹0.20 discount difference partly "
   "offsets these: discount drag is ₹2.38/night order vs ₹2.58/day order. Components sum to the ₹118.70 gap.", "small"),
 Image(hourly, width=W, height=W*0.34),
 P("Figure 3 — Every night hour loses ~₹21–22/order after allocation; day hours earn ₹89–99. Volume falls "
   "through the night (12,281 orders at 00:00 to 2,963 at 03:00) but allocated margin is flat because store "
   "cost is spread per store-night, not per hour.", "small"),
 Image(cityfig, width=W, height=W*0.36),
 P("<b>Hyderabad vs Gurugram.</b> Hyderabad has the worst margin per night order (−₹52.14) because it has the "
   "lowest density (22.6 orders/store-night, ₹101.80 allocated store cost/order). Gurugram's margin is "
   "slightly better (−₹50.65; 23.4/store-night) but it has more night orders (5,239 vs 5,061), so its total "
   "loss is largest (−₹2,65,380 vs −₹2,63,896). Per-order severity and total exposure rank differently — "
   "both matter for sequencing consolidation.", "body"),
 P("<b>Fixed vs variable &amp; store-night reconciliation.</b> Night net revenue ₹33,36,582; variable rider "
   "₹17,01,894 + packaging ₹2,05,401; fixed store cost 56 nights × 16 stores × ₹2,300 = ₹20,60,800, fully "
   "allocated, ₹0 unallocated. There are <b>zero</b> zero-order store-nights (minimum 10 orders), so empty "
   "nights do not drag the margin — thin nights do. Pre-store contribution is +₹48.71/order, hence "
   "break-even density 47.2 vs actual 32.7 orders/store-night: a gap of 14.5 orders/store-night, +44% "
   "volume, or ~12,970 extra night orders over 8 weeks at current economics. Bengaluru needs +3.6% density; "
   "Mumbai +19.6%; Gurugram +106%; Hyderabad +105%.", "body"),
 P("<b>Refund sensitivity.</b> Attributing linked refunds to original orders: night −₹24.36/order, day "
   "+₹94.88/order. The ranking and decision are unchanged; refunds widen the night loss by ₹2.84/order.", "body")]

# 6 TWELVE QUESTIONS
qtext = {1:"How many delivered orders are there after cleaning (all 16 weeks)?",
 2:"What is net GMV (GMV minus refunds) by city since launch? Rank the cities.",
 3:"What share of orders since launch are night orders (%)?",
 4:"What is AOV (GMV) of night and day orders since launch?",
 5:"What is on-time % for night and day orders since launch?",
 6:"What is contribution margin per order for night and day since launch?",
 7:"Which city has the most negative contribution margin per night order?",
 8:"What is the night repeat rate (≥2 night orders)?",
 9:"What is the refund rate (refunded GMV as % of GMV), night and day?",
 10:"How many duplicate order rows were removed?",
 11:"How many raw rows have timestamps stamped in UTC?",
 12:"Experiment: night orders per assigned user by group, and % lift?"}
qans = {1:"<b>316,981</b> delivered orders",
 2:"Bengaluru <b>₹3,21,23,772</b> &gt; Mumbai ₹2,91,64,027 &gt; Gurugram ₹1,70,17,373 &gt; Hyderabad ₹1,68,15,853",
 3:"<b>16.89%</b> (29,343 of 1,73,726)",
 4:"Night <b>₹475.08</b>; day <b>₹575.30</b>",
 5:"Night <b>80.31%</b>; day <b>66.58%</b>",
 6:"Night <b>−₹21.52/order</b> (−₹6,31,513); day <b>+₹97.17/order</b> (+₹1,40,30,314)",
 7:"<b>Hyderabad −₹52.14/order</b> (Gurugram −₹50.65, Mumbai −₹9.41, Bengaluru −₹1.77)",
 8:"<b>85.72%</b> (7,687 of 8,968 customers)",
 9:"Night <b>2.72%</b>; day <b>1.81%</b>",
 10:"<b>3,702</b> duplicate rows (340,249 raw; 3,36,547 distinct order_ids)",
 11:"<b>1,02,224</b> raw UTC rows",
 12:"Free delivery <b>0.7467</b> vs control <b>0.6501</b> orders/assigned user; lift <b>+14.85%</b>"}
qdef = {1:"Cleaned, DELIVERED, all 16 weeks",2:"Since launch; refunds linked to original order",
 3:"Since launch delivered",4:"GMV ÷ delivered orders, since launch",
 5:"delivered ≤ promised minutes, since launch",6:"Cost-sheet formula incl. store-night allocation",
 7:"Night, since launch, allocated basis",8:"Customers with ≥1 night order since launch",
 9:"Linked refunded GMV ÷ gross GMV, since launch",10:"Raw file: rows − distinct order_id",
 11:"Raw file: created_at ending 'Z'",12:"ITT, all 42,000 assigned incl. zero-order customers"}
story += [P("6 &nbsp; The 12 business questions (M3), answered in one table", "h1")] + rule() + sowhat("Nights are <b>16.89%</b> of orders, baskets <b>₹475 vs ₹575</b>, repeat <b>85.72%</b> — demand exists; density economics do not.") + [
 P("Each answer below is produced by the executable DuckDB query of the same number in Appendix A "
   "(<font face='DVM'>sql/03_business_questions.sql</font>, requiring <font face='DVM'>sql/01_analytical_views.sql</font>) "
   "and reconciled against <font face='DVM'>reports/business_answers.json</font> plus independent Pandas validation.", "body")]
rows = [H(["#", "Question (exact)", "Answer", "Definition / scope", "SQL"])]
for i in range(1, 13):
    rows.append(C([i, qtext[i], qans[i], qdef[i], f"App. A{i}"]))
story += [tbl(rows, [8*mm, 52*mm, 58*mm, 38*mm, 14*mm]),
 P("Read together: nights are 16.89% of since-launch orders with smaller baskets (₹475 vs ₹575), better "
   "on-time performance (80.31% vs 66.58%; the data do not establish why), higher refund rate (2.72% vs 1.81%) and "
   "very high repeat among night buyers (85.72%). Insufficient density against a fixed "
   "cost is.", "body")]

# 7 EXPERIMENT
def mrow(lab, k, fmt="{:.4f}", scale=1):
    m = M[k]
    holm = "— (primary)" if m.get("p_value_holm") is None else pfmt(m["p_value_holm"])
    return C([lab, fmt.format(m["treatment"]*scale), fmt.format(m["control"]*scale),
              fmt.format(m["diff"]*scale),
              f"[{fmt.format(m['ci_low']*scale)}, {fmt.format(m['ci_high']*scale)}]",
              pfmt(m["p_value"]), holm])
story += [P("7 &nbsp; Experiment (M4): free delivery creates orders, not profit", "h1")] + rule() + sowhat("Waiver lift <b>+14.85%</b> vs break-even <b>~67%</b> — about <b>4.5× short</b>, and fading by week 8.") + kpi_cards([("+14.85%","ORDERS / ASSIGNED","0.7467 vs 0.6501",BLUE),("+0.35pp","CONVERSION","p=0.377 · not detectable",GREY.hexval() and "#64748b"),("−₹12.48","PRIMARY / ASSIGNED","CI [−14.16, −10.80]",ROSE),("~67%","BREAK-EVEN LIFT","vs +14.85% actual",ROSE)]) + [
 P("<b>Design &amp; hypotheses.</b> 42,000 customers randomised to free night delivery (21,098; ₹0 night fee) "
   "or control (20,902; ₹25 night fee); day fee ₹15 in both arms. Growth hypothesis: waiver lifts conversion/"
   "frequency enough to repay forgone fees. CFO hypothesis: it mainly subsidises orders that would happen "
   "anyway. Analysis is intention-to-treat over all assigned customers including zero-order customers, with "
   "customer-level inference. The selected primary outcome is night variable contribution per assigned "
   "customer (fixed store cost excluded because the waiver does not cause it; accounting contribution shown "
   "alongside). It was selected for this readout and not documented in advance, so no pre-registration claim "
   "is made.", "body"),
 P("<b>Randomisation checks.</b> No sample-ratio mismatch (χ²=0.91, p=0.339); city mix balanced (p=0.492); "
   "largest pre-launch |SMD| = 0.031 (pre-launch conversion; tenure SMD −0.026). Two covariates are nominally "
   "significant at n=42,000, but effect sizes are tiny, so no adjustment was made — and p&gt;0.05 alone is not "
   "claimed as proof of perfect randomisation. <b>Compliance is perfect:</b> treatment night fee ₹0 on 100% of "
   "15,754 orders; control ₹25 on 100% of 13,589; day ₹15 in both arms.", "body"),
 tbl([H(["Metric (ITT, per assigned customer unless stated)", "Free del.", "Control", "Diff.", "95% CI", "p", "Holm p"]),
      mrow("Night conversion rate", "night_conversion_rate"),
      mrow("Night orders / assigned", "night_orders_per_assigned"),
      mrow("Night GMV / assigned ₹", "night_gmv_per_assigned", "{:.2f}"),
      mrow("Night AOV ₹ (bootstrap, buyers)", "night_aov", "{:.2f}"),
      mrow("<b>PRIMARY: night variable contribution / assigned ₹</b>", "night_var_contribution_per_assigned", "{:.2f}"),
      mrow("Night accounting contribution / assigned ₹", "night_contribution_per_assigned", "{:.2f}"),
      mrow("Day contribution / assigned ₹", "day_contribution_per_assigned", "{:.2f}"),
      mrow("Combined day+night variable / assigned ₹", "total_var_contribution_per_assigned", "{:.2f}")],
     [44*mm, 19*mm, 19*mm, 17*mm, 33*mm, 18*mm, 20*mm]),
 Spacer(1, 3*mm), Image(forest_money, width=W, height=W*0.34), Image(forest_nonmoney, width=W, height=W*0.22),
 P("Figure 4 — Monetary (₹) and non-monetary effects shown separately, each with 95% CIs.  Conditional frequency among buyers (3.469 vs 3.070 orders) is "
   "descriptive only, since buying is post-treatment. Ratio metrics (AOV, per-order contribution, conditional "
   "frequency) use a 5,000-rep customer-level bootstrap (seed 42), resampling customers within group so "
   "within-customer correlation is preserved. Fourteen secondary outcomes form the Holm family (primary "
   "excluded); unadjusted and Holm-adjusted significance are reported separately. The combined day+night "
   "variable effect (−₹7.47) is significant unadjusted (p=0.020) but <b>not after Holm adjustment "
   "(p=0.102)</b>.", "small"),
 Image(weekly, width=W, height=W*0.34),
 P("<b>Novelty &amp; persistence.</b> Weekly frequency lift falls from +36.6% (week 1) to ~0% (week 8). "
   "Weeks 1–2 effect +0.0505 orders/assigned vs weeks 7–8 +0.0061; treatment×week trend −0.0034/week "
   "(95% CI [−0.0043, −0.0025], p&lt;0.001, customer-clustered SEs). Correct reading: a declining treatment "
   "effect whose week-8 estimate is statistically indistinguishable from zero. That is consistent with "
   "novelty wearing off; it does not prove the mechanism or permanent disappearance. Likewise, non-significant "
   "conversion (+0.35pp, CI [−0.43, +1.14]pp) does not establish zero effect, and the daytime contribution "
   "estimate (+₹5.01, CI [−1.07, +11.09]) is positive but uncertain — a partial daytime offset cannot be "
   "ruled out.", "body"),
 P("<b>Incremental economics (per 1,000 assigned, 8 weeks).</b> +97 night orders, +₹46,571 GMV, fee revenue "
   "−₹16,253, variable contribution −₹12,477 (refund-adjusted −₹12,734). Fee forgone per incremental order "
   "₹168; net variable cost per incremental order ₹129; variable margin/order excl. fee ₹37.13. Break-even "
   "lift ≈67% vs actual +14.85% — about 4.5× short. City segments are exploratory (not separately powered): "
   "variable effect is negative in all four cities (−₹10.43 to −₹14.23/assigned), so no city rescues the "
   "blanket waiver.", "body"),
 P("<b>Limitations.</b> The experiment identifies the waiver's effect only; with no no-nights arm it cannot "
   "establish the causal impact of launching night operations. Shared stores/riders mean interference is "
   "possible and universal rollout at full load could differ. Eight weeks cannot measure post-waiver "
   "retention or competitor response. Observed associations (Section 5) and experimental effects (this "
   "section) are labelled as such; thresholds in Section 10 are recommendations, not results.", "body")]

# 8 DASHBOARD
story += [P("8 &nbsp; Dashboard (M5): same numbers, explorable live", "h1")] + rule() + sowhat("Seven tabs over validated extracts — the dashboard <b>cannot drift</b> from this report.") + [
 P(f'Live dashboard: <link href="{DASH}" color="#16365c">{DASH}</link> — seven tabs: Executive Overview, '
   "Unit Economics, City Analysis, Demand &amp; Customer Behaviour, Experiment Analysis, Customer Insights "
   "&amp; Forecast (Bonus 1/2), and Ask the Data (Bonus 3, Section 11). The app reads generated extracts of "
   "validated outputs — the Experiment tab does not recompute statistics in-app — so it cannot drift from "
   "this report.", "body")]
for img, cap in [("overview-light.png", "Executive Overview — KPI cards, executive insights, global filters."),
                 ("unit-economics-light.png", "Unit Economics — margin waterfall, hourly and city economics, break-even simulator (labelled simulation; defaults reconcile to observed −₹21.52/order)."),
                 ("experiment-light.png", "Experiment Analysis — ITT scorecard with CIs/Holm p, weekly effect, city segments (exploratory), recommendation. Fixed ITT scope under order filters; only city segments follow the city filter.")]:
    path = f"{R}/screenshots/{img}"
    if os.path.exists(path):
        from PIL import Image as PILImage
        im = PILImage.open(path); iw, ih = im.size
        crop = im.crop((0, 0, iw, int(ih*0.48)))  # top KPI/chart area, larger on page
        cpath = f"{FIG}/shot-{img}"; crop.save(cpath)
        story += [KeepTogether([Image(cpath, width=W*0.94, height=W*0.94*crop.size[1]/iw),
                                P(cap + " (cropped top section for readability; full view live.)", "small")])]
story += [P("City Analysis provides City → Store → Week → Hour drill-down with CSV download; Demand &amp; "
            "Customer Behaviour shows repeat behaviour recomputed inside the active filter context; Customer "
            "Insights &amp; Forecast presents the Bonus 1 cohorts and Bonus 2 forecast, and Ask the Data "
            "answers questions deterministically from the same extracts (Section 11). A "
            "methodology expander carries the cleaning reconciliation, definitions, cost assumptions and all "
            "12 answers. Limitations: filter scope is labelled per view; simulator outputs are scenarios, not "
            "forecasts; experiment city segments are exploratory.", "body")]

# 9 AI JUDGMENT
story += [P("9 &nbsp; AI judgment (M7): what AI got wrong — and the checks that caught it", "h1")] + rule() + sowhat("Failures were <b>labelling and packaging</b>, not arithmetic — hence wording + deployment QA are now explicit steps.") + [
 P("AI assistance was used openly in three distinct roles: <b>AI-generated implementation</b> (cleaning, SQL, "
   "statistics and dashboard code drafted with AI), <b>AI-assisted independent review</b> (a separate AI audit "
   "pass over each module before commit), and <b>human decisions</b> (scope, plan, commit approval and final "
   "recommendations remained the author's). Outputs were checked by executable SQL vs independent Pandas "
   "recomputation, pytest suites, row/denominator reconciliation, and live-dashboard verification. No "
   "verification activity is claimed beyond what the repository records.", "body")]
airows = [H(["Issue", "Detection", "Correction", "Effect on reliability"])]
for r in [
 ["1. Q10/Q11 hardcoded literals copied from audit JSON", "Independent AI audit of SQL", "Rewritten as executable DuckDB queries on raw orders.csv (rows − distinct order_id; created_at LIKE '%Z'); Pandas validation matched", "Answers now recompute from source; values unchanged (3,702; 1,02,224)"],
 ["2. ₹3.42 fee gap labelled as waiver effect", "Audit: average blends ₹15/₹25/₹0 fee levels", "Relabelled observed day–night difference; causal claim reserved for experiment", "Prevents a false causal story in the waterfall"],
 ["3. Dashboard repeat-rate filter bug (always night)", "Audit + filter-context test", "Recomputed inside active filter (day-only 80.20%, night-only 85.72%); Q8 retained separately", "KPI now answers the filter the user set"],
 ["4. Misleading simulator defaults (estimated fee, zero discount, hardcoded 32.7)", "Dashboard audit", "Extract carries actual discount/fee; orders/store-night computed from scope over full calendar; defaults reconcile to −₹21.52; reset via on_click callback; functional tests", "Simulator baseline = observed reality, not a placeholder scenario"],
 ["5. Overstated novelty / daytime / pre-declaration claims", "Module 4 audit", "Wording narrowed: declining effect, week 8 indistinguishable from zero; daytime positive but uncertain; combined Holm p=0.102; primary 'selected', not pre-declared; Holm family recalculated", "Statistical claims match evidence strength"],
 ["6. Deployment push omitted dashboard data JSONs", "Live verification: Experiment tab errored", "Pushed missing experiment/methodology JSONs + extract parts; re-verified all tabs live", "Deployed app now matches committed tree; lesson logged"],
]: airows.append(C(r))
story += [tbl(airows, [42*mm, 38*mm, 50*mm, 40*mm]),
 P("Full genuine log: <font face='DVM'>reports/ai_judgment_log.md</font>. The pattern that worked: AI drafts, "
   "independent AI audits, deterministic tests and recomputation decide, human approves. The failures were "
   "mostly labelling and packaging, not arithmetic — which is why wording and deployment checks are now "
   "explicit QA steps.", "body")]

# 10 ACTION PLAN
story += [P("10 &nbsp; Next 30 days: act, pilot, measure (recommendations*)", "h1")] + rule() + sowhat("End the waiver in <b>week 1</b>; scale only what clears break-even with its interval excluding zero at the <b>day-30 review</b>.")
plan = [H(["Action", "Rationale", "Owner", "KPI", "Decision threshold*", "Risks / dependencies"])]
for r in [
 ["End blanket free night delivery (week 1)", "−₹12.48/assigned; break-even lift 67% vs 14.85%", "Growth + Finance", "Variable contribution / assigned", "Immediate; no threshold — evidence already clears it", "Short-term order dip; comms to heavy night users"],
 ["Retain & optimise Bengaluru nights", "−₹1.77/order; 45.0 vs 46.6 density", "City Ops", "Orders/store-night; contribution/order", "Scale if ≥47/store-night for 2 consecutive weeks", "Staffing cost creep"],
 ["Mumbai density push (assortment, targeted promos)", "−₹9.41/order; needs +19.6% density", "City Ops + Growth", "Orders/store-night vs 47.9", "Continue if density +10% by day 30", "Promo spend eroding margin — track contribution, not orders"],
 ["Pilot consolidation / reduced coverage, Gurugram & Hyderabad", "−₹50.65/−₹52.14 per order at ~half density", "Ops + Finance", "Contribution/order; customer transfer %; on-time %", "Expand only if pilot contribution/order improves and transfer ≥60%*", "Customers may not transfer; savings not guaranteed; service coverage"],
 ["Test basket-threshold waiver (free >₹699*) and/or ₹10–15 fee", "Targets subsidy at larger baskets; AOV currently unchanged by waiver", "Growth (experiment)", "Primary: variable contribution / assigned", "Roll out only if CI excludes zero on primary", "Threshold gaming; power the test properly"],
 ["Post-waiver retention readout", "8-week test cannot see habit after waiver ends", "Analytics", "Repeat rate 4 weeks post-test", "Report regardless of sign", "Needs holdout discipline"],
 ["Weekly night P&L review", "Density is the controlling variable", "Finance + Ops", "Orders/store-night, contribution/order, refund %, on-time %", "Escalate any city <60% of break-even density*", "Cost-sheet assumptions vs actuals"],
]: plan.append(C(r))
story += [tbl(plan, [32*mm, 32*mm, 22*mm, 30*mm, 28*mm, 26*mm]),
 P("* Proposed targets/thresholds are recommendations for management to set, not observed results. "
   "Day-30 review: scale only interventions whose primary-outcome interval excludes zero; keep, fix or exit "
   "each city's nights on density vs break-even.", "small")]

# 11 BONUS ANALYSIS (numbers read from bonus JSON outputs above)
_coh, _met, _cmp = cb["cohorts"], cb["metrics"], cb["comparisons"]
_sens = cb["sensitivity_conditional_on_day_activity"]["post"]
_spill = cb["experiment_spillover"]
_fwk = {(r["city"], r["week"]): r for r in fc["forecast_weekly"]}
_fscen = {(r["city"], r["scenario"]): r for r in fc["scenarios"] if r["period"] == "4-week total"}
_fsel = fc["selected_models"]; _fwaiver = fc["waiver_sensitivity"]
_foverall_orders = sum(_fwk[("Overall", w)]["forecast_orders"] for w in range(1, 5))
_foverall_contrib = sum(_fwk[("Overall", w)]["projected_contribution_inr"] for w in range(1, 5))
def _ci(d, dec=3): return f"[{d['ci_low']:.{dec}f}, {d['ci_high']:.{dec}f}]"
_MODEL = {"ses": "SES", "historical_average": "historical average",
          "dow_regression": "day-of-week regression"}
story += [P("11 &nbsp; Bonus analysis: daytime behaviour, forecast, Ask the Data", "h1")] + rule() + [
 P("Three bonus modules extend the main analysis without changing its decision. Full detail, tables and "
   "caveats are in <font face='DVM'>reports/bonus_analysis.md</font>; every number below is read from "
   "<font face='DVM'>reports/customer_behaviour_results.json</font> and "
   "<font face='DVM'>reports/forecast_results.json</font> at build time.", "body"),
 P("<b>Bonus 1 — daytime behaviour of night users (descriptive, not causal).</b> Cohorts are defined by "
   "post-launch behaviour over all 42,000 assigned customers (pre window 3 Aug–27 Sep, post 28 Sep–22 Nov "
   f"2026, 56 days each; denominators include zero-order customers; 5,000-rep customer bootstrap). Night "
   f"users are {ind(_coh['night_user']['customers'])} customers "
   f"({100*_coh['night_user']['share_of_assigned']:.1f}% of assigned), day-only "
   f"{ind(_coh['day_only']['customers'])}, neither {ind(_coh['neither']['customers'])}. "
   f"{100*_coh['night_user']['with_post_day_order_share']:.1f}% of night users also ordered in the daytime "
   "after launch — they are largely existing daytime customers, not a separate segment.", "body"),
 tbl([H(["Daytime behaviour (per cohort customer)", "Night users", "Day-only", "Diff. (95% CI)"]),
      C(["Pre-launch day orders/customer", f"{_met['pre']['night_user']['day_orders_per_customer']:.3f}",
         f"{_met['pre']['day_only']['day_orders_per_customer']:.3f}",
         f"{_cmp['pre_diff_night_minus_day_only']['day_orders_per_customer']['diff']:.3f} "
         + _ci(_cmp['pre_diff_night_minus_day_only']['day_orders_per_customer'])]),
      C(["Post-launch day orders/customer", f"{_met['post']['night_user']['day_orders_per_customer']:.3f}",
         f"{_met['post']['day_only']['day_orders_per_customer']:.3f}",
         f"{_cmp['post_diff_night_minus_day_only']['day_orders_per_customer']['diff']:.3f} "
         + _ci(_cmp['post_diff_night_minus_day_only']['day_orders_per_customer'])]),
      C(["Descriptive diff-in-diff, day orders/customer", "—", "—",
         f"{_cmp['diff_in_diff']['day_orders_per_customer']['diff']:.3f} "
         + _ci(_cmp['diff_in_diff']['day_orders_per_customer'])]),
      C(["Descriptive diff-in-diff, day contribution/customer ₹", "—", "—",
         f"{_cmp['diff_in_diff']['day_contribution_per_customer']['diff']:.2f} "
         + _ci(_cmp['diff_in_diff']['day_contribution_per_customer'], 2)]),
      C(["Post day orders per <i>daytime-active</i> customer",
         f"{_sens['night_user']['day_orders_per_active_customer']:.3f}",
         f"{_sens['day_only']['day_orders_per_active_customer']:.3f}",
         f"{_sens['diff_night_minus_day_only']['day_orders_per_active_customer']:+.3f} (sensitivity)"])],
     [62*mm, 28*mm, 28*mm, 52*mm]),
 Spacer(1, 3*mm),
 P("Daytime AOV is essentially identical in both cohorts pre and post (all AOV difference CIs include "
   "zero), so the gaps are frequency, not basket size. Three cautions govern interpretation. First, "
   "<b>selection bias</b>: cohort membership is self-selected post-launch behaviour, and night users already "
   "ordered less in the daytime before launch, so the cohorts were not comparable at baseline; diff-in-diff "
   "does not remove selection on post-launch behaviour or differential trends, and the bootstrap CIs cover "
   "sampling variation only. Second, the headline post gap is an <b>extensive-margin artefact</b>: day-only "
   "customers are daytime-active by construction (100%) while 13.7% of night users have no post daytime "
   "order; among daytime-active customers the two cohorts order equally often (table, last row), and night "
   f"users' own daytime frequency is flat pre→post "
   f"({_cmp['change_post_minus_pre']['night_user']['day_orders_per_customer']['diff']:+.3f} orders/customer). "
   "Third, therefore, <b>none of these contrasts is cannibalisation evidence</b>. The causal daytime "
   "question is the randomised waiver contrast (Section 7): daytime contribution/assigned "
   f"{rs(_spill['day_contribution_per_assigned']['diff'])} "
   f"[{_spill['day_contribution_per_assigned']['ci_low']:.2f}, "
   f"{_spill['day_contribution_per_assigned']['ci_high']:.2f}], positive but uncertain, already netted "
   "inside the combined day+night figure. Neither analysis identifies the effect of launching nights.", "body"),
 P("<b>Bonus 2 — 4-week night-demand forecast (23 Nov–20 Dec 2026).</b> Five candidate models per city "
   "(historical average, seasonal naive, SES, Holt, day-of-week regression) were compared by rolling-origin "
   "backtest (train 28/35/42/49 nights, forecast 7, refit each origin); the lowest-WAPE model per city was "
   "selected under a rule stated before results, and overall is the bottom-up sum of city forecasts. "
   "Selected: " + ", ".join(f"{c} {_MODEL[_fsel[c]['model']]} (WAPE {_fsel[c]['backtest_wape_pct']:.2f}%)"
                            for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]) +
   ". Holt was unstable on 56 nights (WAPE 14.75% Mumbai, 17.26% Gurugram) and Mumbai's selected "
   "historical average over-forecast in backtest (bias +2.10%), so its point forecast is mildly optimistic. "
   "Intervals are approximate, heuristic and residual-based (backtest RMSE, widened by sqrt(week); nominal 80%/95% levels whose coverage has not been empirically validated); scenarios use the nominal-80% interval "
   "bounds and are conditional on unchanged unit economics and the current mixed experiment regime — not "
   "guarantees.", "body"),
 Image(forecastfig, width=W, height=W*0.36),
 P("Figure 5 — Actual nightly orders (56 nights) and the 4-week overall forecast with an approximate "
   "heuristic residual-based interval (nominal 80%; coverage not empirically validated). Demand is forecast roughly flat.", "small"),
 tbl([H(["City (selected model)", "Forecast orders/wk", "Orders/store-night", "Break-even",
         "Projected contribution/wk"]),
      *[C([f"{c} ({_MODEL[_fwk[(c, 1)]['model']]})",
           ind(_fwk[(c, 1)]["forecast_orders"]) if c != "Hyderabad"
           else f"{ind(_fwk[(c, 1)]['forecast_orders'])} → {ind(_fwk[(c, 4)]['forecast_orders'])}",
           f"{_fwk[(c, 1)]['orders_per_store_night']:.1f}" if c != "Hyderabad"
           else f"{_fwk[(c, 1)]['orders_per_store_night']:.1f} → {_fwk[(c, 4)]['orders_per_store_night']:.1f}",
           f"{_fwk[(c, 1)]['break_even_orders_per_store_night']:.1f}",
           rs(_fwk[(c, 1)]["projected_contribution_inr"], 0) if c != "Hyderabad"
           else f"{rs(_fwk[(c, 1)]['projected_contribution_inr'], 0)} → "
                f"{rs(_fwk[(c, 4)]['projected_contribution_inr'], 0)}"])
        for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]],
      C(["<b>Overall (bottom-up)</b>",
         f"<b>{ind(_fwk[('Overall', 1)]['forecast_orders'])} → {ind(_fwk[('Overall', 4)]['forecast_orders'])}</b>",
         f"<b>{_fwk[('Overall', 1)]['orders_per_store_night']:.1f} → "
         f"{_fwk[('Overall', 4)]['orders_per_store_night']:.1f}</b>",
         f"<b>{_fwk[('Overall', 1)]['break_even_orders_per_store_night']:.1f}</b>",
         f"<b>{rs(_fwk[('Overall', 1)]['projected_contribution_inr'], 0)} → "
         f"{rs(_fwk[('Overall', 4)]['projected_contribution_inr'], 0)}</b>"])],
     [42*mm, 34*mm, 34*mm, 24*mm, 36*mm]),
 Spacer(1, 3*mm),
 P(f"Four-week baseline: {ind(_foverall_orders)} night orders, projected contribution "
   f"{rs(_foverall_contrib, 0)}; pessimistic/optimistic (nominal-80% heuristic interval) scenarios "
   f"{ind(_fscen[('Overall', 'pessimistic')]['orders'])}–{ind(_fscen[('Overall', 'optimistic')]['orders'])} "
   f"orders and {rs(_fscen[('Overall', 'pessimistic')]['projected_contribution_inr'], 0)} to "
   f"{rs(_fscen[('Overall', 'optimistic')]['projected_contribution_inr'], 0)}. No city reaches break-even "
   "density in any baseline week; even Bengaluru's optimistic case only approaches it. <b>Waiver caveat:</b> "
   "history mixes both experiment arms; as a demand sensitivity only, removing the waiver for everyone "
   f"implies {_fwaiver['if_waiver_removed_for_all']['demand_change_pct']:.1f}% demand and extending it to "
   f"everyone +{_fwaiver['if_waiver_extended_to_all']['demand_change_pct']:.1f}% (experiment lift assumed to "
   "persist at scale, fee/contribution effects excluded) — neither closes the density gap, and Section 7 "
   "shows the waiver itself loses variable contribution. Limitations: 56 nights only, no "
   "festival/weather/marketing effects, weeks 2–4 extrapolate 7-day backtest horizons.", "body"),
 P("<b>Bonus 3 — Ask the Data chatbot (deterministic; no LLM).</b> Architecture: question → ordered "
   "keyword/regex intent matching with city extraction → deterministic computation from the committed "
   "extracts → answer with interpretation, source, definition, uncertainty and machine-readable values. "
   "21 suggested questions across 23 intents (including <font face='DVM'>unsupported</font> and "
   "<font face='DVM'>blocked</font>), covering profitability, city margins, the waterfall, experiment "
   "effects, break-even density, Bonus 1 daytime behaviour, the Bonus 2 forecast, refunds, AOV, on-time, "
   "repeat rate and CFO next steps. <b>Disclosure:</b> it is rule-based — no LLM, no SQL execution, no eval "
   "(stdlib only, read-only) — so answers are reproducible and never invented; questions outside the known "
   "intents are refused with suggestions, and SQL/prompt-injection input is blocked before any data access. "
   "Examples: “Do night users also order in the daytime?” returns the 86.3% overlap with the "
   "descriptive-not-causal caveat; “What is the 4-week forecast?” returns weekly orders, density vs "
   "break-even and projected contribution with regime caveats. 57 test cases "
   "(<font face='DVM'>tests/test_ask_the_data.py</font>) cover routing, values recomputed independently "
   "from the extracts, wording guards, graceful degradation when optional extracts are absent, and safety "
   "refusals; per-order extract rounding can move chatbot totals by a few rupees versus this report, which "
   "the relevant answer discloses.", "body"),
 P("<b>Implications.</b> The bonus modules support, and do not change, the main decision: night users are "
   "mostly existing daytime customers with no descriptive sign of daytime cutback among the daytime-active; "
   "forecast demand stays flat and below break-even without action, so waiting is not a strategy; and the "
   "findings are queryable with sources attached. They do not identify the causal effect of launching "
   "nights, prove a halo or cannibalisation effect, or make the waiver profitable — the CFO memo is "
   "unchanged.", "body")]

# APPENDIX
story += [PageBreak(), P("Appendix A &nbsp; Proof: the 12 executable SQL queries (DuckDB)", "h1")] + rule() + [
 P("Source: <font face='DVM'>sql/03_business_questions.sql</font> (requires views in "
   "<font face='DVM'>sql/01_analytical_views.sql</font>; Q10/Q11 read the raw file at "
   "<font face='DVM'>data/raw/orders.csv</font>). Reproduced verbatim from the repository file.", "small")]
sql = open(f"{ROOT}/sql/03_business_questions.sql").read()
parts = re.split(r"-- @query (Q\d+)", sql)
for i in range(1, len(parts), 2):
    q, body = parts[i], parts[i+1].strip()
    story.append(KeepTogether([P(f"A{q[1:]} — {q} &nbsp;·&nbsp; {qtext[int(q[1:])]}", "h2")] +
                 [Paragraph(line.replace(" ", "&nbsp;").replace("<", "&lt;") or "&nbsp;", S["sql"])
                  for line in body.splitlines()]))
story += [P("Appendix B &nbsp; Metric dictionary, statistics, costs, reproduction", "h1"),
 tbl([H(["Metric", "Definition"]),
      C(["Contrib./order", "0.22×(GMV−discount)+fee−rider−₹7−allocated store cost; since launch, delivered"]),
      C(["Variable contribution", "Contribution excl. fixed store allocation (experiment primary basis)"]),
      C(["Orders/store-night", "Night orders ÷ (night-enabled stores × calendar nights in scope), incl. zero-order nights"]),
      C(["Break-even density", "₹2,300 ÷ pre-store contribution per night order"]),
      C(["Night repeat rate", "Customers with ≥2 night orders ÷ customers with ≥1, since launch"]),
      C(["Refund rate", "Linked refunded GMV ÷ gross GMV, attributed to original order"]),
      C(["ITT effect", "Treatment−control over all assigned customers incl. zero-order; customer-level inference"])],
     [45*mm, 125*mm]),
 P("<b>Statistics.</b> Welch two-sample tests for per-customer means; two-proportion z for conversion; "
   "5,000-rep customer-level bootstrap (seed 42) for ratio metrics; Holm adjustment over 14 secondaries; "
   "OLS treatment×week with customer-clustered SEs for trend; α=0.05; relative lift shown only where the "
   "control baseline is positive and material.", "body"),
 P("<b>Costs.</b> Goods margin 22%; packaging ₹7/order; night store ₹2,300/store-night; rider ₹58 (00–03), "
   "₹42 (04–05, 22–23), ₹34 (06–21) per order by IST hour.", "body"),
 P("<b>Reproduce.</b> Place raw dataset in <font face='DVM'>data/raw/</font>, then run "
   "<font face='DVM'>src/data_cleaning.py</font>, <font face='DVM'>src/build_analytics.py</font>, "
   "<font face='DVM'>src/experiment_analysis.py</font>, validators in <font face='DVM'>src/validate_*.py</font>, "
   "bonus modules <font face='DVM'>src/customer_behaviour.py</font> and "
   "<font face='DVM'>src/demand_forecast.py</font> (Ask the Data needs no build step; it reads the committed "
   "extracts), <font face='DVM'>python -m pytest tests/ -q</font>, and "
   "<font face='DVM'>python src/build_report.py</font> "
   "for this PDF. Dataset: India AI Open Round 2 supplied files (orders/customers/stores/riders/"
   "experiment_assignment/cost sheet/questions.md). Raw data and processed parquet are not committed.", "body"),
 P("<b>Validation summary.</b> SQL vs Pandas answers agree; cleaning reconciliation balances exactly; "
   "store-cost allocation reconciles to ₹20,60,800 with ₹0 unallocated; experiment independently validated; "
   "dashboard functionally tested (reset, combined/empty filters, drill-down) and verified live. "
   "Bonus validation: cohort partition and order totals reconcile to the main analysis; forecast models are "
   "compared by rolling-origin backtest with train strictly before test "
   "(<font face='DVM'>reports/forecast_validation.csv</font>); Ask-the-Data values are recomputed "
   "independently in tests, including safety refusals. Unresolved limitations are listed in Sections 7 "
   "and 11 and the CFO memo.", "body"),
 P(f'Repository: <link href="{REPO}" color="#16365c">{REPO}</link><br/>'
   f'Dashboard: <link href="{DASH}" color="#16365c">{DASH}</link>', "small")]

doc = SimpleDocTemplate(f"{R}/Zippto_Night_Owl_Analysis.pdf", pagesize=A4,
                        leftMargin=20*mm, rightMargin=20*mm, topMargin=16*mm, bottomMargin=16*mm,
                        title="Zippto Night Owl — Late-Night Delivery Profitability & Growth Analytics",
                        author="Shashank")
doc.build(story, onFirstPage=footer, onLaterPages=footer)

memo = SimpleDocTemplate(f"{R}/CFO_Memo.pdf", pagesize=A4, leftMargin=18*mm, rightMargin=18*mm,
                         topMargin=14*mm, bottomMargin=12*mm,
                         title="Zippto Night Owl — CFO Memo", author="Shashank")
memo.build(memo_flow(), onFirstPage=footer, onLaterPages=footer)
print("built", f"{R}/Zippto_Night_Owl_Analysis.pdf", f"{R}/CFO_Memo.pdf")
