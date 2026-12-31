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

goal = st.text_input("What do you want to achieve?",
                     placeholder="Sunscreen launch for college students, ₹10 lakh")
if st.button("Make my plan"):
    beauty, budget = understand_goal(goal)
    if not beauty:
        st.info("This prototype only plans beauty and skincare campaigns.")
    elif not budget:
        st.info("Add your budget, for example: ₹10 lakh.")
    else:
        state.budget, state.removed = budget, set()
        state.reply, state.approved = "", False

if state.budget:
    message = st.chat_input("Try: Why not Creator_012? / Remove Creator_012 / Cut to 6 lakh")
    if message:
        message = understand_message(message)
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
            else:
                why = why_left_out(c, state.budget, state.removed)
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
        picked = set(plan.creator_id)
        st.subheader("Where my agents disagree")
        no_audit, _ = make_plan(data, state.budget, state.removed, audit=False)
        clashes = [c for _, c in no_audit.iterrows() if c.check_flag]
        for c in clashes:
            verdict = ("Kept, within the smaller limit. Please check before paying."
                       if c.creator_id in picked else
                       "Left out. " + why_left_out(c, state.budget, state.removed))
            st.write(f"**{c.creator_id}:** Influencer Intel expects "
                     f"{c.predicted_mid:,.0f} views, but the Auditor flagged the numbers. {verdict}")
        if not clashes:
            st.write("No flagged creator would have made this plan, even without the audit.")

        st.subheader("What I gave up")
        others = data[~data.creator_id.isin(picked)].copy()
        others["per_rupee"] = others.predicted_mid / others.price_simulated
        for _, c in others.nlargest(5, "per_rupee").iterrows():
            st.write(f"**{c.creator_id}:** {c.predicted_mid:,.0f} expected views for "
                     f"₹{c.price_simulated:,.0f}. {why_left_out(c, state.budget, state.removed)}")

        st.subheader("What could prove this wrong")
        st.write("The data is from 2019, prices are made up, one video can do far "
                 "worse or better than expected, and beauty topics showed little growth.")
        if st.button("Approve plan"):
            state.approved = True
        if state.approved:
            st.success("Plan approved.")
