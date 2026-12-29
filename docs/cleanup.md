# Cleanup

Back up data and confirm the project, region and Terraform workspace before destructive operations. The bucket has `force_destroy=false`; explicitly delete objects only after verifying that all can be discarded. Cloud SQL deletion protection is enabled: set `deletion_protection = false` in Terraform, apply the change, then run `terraform destroy`. Destroying the SQL instance permanently deletes its database. Budget deletion does not unlink billing or remove independently created resources. Delete Artifact Registry images and manually created OAuth clients, DB users, secret versions and any bootstrap resources as needed. Check Billing Reports for remaining charges. Never run cleanup against a shared project without approval.

```bash
terraform -chdir=terraform plan -destroy
bash scripts/cleanup.sh
```