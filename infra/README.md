# Sahayak — AWS Deployment

## Architecture

```
Browser → CloudFront → S3 (React/Vite build)
                ↓
              HTTPS
                ↓
      AWS App Runner (FastAPI + LangGraph)
                ↓
      Amazon Bedrock (Claude 3 Haiku)
```

## One-command deploy

### Prerequisites

| Tool | Install |
|------|---------|
| Docker Desktop | https://www.docker.com/products/docker-desktop — must be running |
| AWS CLI v2 | https://aws.amazon.com/cli/ |
| Node 20+ | https://nodejs.org |

### Run it

```powershell
# From repo root, with your terminal in the project directory:
.\infra\deploy.ps1
```

The script is fully idempotent — running it again updates everything.

### What it creates in AWS

| Resource | Name | Cost model |
|----------|------|------------|
| ECR repository | `sahayak-backend` | ~$0.10/GB/month |
| IAM role (ECR access) | `AppRunnerECRAccessRole` | Free |
| IAM role (instance) | `SahayakAppRunnerInstanceRole` | Free |
| App Runner service | `sahayak-backend` | ~$0.064/vCPU-hr (on-demand) |
| S3 bucket | `sahayak-frontend-<account-id>` | ~$0.023/GB |
| CloudFront distribution | Comment: `Sahayak Frontend` | ~$0.0085/10K requests |

### Environment variables injected into App Runner

| Variable | Source |
|----------|--------|
| `BEDROCK_MODEL_ID` | `.env` |
| `AWS_DEFAULT_REGION` | `.env` |
| `DYNAMO_TABLE_NAME` | `.env` |
| `OPENSEARCH_ENDPOINT` | `.env` |
| `CORS_ORIGINS` | Set to CloudFront HTTPS URL by the script |

**AWS credentials are NOT passed** — the App Runner instance role (`SahayakAppRunnerInstanceRole`) grants Bedrock + DynamoDB + Textract access directly.

### Updating after code changes

```powershell
# Re-run the same script — it detects existing resources and updates in-place
.\infra\deploy.ps1
```

### Teardown (to avoid charges)

```powershell
# Delete App Runner service
aws apprunner delete-service --service-arn <arn> --region ap-south-1

# Empty and delete S3 bucket
aws s3 rm s3://sahayak-frontend-<account-id> --recursive
aws s3api delete-bucket --bucket sahayak-frontend-<account-id>

# Disable CloudFront distribution (must disable before delete)
aws cloudfront get-distribution-config --id <id>   # grab ETag
aws cloudfront update-distribution --id <id> --if-match <ETag> --distribution-config <config-with-enabled-false>
aws cloudfront delete-distribution --id <id> --if-match <new-ETag>

# Delete ECR images and repo
aws ecr delete-repository --repository-name sahayak-backend --force --region ap-south-1
```
