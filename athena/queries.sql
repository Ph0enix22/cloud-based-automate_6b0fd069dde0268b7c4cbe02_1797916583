-- Amazon Athena setup and analytics queries for the moderation results
-- Source data: s3://modpipe-results-bitm/results/  (one JSON object per image)

-- 1. Database
CREATE DATABASE IF NOT EXISTS modpipe_db;

-- 2. Table over the JSON results
CREATE EXTERNAL TABLE IF NOT EXISTS modpipe_db.moderation_results (
  image_key      string,
  processed_at   string,
  status         string,
  top_label      string,
  max_confidence double,
  label_count    int,
  labels         array<struct<name:string, parent:string, confidence:double>>
)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://modpipe-results-bitm/results/';

-- 3. All results, newest first
SELECT image_key, status, top_label, max_confidence, processed_at
FROM modpipe_db.moderation_results
ORDER BY processed_at DESC;

-- 4. SAFE vs UNSAFE counts
SELECT status, COUNT(*) AS images
FROM modpipe_db.moderation_results
GROUP BY status;

-- 5. Most frequent moderation labels
SELECT l.name AS label, COUNT(*) AS occurrences, ROUND(AVG(l.confidence), 2) AS avg_confidence
FROM modpipe_db.moderation_results
CROSS JOIN UNNEST(labels) AS t(l)
GROUP BY l.name
ORDER BY occurrences DESC;

-- 6. Average confidence of flagged images
SELECT ROUND(AVG(max_confidence), 2) AS avg_unsafe_confidence
FROM modpipe_db.moderation_results
WHERE status = 'UNSAFE';

-- 7. Images processed per day
SELECT substr(processed_at, 1, 10) AS day, COUNT(*) AS images
FROM modpipe_db.moderation_results
GROUP BY substr(processed_at, 1, 10)
ORDER BY day;
