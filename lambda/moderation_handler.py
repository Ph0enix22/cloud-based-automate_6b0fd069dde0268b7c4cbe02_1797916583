"""
Lambda function: triggered by an S3 upload event.
1. Reads bucket + key from the event
2. Calls Rekognition DetectModerationLabels
3. Classifies SAFE / UNSAFE
4. Stores the result JSON in the results bucket (format in README)
"""


def lambda_handler(event, context):
    # TODO
    pass
