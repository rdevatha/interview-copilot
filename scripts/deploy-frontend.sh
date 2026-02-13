#!/usr/bin/env bash
set -euo pipefail

# ─── Interview Pilot — Frontend Deploy Script ───────────────────────────────
# Usage: ./scripts/deploy-frontend.sh [env_name]
#
# 1. Builds the Vite frontend
# 2. Syncs dist/ to the S3 frontend bucket
# 3. Invalidates the CloudFront cache
# ─────────────────────────────────────────────────────────────────────────────

ENV_NAME="${1:-dev}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
WEB_DIR="$PROJECT_ROOT/web"

echo "╔══════════════════════════════════════════╗"
echo "║  Interview Pilot — Frontend Deploy       ║"
echo "║  Environment: $ENV_NAME                        ║"
echo "╚══════════════════════════════════════════╝"

# ─── Step 1: Get stack outputs ───────────────────────────────────────────────
STACK_NAME="InterviewPilot-${ENV_NAME}"

echo ""
echo "→ Fetching CloudFormation outputs from $STACK_NAME..."

FRONTEND_BUCKET=$(aws cloudformation describe-stacks \
  --stack-name "$STACK_NAME" \
  --query "Stacks[0].Outputs[?OutputKey=='FrontendBucketName'].OutputValue" \
  --output text 2>/dev/null)

CF_DIST_ID=$(aws cloudformation describe-stacks \
  --stack-name "$STACK_NAME" \
  --query "Stacks[0].Outputs[?OutputKey=='CloudFrontDistributionId'].OutputValue" \
  --output text 2>/dev/null)

if [ -z "$FRONTEND_BUCKET" ] || [ "$FRONTEND_BUCKET" = "None" ]; then
  echo "✗ Could not find FrontendBucketName output. Deploy CDK first:"
  echo "  cd infra && cdk deploy -c env=$ENV_NAME"
  exit 1
fi

if [ -z "$CF_DIST_ID" ] || [ "$CF_DIST_ID" = "None" ]; then
  echo "✗ Could not find CloudFrontDistributionId output. Deploy CDK first."
  exit 1
fi

echo "  Frontend bucket: $FRONTEND_BUCKET"
echo "  CloudFront dist: $CF_DIST_ID"

# ─── Step 2: Build frontend ─────────────────────────────────────────────────
echo ""
echo "→ Building frontend..."
cd "$WEB_DIR"
npm run build

echo "  ✓ Build complete ($(du -sh dist | cut -f1))"

# ─── Step 3: Sync to S3 ─────────────────────────────────────────────────────
echo ""
echo "→ Syncing to s3://$FRONTEND_BUCKET..."
aws s3 sync dist/ "s3://$FRONTEND_BUCKET" \
  --delete \
  --cache-control "public, max-age=31536000, immutable" \
  --exclude "index.html" \
  --exclude "*.html"

# HTML files should not be cached long-term (SPA routing)
aws s3 sync dist/ "s3://$FRONTEND_BUCKET" \
  --cache-control "no-cache, no-store, must-revalidate" \
  --exclude "*" \
  --include "*.html"

echo "  ✓ S3 sync complete"

# ─── Step 4: Invalidate CloudFront ───────────────────────────────────────────
echo ""
echo "→ Invalidating CloudFront cache..."
INVALIDATION_ID=$(aws cloudfront create-invalidation \
  --distribution-id "$CF_DIST_ID" \
  --paths "/*" \
  --query "Invalidation.Id" \
  --output text)

echo "  ✓ Invalidation created: $INVALIDATION_ID"

# ─── Done ────────────────────────────────────────────────────────────────────
CF_DOMAIN=$(aws cloudformation describe-stacks \
  --stack-name "$STACK_NAME" \
  --query "Stacks[0].Outputs[?OutputKey=='CloudFrontUrl'].OutputValue" \
  --output text 2>/dev/null)

echo ""
echo "╔══════════════════════════════════════════╗"
echo "║  ✓ Frontend deployed successfully!       ║"
echo "╚══════════════════════════════════════════╝"
echo ""
echo "  URL: $CF_DOMAIN"
echo ""
echo "  Note: CloudFront invalidation may take 1-2 minutes to propagate."
