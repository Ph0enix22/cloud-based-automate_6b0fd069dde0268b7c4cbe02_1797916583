"""
Upload one or more images to the uploads bucket to trigger the moderation pipeline.

Usage:
    python scripts/upload_image.py path/to/image1.jpg [path/to/image2.png ...]
Env:
    UPLOAD_BUCKET (default modpipe-uploads-bitm), AWS_REGION (default ap-south-1)
"""
import os
import sys

import boto3

BUCKET = os.environ.get("UPLOAD_BUCKET", "modpipe-uploads-bitm")
REGION = os.environ.get("AWS_REGION", "ap-south-1")
ALLOWED = (".jpg", ".jpeg", ".png")


def main(paths):
    if not paths:
        print(__doc__)
        sys.exit(1)
    s3 = boto3.client("s3", region_name=REGION)
    for path in paths:
        if not path.lower().endswith(ALLOWED):
            print(f"Skipping {path}: only JPG/PNG supported")
            continue
        key = f"uploads/{os.path.basename(path)}"
        s3.upload_file(path, BUCKET, key)
        print(f"Uploaded {path} -> s3://{BUCKET}/{key}")


if __name__ == "__main__":
    main(sys.argv[1:])
