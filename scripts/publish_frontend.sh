#!/usr/bin/env bash
set -euo pipefail

account="${1:?Provide the Azure storage account name}"
dist="${2:-frontend/dist}"
bucket='$web'

az storage blob upload-batch -s "$dist" -d "$bucket" --pattern 'assets/*' \
  --account-name "$account" --auth-mode login --overwrite true \
  --content-cache-control 'public, max-age=31536000, immutable' --no-progress --output none

for file in retail.csv redirect.html index.html; do
  media_type='text/html; charset=utf-8'
  if [[ "$file" == *.csv ]]; then
    media_type='text/csv; charset=utf-8'
  fi
  az storage blob upload --container-name "$bucket" --name "$file" --file "$dist/$file" \
    --account-name "$account" --auth-mode login --overwrite true \
    --content-type "$media_type" --content-cache-control 'no-cache' --no-progress --output none
done
