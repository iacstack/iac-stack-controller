set -eu
printf '%s' false > /tmp/external
if [ "$VPC_ID" = none ]; then
  printf '%s' '{"external_flow_logs":[]}' > /tmp/flow-logs.json
  exit 0
fi
aws ec2 describe-flow-logs --region "$LAB_AWS_REGION" --filter "Name=resource-id,Values=$VPC_ID" \
  --query '{external_flow_logs:FlowLogs[].FlowLogId}' --output json > /tmp/flow-logs.json
if grep -q 'fl-' /tmp/flow-logs.json; then
  printf '%s' true > /tmp/external
fi
cat /tmp/flow-logs.json
