"""
Streamlit dashboard for the image moderation pipeline.

Run:  streamlit run dashboard/app.py
Data: Amazon Athena (modpipe_db.moderation_results). If Athena is unavailable,
      falls back to reading the JSON results directly from S3.
Env:  AWS_REGION (ap-south-1), RESULTS_BUCKET (modpipe-results-bitm),
      ATHENA_OUTPUT (s3://modpipe-athena-output-bitm/), ATHENA_DB (modpipe_db)
"""
import json
import os
import time

import boto3
import pandas as pd
import streamlit as st

REGION = os.environ.get("AWS_REGION", "ap-south-1")
RESULTS_BUCKET = os.environ.get("RESULTS_BUCKET", "modpipe-results-bitm")
ATHENA_OUTPUT = os.environ.get("ATHENA_OUTPUT", "s3://modpipe-athena-output-bitm/")
ATHENA_DB = os.environ.get("ATHENA_DB", "modpipe_db")

QUERY = f"""
SELECT image_key, status, top_label, max_confidence, label_count, processed_at
FROM {ATHENA_DB}.moderation_results
ORDER BY processed_at DESC
"""

st.set_page_config(page_title="Image Moderation Dashboard", page_icon="🛡️", layout="wide")


def run_athena(query):
    athena = boto3.client("athena", region_name=REGION)
    qid = athena.start_query_execution(
        QueryString=query,
        QueryExecutionContext={"Database": ATHENA_DB},
        ResultConfiguration={"OutputLocation": ATHENA_OUTPUT},
    )["QueryExecutionId"]
    while True:
        state = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]["State"]
        if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if state != "SUCCEEDED":
        raise RuntimeError(f"Athena query {state}")
    rows = athena.get_query_results(QueryExecutionId=qid)["ResultSet"]["Rows"]
    header = [c["VarCharValue"] for c in rows[0]["Data"]]
    data = [[c.get("VarCharValue") for c in r["Data"]] for r in rows[1:]]
    return pd.DataFrame(data, columns=header)


def read_s3_results():
    s3 = boto3.client("s3", region_name=REGION)
    records = []
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=RESULTS_BUCKET, Prefix="results/"):
        for obj in page.get("Contents", []):
            if obj["Key"].endswith(".json"):
                body = s3.get_object(Bucket=RESULTS_BUCKET, Key=obj["Key"])["Body"].read()
                records.append(json.loads(body))
    return pd.DataFrame(records)


@st.cache_data(ttl=60)
def load_data():
    try:
        return run_athena(QUERY), "Amazon Athena"
    except Exception as err:  # fall back so the dashboard still works
        st.warning(f"Athena unavailable ({err}); trying S3.")
    try:
        return read_s3_results(), "Amazon S3"
    except Exception:
        return read_demo_snapshot(), "Demo snapshot (no AWS credentials on this host)"


def read_demo_snapshot():
    folder = os.path.join(os.path.dirname(__file__), "demo_data")
    records = []
    for name in sorted(os.listdir(folder)):
        if name.endswith(".json"):
            with open(os.path.join(folder, name)) as f:
                records.append(json.load(f))
    return pd.DataFrame(records)


st.title("🛡️ Automated Image Moderation Dashboard")
st.caption("S3 → Lambda → Amazon Rekognition → S3 → Athena → Streamlit")

if st.button("🔄 Refresh"):
    st.cache_data.clear()

df, source = load_data()
st.caption(f"Data source: {source}")

if df.empty:
    st.info("No moderation results yet. Upload an image to the uploads bucket to get started.")
    st.stop()

df["max_confidence"] = pd.to_numeric(df["max_confidence"], errors="coerce")
df["label_count"] = pd.to_numeric(df["label_count"], errors="coerce")

total = len(df)
unsafe = int((df["status"] == "UNSAFE").sum())
safe = total - unsafe

c1, c2, c3, c4 = st.columns(4)
c1.metric("Images processed", total)
c2.metric("Safe", safe)
c3.metric("Unsafe", unsafe)
c4.metric("Unsafe rate", f"{(unsafe / total * 100):.1f}%")

left, right = st.columns(2)
with left:
    st.subheader("Safe vs Unsafe")
    st.bar_chart(df["status"].value_counts())
with right:
    st.subheader("Top moderation labels")
    labels = df[df["top_label"] != "None"]["top_label"].value_counts()
    if labels.empty:
        st.write("No moderation labels detected yet.")
    else:
        st.bar_chart(labels)

st.subheader("Confidence by image")
st.bar_chart(df.set_index("image_key")["max_confidence"])

st.subheader("All results")
status_filter = st.multiselect("Filter by status", ["SAFE", "UNSAFE"], default=["SAFE", "UNSAFE"])
st.dataframe(df[df["status"].isin(status_filter)], use_container_width=True)
