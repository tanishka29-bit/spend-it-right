"""Spend It Right: campaign planner. Prices are SIMULATED."""
import re

import pandas as pd
import streamlit as st


def make_plan(data, budget, removed):
    """Best expected views per rupee, adjusted by the trend and audit agents."""
    pool = data[(data.beauty_share >= 0.2) & ~data.creator_id.isin(removed)].copy()
    weight = pool.check_flag.map({True: 0.7, False: 1.0})
    pool["score"] = (pool.predicted_mid * pool.trend * weight
                     / pool.price_simulated.clip(lower=budget / 10))
    left, chosen = budget, []
    for _, c in pool.sort_values("score", ascending=False).iterrows():
        cap = (0.1 if c.check_flag else 0.3) * budget  # less money if flagged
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


def reason(c):
    parts = [f"{c.beauty_share:.0%} of recent videos are about beauty or skin",
             f"expected {c.predicted_mid:,.0f} views "
             f"(range {c.predicted_low:,.0f} to {c.predicted_high:,.0f})"]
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

goal = st.text_input("What do you want to achieve?",
                     placeholder="Sunscreen launch for college students, ₹10 lakh")
if st.button("Make my plan"):
    if not re.search("sunscreen|skin|beauty|makeup|cosmetic", goal.lower()):
        st.info("This prototype only plans beauty and skincare campaigns.")
    elif not read_budget(goal):
        st.info("Add your budget, for example: ₹10 lakh.")
    else:
        state.budget, state.removed = read_budget(goal), set()
        state.reply, state.approved = "", False

if state.budget:
    message = st.chat_input("Try: Why not Creator_012? / Remove Creator_012 / Cut to 6 lakh")
    if message:
        found = re.search(r"creator[_ ]?(\d+)", message.lower())
        name = f"Creator_{int(found.group(1)):03d}" if found else None
        new_budget = read_budget(message)
        if new_budget:
            state.budget, state.approved = new_budget, False
            state.reply = f"Budget changed to ₹{new_budget:,}."
        elif name not in set(data.creator_id):
            state.reply = "Name a creator from the data, or give a new budget."
        elif "remove" in message.lower():
            state.removed.add(name)
            state.approved = False
            state.reply = f"Removed {name} and rebuilt the plan."
        else:
            now, _ = make_plan(data, state.budget, state.removed)
            c = data[data.creator_id == name].iloc[0]
            if not now.empty and name in set(now.creator_id):
                why = "It is in the plan."
            elif name in state.removed:
                why = "You removed it."
            elif c.beauty_share < 0.2:
                why = "Left out: too little beauty content."
            else:
                why = "Left out: other choices fit the budget and limits better."
            state.reply = (f"{name}: {why} Simulated price ₹{c.price_simulated:,.0f}. "
                           f"{reason(c)}")

    plan, left = make_plan(data, state.budget, state.removed)
    if state.reply:
        st.info(state.reply)
    if plan.empty:
        st.info("No creator fits this budget. Try a bigger one.")
    else:
        st.subheader(f"Plan for ₹{state.budget:,}")
        table = plan[["creator_id", "price_simulated", "predicted_low",
                      "predicted_mid", "predicted_high", "check_flag"]].copy()
        table.columns = ["Creator", "Price (simulated)", "Low views",
                         "Expected views", "High views", "Please check"]
        st.dataframe(table, hide_index=True)
        st.write(f"Expected views, added up: {plan.predicted_mid.sum():,.0f}")
        st.write(f"Money not used: ₹{left:,.0f}")
        st.subheader("Why these creators")
        for _, c in plan.iterrows():
            st.write(f"**{c.creator_id}:** {reason(c)}")
        st.subheader("What could prove this wrong")
        st.write("The data is from 2019, prices are made up, one video can do far "
                 "worse or better than expected, and beauty topics showed little growth.")
        if st.button("Approve plan"):
            state.approved = True
        if state.approved:
            st.success("Plan approved.")
