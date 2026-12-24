#!/bin/bash
# ===== modpipe: one-shot AWS setup (run in AWS CloudShell, region Mumbai) =====
export AWS_DEFAULT_REGION=ap-south-1
R=ap-south-1
ACC=$(aws sts get-caller-identity --query Account --output text)
UP=modpipe-uploads-bitm
RES=modpipe-results-bitm
ATH=modpipe-athena-output-bitm
echo "== Account $ACC, region $R =="

echo "== 1/6 S3 buckets =="
for b in $UP $RES $ATH; do
  aws s3api create-bucket --bucket $b --region $R --create-bucket-configuration LocationConstraint=$R >/dev/null && echo "created $b" || echo "!! could not create $b (name taken or already exists)"
  aws s3api put-public-access-block --bucket $b --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
done
aws s3api put-object --bucket $UP --key uploads/ >/dev/null
aws s3api put-object --bucket $RES --key results/ >/dev/null

echo "== 2/6 IAM role for Lambda =="
cat > /tmp/trust.json <<'EOF'
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}
EOF
aws iam create-role --role-name modpipe-lambda-role --assume-role-policy-document file:///tmp/trust.json >/dev/null && echo "created modpipe-lambda-role"
for p in service-role/AWSLambdaBasicExecutionRole AmazonRekognitionReadOnlyAccess AmazonS3FullAccess; do
  aws iam attach-role-policy --role-name modpipe-lambda-role --policy-arn arn:aws:iam::aws:policy/$p
done
echo "waiting 15s for the role to be ready..."; sleep 15

echo "== 3/6 Lambda function =="
mkdir -p ~/modpipe && cd ~/modpipe
curl -sL -H "Accept: application/vnd.github.raw" https://api.github.com/repos/Ph0enix22/cloud-based-automate_6b0fd069dde0268b7c4cbe02_1797916583/contents/lambda/moderation_handler.py -o moderation_handler.py
grep -q "def lambda_handler" moderation_handler.py && echo "handler downloaded" || { echo "!! handler download failed"; exit 1; }
rm -f function.zip && zip -q function.zip moderation_handler.py
aws lambda create-function --function-name modpipe-moderation-fn \
  --runtime python3.12 --handler moderation_handler.lambda_handler \
  --role arn:aws:iam::$ACC:role/modpipe-lambda-role \
  --zip-file fileb://function.zip --timeout 30 --memory-size 256 \
  --environment "Variables={RESULTS_BUCKET=$RES,UNSAFE_THRESHOLD=80}" >/dev/null && echo "created modpipe-moderation-fn" \
  || aws lambda update-function-code --function-name modpipe-moderation-fn --zip-file fileb://function.zip >/dev/null
aws lambda wait function-active-v2 --function-name modpipe-moderation-fn

echo "== 4/6 S3 -> Lambda trigger =="
aws lambda add-permission --function-name modpipe-moderation-fn --statement-id s3invoke \
  --action lambda:InvokeFunction --principal s3.amazonaws.com \
  --source-arn arn:aws:s3:::$UP --source-account $ACC >/dev/null 2>&1
FN_ARN=$(aws lambda get-function --function-name modpipe-moderation-fn --query Configuration.FunctionArn --output text)
cat > /tmp/notif.json <<EOF
{"LambdaFunctionConfigurations":[{"LambdaFunctionArn":"$FN_ARN","Events":["s3:ObjectCreated:*"],"Filter":{"Key":{"FilterRules":[{"Name":"prefix","Value":"uploads/"}]}}}]}
EOF
aws s3api put-bucket-notification-configuration --bucket $UP --notification-configuration file:///tmp/notif.json && echo "trigger set on $UP/uploads/"

echo "== 5/6 Test: upload 3 sample images =="
for i in 1 2 3; do curl -sL -o test$i.jpg "https://picsum.photos/seed/modpipe$i/640/480"; done
for i in 1 2 3; do aws s3 cp test$i.jpg s3://$UP/uploads/test$i.jpg >/dev/null && echo "uploaded test$i.jpg"; done
echo "waiting 20s for Lambda + Rekognition..."; sleep 20
aws s3 ls s3://$RES/results/
echo "--- sample result ---"; aws s3 cp s3://$RES/results/test1.json - ; echo

echo "== 6/6 Athena database + table =="
run_q () {
  QID=$(aws athena start-query-execution --query-string "$1" --result-configuration OutputLocation=s3://$ATH/ --query QueryExecutionId --output text)
  while true; do
    S=$(aws athena get-query-execution --query-execution-id $QID --query QueryExecution.Status.State --output text)
    [ "$S" = "SUCCEEDED" ] || [ "$S" = "FAILED" ] || [ "$S" = "CANCELLED" ] && break; sleep 2
  done
  echo "[$S] $(echo "$1" | head -c 60)..."
  [ "$S" = "SUCCEEDED" ] && aws athena get-query-results --query-execution-id $QID --query 'ResultSet.Rows[*].Data[*].VarCharValue' --output text | head -20
}
run_q "CREATE DATABASE IF NOT EXISTS modpipe_db"
run_q "CREATE EXTERNAL TABLE IF NOT EXISTS modpipe_db.moderation_results (image_key string, processed_at string, status string, top_label string, max_confidence double, label_count int, labels array<struct<name:string,parent:string,confidence:double>>) ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe' LOCATION 's3://$RES/results/'"
run_q "SELECT image_key, status, top_label, max_confidence FROM modpipe_db.moderation_results ORDER BY processed_at DESC"
run_q "SELECT status, COUNT(*) AS images FROM modpipe_db.moderation_results GROUP BY status"

echo "===== DONE. Pipeline: s3://$UP/uploads/ -> modpipe-moderation-fn -> Rekognition -> s3://$RES/results/ -> Athena modpipe_db ====="
