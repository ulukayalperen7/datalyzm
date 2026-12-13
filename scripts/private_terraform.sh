#!/usr/bin/env bash

private_terraform() {
  local log result=0
  log="$(mktemp "$RUNNER_TEMP/terraform-private.XXXXXXXX")"
  terraform "$@" > "$log" 2>&1 || result=$?
  if [[ "$result" != 0 ]]; then
    echo 'Terraform failed. Review a private plan using the equivalent operator scope.' >&2
    grep -Eo 'AccessDeniedException|AuthorizationPermissionMismatch|AuthorizationFailed|[a-z]+:(Get|List|Describe)[a-zA-Z]+' \
      "$log" | sort -u >&2 || true
  fi
  rm -f -- "$log"
  return "$result"
}

plan_action_counts() {
  terraform "-chdir=$1" show -json "$2" 2> /dev/null |
    jq -er '[.resource_changes[]?.change.actions | join("+")] | group_by(.) |
      map({action: .[0], count: length}) | tojson'
}
