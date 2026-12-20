#!/usr/bin/env bash
# Deploy RailPulse to AWS from AWS CloudShell (no access keys needed: CloudShell uses your console login).
#
# Usage, after uploading the project zip to CloudShell's home folder:
#   bash cloudshell_deploy.sh setup     # unzip, Python 3.12, test environment
#   bash cloudshell_deploy.sh test      # run the backend tests
#   bash cloudshell_deploy.sh db        # create the Postgres database on Amazon RDS (5-10 min) and its tables
#   bash cloudshell_deploy.sh site      # create the Amplify app (gives the website address)
#   bash cloudshell_deploy.sh api       # sam build + sam deploy (Lambda, API Gateway, SNS, EventBridge Scheduler)
#   bash cloudshell_deploy.sh web       # build the frontend with the live API address and publish it on Amplify
#   bash cloudshell_deploy.sh check     # smoke test
#   bash cloudshell_deploy.sh all       # everything above, in order
#
# Secrets (database password, login-token secret) are generated here and kept in ~/.railpulse/secrets.env
# (readable only by you). They are never printed.
set -euo pipefail

REGION="${AWS_REGION:-ap-south-1}"
export AWS_REGION="$REGION" AWS_DEFAULT_REGION="$REGION"
STACK="railpulse"
DB_ID="railpulse-db"
ZIP="${ZIP:-$HOME/RailPulse-FogMode-complete.zip}"
WORK="/tmp/railpulse"                 # big, temporary files (home is limited to 1 GB)
APP="$WORK/RailPulse-FogMode"
STATE="$HOME/.railpulse"              # small files that must survive a CloudShell restart
SECRETS="$STATE/secrets.env"
VENV="$WORK/venv"

mkdir -p "$STATE" && chmod 700 "$STATE"
touch "$SECRETS" && chmod 600 "$SECRETS"
# shellcheck disable=SC1090
source "$SECRETS"

say() { printf '\n== %s\n' "$*"; }
save() { # save KEY VALUE into the secrets/state file
  grep -v "^$1=" "$SECRETS" > "$SECRETS.tmp" || true
  printf '%s=%q\n' "$1" "$2" >> "$SECRETS.tmp"
  mv "$SECRETS.tmp" "$SECRETS" && chmod 600 "$SECRETS"
  eval "$1=\"\$2\""
}

setup() {
  say "Unpacking $ZIP"
  [ -f "$ZIP" ] || { echo "Upload RailPulse-FogMode-complete.zip first (Actions > Upload file)."; exit 1; }
  rm -rf "$APP" && mkdir -p "$WORK" && unzip -q -o "$ZIP" -d "$WORK"
  say "Python 3.12"
  command -v python3.12 >/dev/null || sudo dnf install -y -q python3.12 python3.12-pip
  python3.12 --version
  [ -d "$VENV" ] || python3.12 -m venv "$VENV"
  "$VENV/bin/pip" install -q --no-cache-dir -r "$APP/backend/requirements-dev.txt"
  say "Tools"; sam --version; node --version; aws --version
  [ -n "${JWT_SECRET:-}" ] || save JWT_SECRET "$(openssl rand -hex 32)"
  [ -n "${DB_PASSWORD:-}" ] || save DB_PASSWORD "$(openssl rand -hex 24)"
  echo "Secrets ready in $SECRETS (not shown)."
}

run_tests() {
  say "Backend tests"
  (cd "$APP/backend" && env -u DATABASE_URL "$VENV/bin/python" -m pytest -q -p no:cacheprovider)
}

db() {
  if ! aws rds describe-db-instances --db-instance-identifier "$DB_ID" >/dev/null 2>&1; then
    say "Creating Amazon RDS PostgreSQL ($DB_ID)"
    VPC=$(aws ec2 describe-vpcs --filters Name=isDefault,Values=true --query 'Vpcs[0].VpcId' --output text)
    SG=$(aws ec2 describe-security-groups --filters Name=group-name,Values=railpulse-db Name=vpc-id,Values="$VPC" \
         --query 'SecurityGroups[0].GroupId' --output text)
    if [ "$SG" = "None" ]; then
      SG=$(aws ec2 create-security-group --group-name railpulse-db --vpc-id "$VPC" \
           --description "RailPulse Postgres (Lambda runs outside a VPC)" --query GroupId --output text)
      aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 5432 --cidr 0.0.0.0/0 >/dev/null
    fi
    aws rds create-db-instance --db-instance-identifier "$DB_ID" --engine postgres \
      --db-instance-class db.t4g.micro --allocated-storage 20 --storage-type gp3 \
      --master-username railpulse --master-user-password "$DB_PASSWORD" --db-name railpulse \
      --publicly-accessible --vpc-security-group-ids "$SG" --backup-retention-period 0 \
      --no-multi-az --no-deletion-protection --query 'DBInstance.DBInstanceStatus' --output text
  fi
  say "Waiting for the database to be ready (usually 5-10 minutes)"
  aws rds wait db-instance-available --db-instance-identifier "$DB_ID"
  EP=$(aws rds describe-db-instances --db-instance-identifier "$DB_ID" --query 'DBInstances[0].Endpoint.Address' --output text)
  save DATABASE_URL "postgresql://railpulse:${DB_PASSWORD}@${EP}:5432/railpulse"
  echo "Database endpoint: $EP"
  say "Creating tables and demo data"
  (cd "$APP/backend" && DATABASE_URL="$DATABASE_URL" "$VENV/bin/python" -m scripts.init_db)
}

