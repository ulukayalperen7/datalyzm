#!/usr/bin/env bash
set -euo pipefail
umask 077

root="${1:?Provide Terraform root}"
stack="${2:?Provide stack}"
mode="${3:?Provide read-only, prepare, or apply mode}"
case "$stack:$mode" in azure:read-only|aws:read-only|azure:prepare|aws:prepare|azure:apply|aws:apply) ;; *) exit 2 ;; esac

if [[ "$mode" == read-only ]]; then
  work="$(mktemp -d "$RUNNER_TEMP/datalyzm-plan.XXXXXXXX")"
  trap 'rm -rf -- "$work"' EXIT
else
  work="${4:?Provide the private plan directory}/$stack"
  if [[ "$mode" == prepare ]]; then mkdir "$work"; fi
fi
tf() { terraform "-chdir=$root" "$@"; }
quiet() {
  if ! "$@" > "$work/terraform.log" 2>&1; then
    echo 'Terraform failed. Inspect the guarded operation locally with the equivalent scoped identity.' >&2
    grep -Eo 'AccessDeniedException|AuthorizationPermissionMismatch|AuthorizationFailed|ResourceNotFoundException|[a-z]+:(Get|List|Describe)[a-zA-Z]+' \
      "$work/terraform.log" | sort -u >&2 || true
    return 1
  fi
}

if [[ "$mode" == apply ]]; then
  if [[ -s "$work/validated.sha256" ]]; then
    sha256sum --check --status "$work/validated.sha256"
    quiet tf apply -input=false -no-color -lock-timeout=2m "$work/plan"
    printf '%s: applied the validated saved plan.\n' "$stack" | tee -a "$GITHUB_STEP_SUMMARY"
  fi
  exit 0
fi

quiet tf init -input=false -lockfile=readonly -no-color \
  -backend-config="storage_account_name=$STATE_ACCOUNT" \
  -backend-config="container_name=tfstate-$stack" -backend-config=key=demo.tfstate
lock=(-lock-timeout=2m)
if [[ "$mode" == read-only ]]; then lock=(-lock=false); fi

quiet tf plan -input=false -no-color "${lock[@]}" -out="$work/plan"
checksum="$(sha256sum -- "$work/plan")"
flags=()
if [[ "$stack" == aws ]]; then
  flags=(--api-hash "$(openssl dgst -sha256 -binary "$root/../../build/api.zip" | base64 -w 0)"
         --analyzer-hash "$(openssl dgst -sha256 -binary "$root/../../build/analyzer.zip" | base64 -w 0)")
fi
updates="$(tf show -json "$work/plan" 2> "$work/show.log" | python3 -m scripts.check_ongoing_plan "$stack" "${flags[@]}")"
[[ "$updates" =~ ^[0-9]+$ ]]
printf '%s: 0 additions, %s approved in-place updates, 0 deletions or replacements.\n' "$stack" "$updates" | tee -a "$GITHUB_STEP_SUMMARY"

if [[ "$mode" == prepare && "$updates" != 0 ]]; then
  printf '%s\n' "$checksum" > "$work/validated.sha256"
fi
