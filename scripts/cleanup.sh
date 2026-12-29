#!/usr/bin/env bash
set -euo pipefail
echo 'Cloud SQL deletion protection and bucket contents must be handled explicitly first.'
echo 'Review docs/cleanup.md. This script will run terraform destroy after confirmation.'
read -r -p 'Type DESTROY to proceed: ' confirmation
[[ "$confirmation" == DESTROY ]] || exit 1
terraform -chdir=terraform destroy