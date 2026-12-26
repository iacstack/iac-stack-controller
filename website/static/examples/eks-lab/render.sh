#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 4 ]]; then
  printf 'Usage: bash render.sh AWS_REGION ACCOUNT VPC BUCKET\n' >&2
  exit 2
fi
region=$1 account=$2 vpc=$3 bucket=$4
if [[ ! "$region" =~ ^[a-z]{2}-[a-z]+-[1-9][0-9]*$ || "$region" == cn-* ]]; then
  printf 'Expected an AWS commercial-region name (for example, eu-west-1).\n' >&2
  exit 2
fi
if [[ ! "$account" =~ ^[0-9]{12}$ || ! "$vpc" =~ ^vpc-([a-f0-9]{8}|[a-f0-9]{17})$ ||
      ! "$bucket" =~ ^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$ ]]; then
  printf 'Expected a 12-digit AWS account, a VPC ID and an S3 bucket name.\n' >&2
  exit 2
fi

suffix=$region
if [[ "$region" == us-east-1 ]]; then suffix=use1; fi

cd "$(dirname "${BASH_SOURCE[0]}")"
mkdir -p rendered
cp -R scripts reports policies terraform workflows rendered/
for file in *.yaml *-permissions.json workflows/*.yaml workflows/steps/*.yaml; do
  sed -e "s/value: LAB_ACCOUNT_ID$/value: \"$account\"/" -e "s/LAB_ACCOUNT_ID/$account/g" -e "s/LAB_STATE_BUCKET/$bucket/g" \
      -e "s/LAB_VPC_ID/$vpc/g" -e "s/LAB_REGION/$region/g" \
      -e "s/LAB_BUCKET_SUFFIX/$suffix/g" "$file" > "rendered/$file"
done
printf '%s\n' "$suffix" > rendered/s3-suffix
