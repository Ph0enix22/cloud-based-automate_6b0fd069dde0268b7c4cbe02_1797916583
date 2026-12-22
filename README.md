# Cloud-Based Automated Image Moderation Pipeline (AWS Rekognition)

A serverless, event-driven system that automatically checks uploaded images for unsafe content (explicit material, violence and similar categories) using **Amazon Rekognition**, stores the moderation results, and shows them on an interactive dashboard.

Built as a group project for the Smartbridge / SkillWallet **AWS Cloud Practitioner** program.

## How it works

```
User uploads image
      │
      ▼
Amazon S3 (uploads bucket) ──event──▶ AWS Lambda ──▶ Amazon Rekognition
                                          │          (DetectModerationLabels)
                                          ▼
                                 SAFE / UNSAFE classification
                                          │
                                          ▼
                              Amazon S3 (results bucket, JSON)
                                          │
                                          ▼
                                 Amazon Athena (SQL queries)
                                          │
                                          ▼
                                  Streamlit dashboard
```

IAM roles and policies give each service only the access it needs.

## Tech stack

| Layer | Service / tool |
|---|---|
| Storage | Amazon S3 |
| Compute | AWS Lambda (Python) |
| AI moderation | Amazon Rekognition |
| Security | AWS IAM |
| Analytics | Amazon Athena |
| Dashboard | Streamlit |
| SDK | boto3 |

## Repository structure

```
image-moderation-pipeline/
├── docs/            # requirement analysis, technical plan, final report
├── architecture/    # architecture diagram and design notes
├── lambda/          # Lambda function (S3 event → Rekognition → classify → store)
├── scripts/         # helper scripts (e.g. image upload)
├── athena/          # Athena table definition and analytics queries
├── dashboard/       # Streamlit dashboard app
├── sample_images/   # safe test images
├── requirements.txt
└── README.md
```

## AWS resource names

Everyone uses these exact names so the pieces connect.

| Resource | Name |
|---|---|
| Region | `ap-south-1` (Mumbai) |
| Upload bucket | `modpipe-uploads-bitm` |
| Results bucket | `modpipe-results-bitm` |
| Athena query output bucket | `modpipe-athena-output-bitm` |
| Lambda function | `modpipe-moderation-fn` |
| Lambda execution role | `modpipe-lambda-role` |
| Athena database | `modpipe_db` |
| Athena table | `moderation_results` |

> S3 bucket names are globally unique. If a name is taken, add a number and update this table.

## Moderation result format

One JSON file per image, stored at `s3://modpipe-results-bitm/results/<image-name>.json`:

```json
{
  "image_key": "uploads/test1.jpg",
  "processed_at": "2026-12-22T10:15:00Z",
  "status": "UNSAFE",
  "top_label": "Violence",
  "max_confidence": 97.4,
  "label_count": 2,
  "labels": [
    {"name": "Violence", "parent": "", "confidence": 97.4}
  ]
}
```

- `status` is `UNSAFE` if any label has confidence ≥ 80, otherwise `SAFE`.
- For a SAFE image with no labels: `top_label` = `"None"`, `max_confidence` = `0`, `labels` = `[]`.

## Local setup

```bash
git clone https://github.com/Ph0enix22/cloud-based-automate_6b0fd069dde0268b7c4cbe02_1797916583.git
cd cloud-based-automate_6b0fd069dde0268b7c4cbe02_1797916583
python -m venv venv
# Windows: venv\Scripts\activate   |   macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
aws configure   # use your own IAM user's keys, region ap-south-1
```

## Team workflow

1. Never push directly to `main`. Create your own branch: `git checkout -b <your-name>-<task>`
2. Commit small, clear changes, then open a **Pull Request** to `main`.
3. **Never commit AWS keys, passwords or `.env` files.**
4. Only use the shared project AWS account, never personal accounts.
5. Save screenshots of everything you set up in AWS, for the final report.

## Project milestones

1. Requirement analysis and system design
2. AWS environment setup and security configuration
3. Core automated image moderation pipeline
4. Data analytics, dashboard and system integration
