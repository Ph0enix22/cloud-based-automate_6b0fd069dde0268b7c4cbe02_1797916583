"""
AWS Lambda: automated image moderation.

Trigger : S3 ObjectCreated event on the uploads bucket (prefix uploads/)
Flow    : read bucket/key -> Rekognition DetectModerationLabels -> classify SAFE/UNSAFE
          -> write one JSON result per image to s3://<RESULTS_BUCKET>/results/
Env vars: RESULTS_BUCKET   (required)  e.g. modpipe-results-bitm
          UNSAFE_THRESHOLD (optional)  default 80
          MIN_CONFIDENCE   (optional)  default 50
"""
import json
import logging
import os
import urllib.parse
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

rekognition = boto3.client("rekognition")
s3 = boto3.client("s3")

RESULTS_BUCKET = os.environ.get("RESULTS_BUCKET", "modpipe-results-bitm")
UNSAFE_THRESHOLD = float(os.environ.get("UNSAFE_THRESHOLD", "80"))
MIN_CONFIDENCE = float(os.environ.get("MIN_CONFIDENCE", "50"))
SUPPORTED = (".jpg", ".jpeg", ".png")


def detect_labels(bucket, key):
    """Call Rekognition and return a simplified list of moderation labels."""
    resp = rekognition.detect_moderation_labels(
        Image={"S3Object": {"Bucket": bucket, "Name": key}},
        MinConfidence=MIN_CONFIDENCE,
    )
    return [
        {
            "name": lbl["Name"],
            "parent": lbl.get("ParentName", ""),
            "confidence": round(float(lbl["Confidence"]), 2),
        }
        for lbl in resp.get("ModerationLabels", [])
    ]


def classify(image_key, labels):
    """Turn Rekognition labels into the project's result record."""
    if labels:
        top = max(labels, key=lambda l: l["confidence"])
        top_label, max_conf = top["name"], top["confidence"]
    else:
        top_label, max_conf = "None", 0.0
    status = "UNSAFE" if max_conf >= UNSAFE_THRESHOLD else "SAFE"
    return {
        "image_key": image_key,
        "processed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": status,
        "top_label": top_label,
        "max_confidence": max_conf,
        "label_count": len(labels),
        "labels": labels,
    }


def store_result(result):
    """Write the result as single-line JSON (Athena JSON SerDe friendly)."""
    name = os.path.splitext(os.path.basename(result["image_key"]))[0]
    out_key = f"results/{name}.json"
    s3.put_object(
        Bucket=RESULTS_BUCKET,
        Key=out_key,
        Body=json.dumps(result),
        ContentType="application/json",
    )
    return out_key


def lambda_handler(event, context):
    processed = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

        if not key.lower().endswith(SUPPORTED):
            logger.info("Skipping unsupported file: %s", key)
            continue

        try:
            labels = detect_labels(bucket, key)
            result = classify(key, labels)
            out_key = store_result(result)
            logger.info("Processed %s -> %s (%s)", key, out_key, result["status"])
            processed.append({"image": key, "status": result["status"], "result": out_key})
        except ClientError as err:
            logger.error("AWS error for %s: %s", key, err)
        except Exception:  # keep processing other records
            logger.exception("Unexpected error for %s", key)

    return {"statusCode": 200, "body": json.dumps({"processed": processed})}
