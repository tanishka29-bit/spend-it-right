"""Spend It Right: campaign planner. Prices are SIMULATED."""
import json
import re

import pandas as pd
import streamlit as st


def make_plan(data, budget, removed, audit=True):
    """Best expected views per rupee, adjusted by the trend and audit agents."""
    pool = data[(data.beauty_share >= 0.2) & ~data.creator_id.isin(removed)].copy()
    weight = pool.check_flag.map({True: 0.7 if audit else 1.0, False: 1.0})
    pool["score"] = (pool.predicted_mid * pool.trend * weight
                     / pool.price_simulated.clip(lower=budget / 10))
    left, chosen = budget, []
    for _, c in pool.sort_values("score", ascending=False).iterrows():
        cap = (0.1 if audit and c.check_flag else 0.3) * budget  # less money if flagged
        if len(chosen) < 10 and c.price_simulated <= min(left, cap):
            chosen.append(c)
            left -= c.price_simulated
    return pd.DataFrame(chosen), left


def read_budget(text):
    text = text.lower().replace(",", "")
    lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lac)", text)
    if lakh:
        return int(float(lakh.group(1)) * 100000)
    rupees = re.search(r"(?:₹|rs\.?|budget(?: to)?)\s*(\d{4,})", text)
    return int(rupees.group(1)) if rupees else None


def ask_llm(instruction, text):
    """Returns a dict, or None if Gemini is unavailable."""
    try:
        from google import genai
        client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
    except Exception:
        return None
    for model in ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-flash-latest"]:
        try:
            out = client.models.generate_content(
                model=model, contents=instruction + "\nUser text: " + text,
                config={"response_mime_type": "application/json"})
            result = json.loads(out.text)
            if isinstance(result, dict):
                return result
        except Exception:
            continue
    return None


def understand_goal(goal):
    r = ask_llm('Return JSON {"beauty": true or false, "budget": integer rupees or null}. '
                'beauty is true for skincare, sunscreen, makeup or cosmetics campaigns. '
                'Use only a budget the user stated.', goal)
    if r is None:  # backup rules
        words = "sunscreen|skin|beauty|makeup|cosmetic"
        return bool(re.search(words, goal.lower())), read_budget(goal)
    budget = read_budget(goal) or r.get("budget")
    return bool(r.get("beauty")), int(budget) if budget else None


def understand_message(message):
    """Turns free wording into a command the rules below can follow."""
    r = ask_llm('Return JSON {"action": "budget", "remove", "why" or "other", '
                '"creator": integer or null, "budget": integer rupees or null}. '
                'Use only numbers the user stated.', message)
    if r is None:
        return message
    if r.get("action") == "budget" and r.get("budget"):
        return f"cut to ₹{int(r['budget'])}"
    if r.get("action") in ("remove", "why") and r.get("creator"):
        return f"{r['action']} Creator_{int(r['creator']):03d}"
    return "other" if r.get("action") == "other" else message


def why_left_out(c, budget, removed):
    if c.creator_id in removed:
        return "You removed this creator."
    if c.beauty_share < 0.2:
        return "Brand fit: under 20% of recent videos are about beauty or skin."
    if c.price_simulated > 0.3 * budget:
        return "Price is above the 30% limit for one creator."
    if c.check_flag and c.price_simulated > 0.1 * budget:
        return "Flagged for checking, and price is above the 10% limit for flagged creators."
    return "Other choices scored higher or used up the budget or the 10 places."


def reason(c):
    parts = [f"{c.beauty_share:.0%} of recent videos are about beauty or skin",
             f"expected {c.predicted_mid:,.0f} views "
             f"(range {c.predicted_low:,.0f} to {c.predicted_high:,.0f})"]
    if c.get("usual_views", 0) > 0:
        parts.append(f"that is {c.predicted_mid / c.usual_views:.1f}x their usual views")
    if c.check_flag:
        parts.append("please check the numbers: unusual like rate or view spike")
    return "; ".join(parts) + "."


