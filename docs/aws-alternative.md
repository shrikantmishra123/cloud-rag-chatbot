# Optional AWS architecture

This is an alternative, not a second implementation. The GCP project does not deploy AWS resources.

```mermaid
flowchart LR
  U[User] --> A[API Gateway] --> L[Lambda]
  L --> S[S3 private bucket]
  L --> R[RDS PostgreSQL + pgvector]
  L --> B[Amazon Bedrock]
  L --> M[CloudWatch]
  C[AWS Budgets] --> O[Billing alerts]
```

Map Cloud Storage to S3, Cloud SQL to RDS PostgreSQL, Vertex AI to Bedrock, Cloud Run to Lambda and API Gateway, Cloud Monitoring to CloudWatch, IAM to AWS IAM, and Cloud Billing Budgets to AWS Budgets. Use Cognito or an OIDC provider for user identity separately from AWS IAM roles. Lambda needs private VPC connectivity to RDS and either NAT or suitable VPC endpoints for AWS APIs; consider RDS Proxy for connection management. Lambda timeouts and packaging differ from long-running Cloud Run HTTP containers; use SQS/Step Functions for ingestion. Bedrock model access, embedding dimensions and pricing vary by model and region; migrate vectors when changing embeddings. AWS costs and budget alerts have their own pricing and limitations.