site() {
  if [ -z "${AMPLIFY_APP_ID:-}" ]; then
    say "Creating the Amplify app"
    RULES='[{"source":"</^[^.]+$|\\.(?!(css|gif|ico|jpg|jpeg|js|png|txt|svg|webp|woff|woff2|ttf|map|json)$)([^.]+$)/>","target":"/index.html","status":"200"}]'
    ID=$(aws amplify create-app --name railpulse --platform WEB --custom-rules "$RULES" --query 'app.appId' --output text)
    aws amplify create-branch --app-id "$ID" --branch-name main --stage PRODUCTION >/dev/null
    save AMPLIFY_APP_ID "$ID"
  fi
  save SITE_URL "https://main.${AMPLIFY_APP_ID}.amplifyapp.com"
  echo "Website address: $SITE_URL"
}

api() {
  [ -n "${DATABASE_URL:-}" ] || { echo "Run the db step first."; exit 1; }
  [ -n "${SITE_URL:-}" ] || { echo "Run the site step first."; exit 1; }
  say "sam build"
  (cd "$APP/aws" && PATH="$VENV/bin:$PATH" sam build)
  say "sam deploy"
  (cd "$APP/aws" && sam deploy --stack-name "$STACK" --region "$REGION" --resolve-s3 \
     --capabilities CAPABILITY_IAM --no-confirm-changeset --no-fail-on-empty-changeset \
     --parameter-overrides "DatabaseUrl=$DATABASE_URL" "JwtSecret=$JWT_SECRET" "CorsOrigins=$SITE_URL")
  save API_URL "$(aws cloudformation describe-stacks --stack-name "$STACK" \
     --query "Stacks[0].Outputs[?OutputKey=='ApiUrl'].OutputValue" --output text)"
  echo "API address: $API_URL"
}

web() {
  [ -n "${API_URL:-}" ] || { echo "Run the api step first."; exit 1; }
  say "Building the website (VITE_API_BASE=$API_URL)"
  (cd "$APP/frontend" && npm ci --no-audit --no-fund --cache "$WORK/npm" && VITE_API_BASE="$API_URL" npm run build)
  rm -f "$WORK/site.zip" && (cd "$APP/frontend/dist" && zip -qr "$WORK/site.zip" .)
  say "Publishing on Amplify"
  read -r JOB URL < <(aws amplify create-deployment --app-id "$AMPLIFY_APP_ID" --branch-name main \
     --query '[jobId,zipUploadUrl]' --output text)
  curl -sS --fail -X PUT -H "Content-Type: application/zip" --upload-file "$WORK/site.zip" "$URL" >/dev/null
  aws amplify start-deployment --app-id "$AMPLIFY_APP_ID" --branch-name main --job-id "$JOB" >/dev/null
  for _ in $(seq 60); do
    S=$(aws amplify get-job --app-id "$AMPLIFY_APP_ID" --branch-name main --job-id "$JOB" --query 'job.summary.status' --output text)
    case "$S" in SUCCEED) break ;; FAILED|CANCELLED) echo "Amplify job $S"; exit 1 ;; esac
    sleep 5
  done
  echo "Website: $SITE_URL ($S)"
}

check() {
  say "Smoke test"
  echo -n "API health: "; curl -sS --fail "$API_URL/api/health"; echo
  echo -n "Notify driver: "; curl -sS --fail "$API_URL/api/notify/status"; echo
  echo -n "Website: "; curl -sS -o /dev/null -w '%{http_code}\n' "$SITE_URL"
  echo -n "Website deep link /fog/judge: "; curl -sS -o /dev/null -w '%{http_code}\n' "$SITE_URL/fog/judge"
  echo -n "CORS from the website: "
  curl -sS -o /dev/null -D - -H "Origin: $SITE_URL" "$API_URL/api/health" | grep -i '^access-control-allow-origin' || echo "missing"
  echo -n "Monitor schedule: "
  aws scheduler list-schedules --query "Schedules[?contains(Name, '$STACK') || contains(Name, 'EveryMinute')].[Name,State]" --output text
  echo; echo "Website: $SITE_URL"; echo "API:     $API_URL"
}

case "${1:-}" in
  setup) setup ;;
  test) run_tests ;;
  db) db ;;
  site) site ;;
  api) api ;;
  web) web ;;
  check) check ;;
  all) setup; run_tests; db; site; api; web; check ;;
  *) sed -n '2,15p' "$0"; exit 1 ;;
esac
