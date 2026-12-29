# Cost and monitoring

The Terraform budget defaults to $20 USD/month with 50%, 80% and 100% actual-spend thresholds. Confirm the billing account is linked and billing administrators receive notifications. Budgets alert; they do not stop spending. Cloud SQL, storage, network egress, logs, Vertex and other services can incur charges even when nobody chats. Prices vary by region and change. Consult the current GCP pricing pages; $20 is an alert example, not a deployment cost estimate.

The UI shows approximate reserved tokens and model-reported generation tokens, not real billing or a reliable cost estimate. Model-reported generation tokens are stored separately and do not include embedding usage. The backend logs model-reported token counts and latency as structured events, without document text. Check actual costs in Billing Reports or export detailed billing data to BigQuery. The API reserves an estimate before calls, counts requests in PostgreSQL across instances, limits upload size and output tokens, and Terraform caps Cloud Run instances. These are not a monetary cap; tokenizer differences, hidden tokens and API retries can make actual usage higher. Set Vertex quotas and review Cloud SQL pricing before deployment.

The Terraform dashboard shows Cloud Run request rate and SQL CPU. Alert policies cover ingestion and database connection failures, sustained Cloud Run 5xx volume, p95 request latency, and request volume. The 5xx policy measures volume rather than an error percentage. Supply `notification_channels` with Monitoring channel resource names or the policies create incidents without sending notifications. Tune thresholds to observed baselines and add charts for instance count, SQL connection count and CPU, Vertex requests, and log-based metrics for `chat_complete` latency and token fields. Cloud Logging query examples:

```text
resource.type="cloud_run_revision" jsonPayload.event="ingestion_failed"
resource.type="cloud_run_revision" jsonPayload.event="chat_complete"
```

Structured logs must not include source passages, secrets, tokens or user questions. Set retention and access controls appropriate for your organization.