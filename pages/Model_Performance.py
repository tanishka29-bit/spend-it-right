"""Results copied from our Colab test runs (December 2026). Not recomputed live."""
import pandas as pd
import streamlit as st

st.title("Model performance")
st.caption("Recorded test results. Lower error is better. Error = mean absolute "
           "difference of log(1 + views).")
st.write("**Model:** LightGBM quantile regression on YouNiverse YouTube data. "
         "Trained on older videos, tested on newer ones.")

a, b, c = st.columns(3)
a.metric("Model error", "0.780")
b.metric("Inside the 80% range", "80.2%")
c.metric("Later videos tested", "33,358")


def compare(title, values):
    st.subheader(title)
    table = pd.DataFrame({"Method": list(values), "Error": list(values.values())})
    st.bar_chart(table.set_index("Method"), horizontal=True)
    st.dataframe(table, hide_index=True)


compare("Against past-performance baselines",
        {"Our model": 0.780, "Recent median": 0.811, "Recent average": 1.021})
compare("Against a small language model (98 videos)",
        {"Our model": 0.727, "Recent median": 0.734, "Qwen2.5-3B": 1.544})
st.write("The first language model prompt returned filler numbers, so we changed it once.")

st.subheader("Plan test: our views per rupee divided by the other method's")
st.dataframe(pd.DataFrame({
    "Price basis and budget": ["Past views, ₹10 lakh", "Past views, ₹6 lakh",
                               "Subscribers, ₹10 lakh", "Subscribers, ₹6 lakh"],
    "vs most-followed": [0.90, 2.89, 3.50, 19.72],
    "vs past-median picking": [0.38, 0.68, 0.94, 0.94]}), hide_index=True)
st.warning("Where we fail: above 1.00 means we did better. Our plans did not beat "
           "picking by past median views. Prices are simulated.")

st.subheader("Limits")
st.write("2019 data. View counts were recorded at collection time, not at posting "
         "time. The large ratios depend heavily on the price assumption.")
