"""Spend It Right: starter screen. ALL DATA HERE IS MADE UP."""
import re

import pandas as pd
import streamlit as st

# Fake creators. Replace with the model's predictions file later.
CREATORS = pd.DataFrame(
    [
        ("Creator A", "skincare", 40000, 90000, 150000, 200000),
        ("Creator B", "skincare", 60000, 100000, 140000, 150000),
        ("Creator C", "college life", 30000, 70000, 160000, 120000),
        ("Creator D", "skincare", 20000, 40000, 70000, 250000),
        ("Creator E", "college life", 25000, 55000, 90000, 100000),
        ("Creator F", "makeup", 35000, 60000, 95000, 130000),
    ],
    columns=["creator_id", "topic", "predicted_low", "predicted_mid",
             "predicted_high", "price_simulated"],
)


def make_plan(budget, removed):
    """Pick creators with the most expected views per rupee (one video each)."""
    pool = CREATORS[~CREATORS.creator_id.isin(removed)].copy()
    pool["views_per_rupee"] = pool.predicted_mid / pool.price_simulated
    left, chosen = budget, []
    for _, c in pool.sort_values("views_per_rupee", ascending=False).iterrows():
        # No creator may take more than 30% of the budget
        if c.price_simulated <= min(left, 0.3 * budget):
            chosen.append(c)
            left -= c.price_simulated
    return pd.DataFrame(chosen), left


def read_budget(text):
    """Find '6 lakh' or '₹6,00,000' in a sentence. Returns None if absent."""
    text = text.lower().replace(",", "")
    lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lac)", text)
    if lakh:
        return int(float(lakh.group(1)) * 100000)
    rupees = re.search(r"(?:₹|rs\.?|budget(?: to)?)\s*(\d{4,})", text)
    return int(rupees.group(1)) if rupees else None


st.set_page_config(page_title="Spend It Right", layout="wide")
st.title("Spend It Right")
st.warning("Demo only: creators, views and prices are all made up.")

state = st.session_state
state.setdefault("budget", None)
state.setdefault("removed", set())
state.setdefault("reply", "")
state.setdefault("approved", False)

goal = st.text_input(
    "What do you want to achieve?",
    placeholder="Sunscreen launch for college students, ₹10 lakh",
)
if st.button("Make my plan"):
    budget = read_budget(goal)
    if budget:
        state.budget, state.removed = budget, set()
        state.reply, state.approved = "", False
    else:
        st.info("Add your budget, for example: ₹10 lakh.")

if state.budget:
    message = st.chat_input("Try: Why not Creator D? / Remove Creator B / Cut to 6 lakh")
    if message:
        name = re.search(r"creator\s+([a-f])\b", message.lower())
        name = f"Creator {name.group(1).upper()}" if name else None
        new_budget = read_budget(message)
        if new_budget:
            state.budget, state.approved = new_budget, False
            state.reply = f"Budget changed to ₹{new_budget:,}."
        elif name and "remove" in message.lower():
            state.removed.add(name)
            state.approved = False
            state.reply = f"Removed {name} and rebuilt the plan."
        elif name:
            plan_now, _ = make_plan(state.budget, state.removed)
            c = CREATORS[CREATORS.creator_id == name].iloc[0]
            if not plan_now.empty and name in set(plan_now.creator_id):
                status = "is in the plan"
            else:
                status = "is not in the plan"
            state.reply = (
                f"{name} {status}. Expected views: {c.predicted_mid:,}. "
                f"Simulated price: ₹{c.price_simulated:,}."
            )
        else:
            state.reply = "I can explain, remove a creator or change the budget."

    plan, left = make_plan(state.budget, state.removed)
    if state.reply:
        st.info(state.reply)
    if plan.empty:
        st.info("No creator fits this budget. Try a bigger one.")
    else:
        st.subheader(f"Plan for ₹{state.budget:,}")
        table = plan[["creator_id", "topic", "price_simulated",
                      "predicted_low", "predicted_mid", "predicted_high"]]
        table.columns = ["Creator", "Topic", "Price (simulated)",
                         "Low views", "Expected views", "High views"]
        st.dataframe(table, hide_index=True)
        st.write(f"Expected views, added up: {plan.predicted_mid.sum():,}")
        st.write(f"Money not used: ₹{left:,}")
        if st.button("Approve plan"):
            state.approved = True
        if state.approved:
            st.success("Plan approved.")