st.set_page_config(page_title="Spend It Right", layout="wide")
st.title("Spend It Right")
st.caption("Prototype using 2019 public YouTube data. Prices are simulated.")

try:
    data = pd.read_csv("creators_for_app.csv")
except FileNotFoundError:
    st.error("Add creators_for_app.csv to the same folder as app.py.")
    st.stop()

state = st.session_state
state.setdefault("budget", None)
state.setdefault("removed", set())
state.setdefault("reply", "")
state.setdefault("approved", False)

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&family=Space+Grotesk:wght@600;700&display=swap');
@keyframes rise {from {opacity:0; transform:translateY(18px)} to {opacity:1; transform:none}}
@keyframes glow {0%,100% {opacity:.55} 50% {opacity:1}}
.stApp {background:radial-gradient(circle at 15% 0%,#2a1b6b 0,transparent 42%),
  radial-gradient(circle at 90% 15%,#0c4a66 0,transparent 38%),#080c1f; color:#eef0ff; font-family:Inter,sans-serif}
header[data-testid="stHeader"] {background:transparent}
.stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3 {color:#eef0ff}
h1,h2,h3 {font-family:'Space Grotesk',sans-serif !important}
.hero {text-align:center; padding:26px 10px 10px; animation:rise .7s ease}
.hero h1 {font-size:clamp(2rem,5vw,3.6rem); line-height:1.1; margin:0;
  background:linear-gradient(90deg,#fff,#c4b5fd,#67e8f9); -webkit-background-clip:text; -webkit-text-fill-color:transparent}
.pill {display:inline-block; padding:4px 14px; border-radius:99px; border:1px solid #6d5ce7;
  margin-bottom:14px; font-size:.85rem; animation:glow 3s infinite}
.card {background:rgba(255,255,255,.05); border:1px solid rgba(167,139,250,.35); border-radius:16px;
  padding:18px; min-height:130px; margin-top:14px; animation:rise .9s ease; transition:.25s}
.card:hover {transform:translateY(-5px); border-color:#67e8f9; box-shadow:0 8px 30px rgba(103,232,249,.18)}
.stApp input {background:#141a36 !important; color:#fff !important}
.stApp button {background:rgba(255,255,255,.06); color:#eef0ff; border:1px solid rgba(167,139,250,.45); border-radius:12px}
.stApp button[kind="primary"], .stApp [data-testid="stBaseButton-primary"] {
  background:linear-gradient(90deg,#7c3aed,#0891b2); border:0; color:#fff}
[data-testid="stMetric"] {background:rgba(255,255,255,.05); border-radius:14px; padding:12px; animation:rise .6s ease}
[data-testid="stMetricValue"] {color:#fff}
[data-testid="stExpander"] {background:rgba(255,255,255,.04); border-radius:12px; animation:rise .6s ease}
[data-testid="stExpander"] summary:hover {color:#67e8f9}
@media (prefers-reduced-motion: reduce) {* {animation:none !important}}
</style>""", unsafe_allow_html=True)

EXAMPLES = ["Sunscreen launch for college students, ₹10 lakh",
            "New makeup range for young adults, ₹6 lakh",
            "Skincare kit launch, ₹3 lakh"]


def use_example(text):
    state.goal, state.run = text, True


if not state.budget:
    st.markdown('<div class="hero"><span class="pill">3 agents · 1 clear decision</span>'
                '<h1>Spend your creator budget<br>on views, not followers.</h1>'
                '<p>Say what you want to launch. See who to back, what to pay and what to check.</p></div>',
                unsafe_allow_html=True)

goal = st.text_input("What do you want to achieve?", key="goal",
                     placeholder="Sunscreen launch for college students, ₹10 lakh")
if not state.budget:
    st.caption("Or try an example")
    for col, text in zip(st.columns(3), EXAMPLES):
        col.button(text, on_click=use_example, args=(text,), use_container_width=True)
run = state.pop("run", False)
if st.button("Make my plan", type="primary") or run:
    beauty, budget = understand_goal(goal)
    if not beauty:
        state.budget = None
        st.warning("I can't plan that one yet. My data was checked for **beauty and skincare** "
                   "only, so I won't guess for other products.")
        st.write("Try something like one of these:")
        for text in EXAMPLES:
            st.button(text, on_click=use_example, args=(text,), key="help " + text)
    elif not budget:
        st.info("Add your budget, for example: ₹10 lakh.")
    else:
        state.budget, state.removed = budget, set()
        state.now = state.before = None
        state.history = []
        st.rerun()
        state.reply, state.approved = "", False

if not state.budget:
    for col, (title, body) in zip(st.columns(3), [
            ("📈 Trend Scout", "Checks whether your topic is growing or flat."),
            ("🎯 Influencer Intel", "A trained model predicts each creator's views, with a range."),
            ("🛡️ Campaign Auditor", "Flags unusual numbers and checks brand fit.")]):
        col.markdown(f'<div class="card"><h3>{title}</h3>{body}</div>', unsafe_allow_html=True)

if state.budget:
    typed = st.chat_input("Ask me: why not a creator, remove one, or change the budget")
    message = typed or state.pop("quick", None)
    if message:
        message = understand_message(message)
        found = re.search(r"creator[_ ]?(\d+)", message.lower())
        name = f"Creator_{int(found.group(1)):03d}" if found else None
        new_budget = read_budget(message)
        if new_budget:
            state.budget, state.approved = new_budget, False
            state.reply = f"Budget changed to ₹{new_budget:,}."
        elif name not in set(data.creator_id):
            state.reply = ("I can help with this campaign only. Try: why not Creator_012, "
                           "remove Creator_012, or cut the budget to 6 lakh.")
        elif "remove" in message.lower():
            state.removed.add(name)
            state.approved = False
            state.reply = f"Removed {name} and rebuilt the plan."
        else:
            now, _ = make_plan(data, state.budget, state.removed)
            c = data[data.creator_id == name].iloc[0]
            if not now.empty and name in set(now.creator_id):
                why = "It is in the plan."
            else:
                why = why_left_out(c, state.budget, state.removed)
            state.reply = (f"{name}: {why} Simulated price ₹{c.price_simulated:,.0f}. "
                           f"{reason(c)}")

    plan, left = make_plan(data, state.budget, state.removed)
    if state.reply:
        st.chat_message("assistant").write(state.reply)
    if plan.empty:
        st.info("No creator fits this budget. Try a bigger one.")
        st.stop()

    picked = set(plan.creator_id)
    views = plan.predicted_mid.sum()
    now = (state.budget, frozenset(picked), views)
    if state.get("now") != now:
        state.before, state.now = state.get("now"), now
        state.setdefault("history", []).append(
            {"Budget (₹)": state.budget, "Creators": len(plan), "Expected views": round(views)})

    st.subheader(f"My recommendation: back {len(plan)} creators")
    st.write("I chose beauty creators with the most expected views per rupee, "
             "with limits so no single creator takes too much.")
    x, y, z = st.columns(3)
    x.metric("Money used", f"₹{state.budget - left:,.0f}", f"of ₹{state.budget:,}", delta_color="off")
    y.metric("Expected views (rough total)", f"{views:,.0f}")
    z.metric("To check before paying", int(plan.check_flag.sum()))

    if state.before:
        b_budget, b_ids, b_views = state.before
        added = ", ".join(sorted(picked - b_ids)) or "none"
        dropped = ", ".join(sorted(b_ids - picked)) or "none"
        st.info(f"**What changed:** budget ₹{b_budget:,} → ₹{state.budget:,}; "
                f"expected views {b_views:,.0f} → {views:,.0f}. "
                f"Added: {added}. Dropped: {dropped}.")

    others = data[~data.creator_id.isin(picked)].copy()
    others["per_rupee"] = others.predicted_mid / others.price_simulated
    top_left = others.nlargest(5, "per_rupee")

    q1, q2, q3 = st.columns(3)
    first_out = top_left.creator_id.iloc[0]
    q1.button(f"Why not {first_out}?", on_click=state.update, kwargs={"quick": f"why {first_out}"})
    q2.button("What if I had ₹6 lakh?", on_click=state.update, kwargs={"quick": "cut to 6 lakh"})
    biggest = plan.loc[plan.price_simulated.idxmax(), "creator_id"]
    q3.button(f"Drop {biggest}", on_click=state.update, kwargs={"quick": f"remove {biggest}"})

    tab1, tab2, tab3, tab4 = st.tabs(["The plan", "Trade-offs", "Agent disagreements", "Risks"])
    with tab1:
        st.bar_chart(plan.set_index("creator_id")["predicted_mid"])
        for _, c in plan.iterrows():
            flag = " · please check" if c.check_flag else ""
            with st.expander(f"{c.creator_id} · ₹{c.price_simulated:,.0f} (simulated) · "
                             f"about {c.predicted_mid:,.0f} views{flag}"):
                st.write(reason(c))
    with tab2:
        st.write("Strong options I did not pick:")
        for _, c in top_left.iterrows():
            st.write(f"**{c.creator_id}:** {c.predicted_mid:,.0f} expected views for "
                     f"₹{c.price_simulated:,.0f}. {why_left_out(c, state.budget, state.removed)}")
    with tab3:
        no_audit, _ = make_plan(data, state.budget, state.removed, audit=False)
        clashes = [c for _, c in no_audit.iterrows() if c.check_flag]
        for c in clashes:
            verdict = ("Kept within the smaller limit." if c.creator_id in picked
                       else why_left_out(c, state.budget, state.removed))
            st.warning(f"{c.creator_id}: the model expects {c.predicted_mid:,.0f} views, "
                       f"but the Auditor flagged the numbers. {verdict}")
        if not clashes:
            st.write("The Auditor's flags did not change who is in this plan.")
        st.write("Beauty topics were nearly flat, so the Trend Scout had little effect.")
    with tab4:
        st.write("The data is from 2019 and prices are made up. One video can do far worse "
                 "or better than expected. In our tests, plans did not beat simply "
                 "choosing by past median views.")

    with st.expander("Compare two creators"):
        names = sorted(data[data.beauty_share >= 0.2].creator_id)
        chosen = st.multiselect("Pick two", names, max_selections=2)
        for col, name in zip(st.columns(2), chosen):
            c = data[data.creator_id == name].iloc[0]
            col.metric(name, f"{c.predicted_mid:,.0f} views", f"₹{c.price_simulated:,.0f} simulated",
                       delta_color="off")
            col.write(reason(c))
    with st.expander("What would a different budget buy?"):
        rows = [{"Budget in lakh": n, "Expected views":
                 make_plan(data, n * 100000, state.removed)[0].get("predicted_mid", pd.Series(dtype=float)).sum()}
                for n in [2, 4, 6, 8, 10, 15]]
        st.line_chart(pd.DataFrame(rows).set_index("Budget in lakh"))
        st.caption("Rough totals of predictions with simulated prices. Not a promise.")
    with st.expander("Changes so far"):
        st.dataframe(pd.DataFrame(state.get("history", [])), hide_index=True)
    with st.expander("How I work"):
        st.write("A trained model predicts views. Simple rules check topic trends, unusual "
                 "numbers and brand fit. An AI model reads your words. Code does the sums.")

    b1, b2 = st.columns(2)
    if b1.button("Approve plan", type="primary"):
        state.approved = True
        st.balloons()
    b2.button("Start over", on_click=state.update, kwargs={"budget": None, "goal": ""})
    if state.approved:
        st.success("Plan approved.")
        st.download_button("Download approved plan",
                           plan[["creator_id", "price_simulated", "predicted_low",
                                 "predicted_mid", "predicted_high"]].to_csv(index=False),
                           "approved_plan.csv")
