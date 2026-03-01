<#
.SYNOPSIS
    Deploys Sahayak to AWS: backend → App Runner, frontend → S3 + CloudFront.

.DESCRIPTION
    Run once from the repo root:
        .\infra\deploy.ps1

    What it does
    ────────────
    1.  Builds a Docker image and pushes it to Amazon ECR
    2.  Creates IAM roles (ECR-access + Bedrock/DynamoDB instance role)
    3.  Deploys the image as an AWS App Runner service (HTTPS auto-managed)
    4.  Builds the Vite frontend pointing at the App Runner URL
    5.  Uploads the build to S3 + creates a CloudFront distribution
    6.  Updates App Runner CORS_ORIGINS with the final CloudFront domain

.NOTES
    Prerequisites (must be in PATH before running):
        • Docker Desktop (running, with linux/amd64 build capability)
        • AWS CLI v2  — https://aws.amazon.com/cli/
        • Node 20+    — https://nodejs.org
    The AWS CLI must already be configured (aws configure) or the
    credentials in your .env file must be exported first.
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Refresh PATH so newly-installed tools (AWS CLI, Docker) are found
$env:PATH = [System.Environment]::GetEnvironmentVariable("PATH","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("PATH","User")

# ── Helpers ───────────────────────────────────────────────────────────
function Write-Step ([string]$msg) {
    Write-Host "`n==> $msg" -ForegroundColor Cyan
}
function Write-Ok ([string]$msg) {
    Write-Host "    OK  $msg" -ForegroundColor Green
}
function Write-Info ([string]$msg) {
    Write-Host "    ..  $msg" -ForegroundColor Gray
}
function Invoke-CliRaw ([string[]]$args_) {
    # Temporarily suspend Stop so stderr from aws doesn't auto-throw
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    $out  = & aws @args_ "--no-cli-pager" 2>&1
    $ec   = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($ec -ne 0) {
        $msg = ($out | ForEach-Object { "$_" }) -join "`n"
        throw "AWS CLI error (exit $ec): $msg"
    }
    # Filter out PS ErrorRecord objects, return plain text
    return (($out | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] }) -join "`n")
}
function Invoke-Cli ([string[]]$args_) {
    $out = Invoke-CliRaw $args_
    return ($out | ConvertFrom-Json)
}

# ── 0. Prereq checks ──────────────────────────────────────────────────
Write-Step "Checking prerequisites"
foreach ($cmd in @("docker","aws","node","npm")) {
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) {
        throw "Required command not found: $cmd - see script header."
    }
}
Write-Ok "docker / aws / node / npm all present"

# Load .env from repo root so the script can read local defaults
$envFile = Join-Path (Join-Path $PSScriptRoot "..") ".env"
if (Test-Path $envFile) {
    Get-Content $envFile | Where-Object { $_ -match "^\s*[^#]" } | ForEach-Object {
        $parts = $_ -split "=", 2
        if ($parts.Length -eq 2) {
            [System.Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
        }
    }
    Write-Ok ".env loaded"
}

# ── 1. Config ─────────────────────────────────────────────────────────
Write-Step "Reading configuration"

$REGION          = $env:AWS_DEFAULT_REGION
if (-not $REGION) { $REGION = "ap-south-1" }

$BEDROCK_MODEL   = $env:BEDROCK_MODEL_ID
if (-not $BEDROCK_MODEL) { $BEDROCK_MODEL = "anthropic.claude-3-haiku-20240307-v1:0" }

$DYNAMO_TABLE    = if ($env:DYNAMO_TABLE_NAME) { $env:DYNAMO_TABLE_NAME } else { "sahayak-sessions" }
$OPENSEARCH_EP   = if ($env:OPENSEARCH_ENDPOINT) { $env:OPENSEARCH_ENDPOINT } else { "" }
$OPENSEARCH_IDX  = if ($env:OPENSEARCH_INDEX) { $env:OPENSEARCH_INDEX } else { "sahayak-schemes" }

# Derive account id
$ACCOUNT_ID = (Invoke-Cli @("sts","get-caller-identity","--region",$REGION)).Account
Write-Ok "Account: $ACCOUNT_ID  |  Region: $REGION"

$ECR_REPO        = "sahayak-backend"
$APP_RUNNER_SVC  = "sahayak-backend"
$ECR_URI         = "$ACCOUNT_ID.dkr.ecr.$REGION.amazonaws.com"
$IMAGE_URI       = "$ECR_URI/${ECR_REPO}:latest"
$S3_BUCKET       = "sahayak-frontend-$ACCOUNT_ID"
$CF_COMMENT      = "Sahayak Frontend"

# ── 2. ECR repository ─────────────────────────────────────────────────
Write-Step "Ensuring ECR repository exists"
try {
    Invoke-Cli @("ecr","describe-repositories","--repository-names",$ECR_REPO,"--region",$REGION) | Out-Null
    Write-Ok "ECR repo already exists"
} catch {
    Invoke-Cli @("ecr","create-repository","--repository-name",$ECR_REPO,"--region",$REGION) | Out-Null
    Write-Ok "ECR repo created: $ECR_REPO"
}

# ── 3. Docker build & push ────────────────────────────────────────────
Write-Step "Docker: login → build (linux/amd64) → push"

$loginPwd = Invoke-CliRaw @("ecr","get-login-password","--region",$REGION)
echo $loginPwd | docker login --username AWS --password-stdin $ECR_URI
if ($LASTEXITCODE -ne 0) { throw "Docker ECR login failed" }

$repoRoot = Join-Path $PSScriptRoot ".."
& docker buildx build --platform linux/amd64 -t "${ECR_REPO}:latest" $repoRoot
if ($LASTEXITCODE -ne 0) { throw "Docker build failed" }

& docker tag "${ECR_REPO}:latest" $IMAGE_URI
& docker push $IMAGE_URI
if ($LASTEXITCODE -ne 0) { throw "Docker push failed" }
Write-Ok "Image pushed: $IMAGE_URI"

# ── 4. IAM — ECR access role for App Runner ───────────────────────────
Write-Step "IAM: App Runner ECR access role"

$ECR_ROLE_NAME = "AppRunnerECRAccessRole"
$ECR_TRUST_OBJ = @{
    Version   = "2012-10-17"
    Statement = @(@{
        Effect    = "Allow"
        Principal = @{ Service = "build.apprunner.amazonaws.com" }
        Action    = "sts:AssumeRole"
    })
}
$ECR_TRUST_FILE = "$env:TEMP\ecr_trust.json"
$ECR_TRUST_OBJ | ConvertTo-Json -Depth 5 -Compress | Set-Content $ECR_TRUST_FILE -Encoding ASCII

try {
    $ECR_ROLE_ARN = (Invoke-Cli @("iam","get-role","--role-name",$ECR_ROLE_NAME)).Role.Arn
    Write-Ok "ECR access role already exists"
} catch {
    $ECR_ROLE_ARN = (Invoke-Cli @("iam","create-role","--role-name",$ECR_ROLE_NAME,"--assume-role-policy-document","file://$ECR_TRUST_FILE")).Role.Arn
    Invoke-Cli @("iam","attach-role-policy","--role-name",$ECR_ROLE_NAME,"--policy-arn","arn:aws:iam::aws:policy/service-role/AWSAppRunnerServicePolicyForECRAccess") | Out-Null
    Write-Ok "ECR access role created: $ECR_ROLE_ARN"
}

# ── 5. IAM — instance role for Bedrock / DynamoDB / Textract ─────────
Write-Step "IAM: App Runner instance role (Bedrock + DynamoDB + Textract)"

$INST_ROLE_NAME = "SahayakAppRunnerInstanceRole"
$INST_TRUST_OBJ = @{
    Version   = "2012-10-17"
    Statement = @(@{
        Effect    = "Allow"
        Principal = @{ Service = "tasks.apprunner.amazonaws.com" }
        Action    = "sts:AssumeRole"
    })
}
$INST_TRUST_FILE = "$env:TEMP\inst_trust.json"
$INST_TRUST_OBJ | ConvertTo-Json -Depth 5 -Compress | Set-Content $INST_TRUST_FILE -Encoding ASCII

$INST_POLICY_NAME   = "SahayakInstancePolicy"
$INST_POLICY_FILE   = Join-Path $PSScriptRoot "sahayak-instance-policy.json"

try {
    $INST_ROLE_ARN = (Invoke-Cli @("iam","get-role","--role-name",$INST_ROLE_NAME)).Role.Arn
    Write-Ok "Instance role already exists"
} catch {
    $INST_ROLE_ARN = (Invoke-Cli @("iam","create-role","--role-name",$INST_ROLE_NAME,"--assume-role-policy-document","file://$INST_TRUST_FILE")).Role.Arn
    Write-Ok "Instance role created: $INST_ROLE_ARN"
}

# Upsert inline policy (idempotent)
Invoke-Cli @("iam","put-role-policy","--role-name",$INST_ROLE_NAME,"--policy-name",$INST_POLICY_NAME,"--policy-document","file://$INST_POLICY_FILE") | Out-Null
Write-Ok "Instance policy applied"

# ── 6. App Runner service ─────────────────────────────────────────────
Write-Step "App Runner: deploy backend service"

# Build runtime environment variables hashtable
$runtimeEnv = @{
    BEDROCK_MODEL_ID    = $BEDROCK_MODEL
    AWS_DEFAULT_REGION  = $REGION
    DYNAMO_TABLE_NAME   = $DYNAMO_TABLE
    OPENSEARCH_ENDPOINT = $OPENSEARCH_EP
    OPENSEARCH_INDEX    = $OPENSEARCH_IDX
    CORS_ORIGINS        = "*"   # patched to CloudFront URL later
}

# Source config object — written to a temp file for reliable JSON passing
$sourceConfigObj = @{
    ImageRepository = @{
        ImageIdentifier     = $IMAGE_URI
        ImageRepositoryType = "ECR"
        ImageConfiguration  = @{
            Port                        = "8000"
            RuntimeEnvironmentVariables = $runtimeEnv
        }
    }
    AuthenticationConfiguration = @{
        AccessRoleArn = $ECR_ROLE_ARN
    }
    AutoDeploymentsEnabled = $false
}
$srcFile  = "$env:TEMP\sahayak_src_cfg.json"
$sourceConfigObj | ConvertTo-Json -Depth 10 -Compress | Set-Content $srcFile -Encoding ASCII

$instanceConfigObj = @{
    Cpu             = "1 vCPU"
    Memory          = "2 GB"
    InstanceRoleArn = $INST_ROLE_ARN
}
$instFile = "$env:TEMP\sahayak_inst_cfg.json"
$instanceConfigObj | ConvertTo-Json -Compress | Set-Content $instFile -Encoding ASCII

# Check if service already exists
$existingSvc = $null
$svcStatus   = $null
try {
    $svcs = Invoke-Cli @("apprunner","list-services","--region",$REGION)
    $existingSvc = $svcs.ServiceSummaryList | Where-Object { $_.ServiceName -eq $APP_RUNNER_SVC }
} catch { }

if ($existingSvc) {
    $SVC_ARN = $existingSvc.ServiceArn
    $curSvc  = (Invoke-Cli @("apprunner","describe-service","--service-arn",$SVC_ARN,"--region",$REGION)).Service
    if ($curSvc.Status -eq "RUNNING") {
        Write-Ok "Service already RUNNING - skipping re-deploy"
        $svcStatus = $curSvc
    } else {
        Write-Info "Updating existing service ($SVC_ARN)"
        Invoke-Cli @("apprunner","update-service","--service-arn",$SVC_ARN,"--source-configuration","file://$srcFile","--instance-configuration","file://$instFile","--region",$REGION) | Out-Null
        Write-Ok "Update triggered"
    $svcStatus = $null  # will be populated in the wait loop below
    }
} else {
    Write-Info "Creating new App Runner service"
    $created = Invoke-Cli @("apprunner","create-service","--service-name",$APP_RUNNER_SVC,"--source-configuration","file://$srcFile","--instance-configuration","file://$instFile","--region",$REGION)
    $SVC_ARN = $created.Service.ServiceArn
    Write-Ok "Service created: $SVC_ARN"
}

# Wait for service to be RUNNING (skip if already confirmed above)
if (-not $svcStatus -or $svcStatus.Status -ne "RUNNING") {
    Write-Info "Waiting for App Runner to reach RUNNING state (may take ~3 min)..."
    $maxWait = 600   # seconds
    $waited  = 0
    $delay   = 20
    do {
        Start-Sleep -Seconds $delay
        $waited += $delay
        $svcStatus = (Invoke-Cli @("apprunner","describe-service","--service-arn",$SVC_ARN,"--region",$REGION)).Service
        Write-Info "  Status: $($svcStatus.Status)  ($waited s)"
    } while ($svcStatus.Status -notin @("RUNNING","CREATE_FAILED","UPDATE_FAILED") -and $waited -lt $maxWait)
}

if ($svcStatus.Status -ne "RUNNING") {
    throw "App Runner service did not reach RUNNING. Status: $($svcStatus.Status)"
}

$BACKEND_URL = "https://$($svcStatus.ServiceUrl)"
Write-Ok "Backend live at: $BACKEND_URL"

# ── 7. Frontend build ─────────────────────────────────────────────────
Write-Step "Building Vite frontend (VITE_API_BASE_URL=$BACKEND_URL)"

$frontendDir = Join-Path $repoRoot "frontend"
$env:VITE_API_BASE_URL = $BACKEND_URL

Push-Location $frontendDir
try {
    & npm install
    if ($LASTEXITCODE -ne 0) { throw "npm install failed" }
    & npm run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build failed" }
} finally {
    Pop-Location
}
Write-Ok "Frontend built at frontend/dist"

# ── 8. S3 bucket (static website) ────────────────────────────────────
Write-Step "S3: creating / configuring bucket: $S3_BUCKET"

$bucketExists = $false
try {
    Invoke-Cli @("s3api","head-bucket","--bucket",$S3_BUCKET,"--region",$REGION) | Out-Null
    $bucketExists = $true
    Write-Ok "Bucket already exists"
} catch { }

if (-not $bucketExists) {
    if ($REGION -eq "us-east-1") {
        Invoke-Cli @("s3api","create-bucket","--bucket",$S3_BUCKET,"--region",$REGION) | Out-Null
    } else {
        Invoke-Cli @("s3api","create-bucket","--bucket",$S3_BUCKET,"--region",$REGION,"--create-bucket-configuration","LocationConstraint=$REGION") | Out-Null
    }
    Write-Ok "Bucket created"
}

# Disable Block Public Access
$pabObj = @{ BlockPublicAcls = $false; IgnorePublicAcls = $false; BlockPublicPolicy = $false; RestrictPublicBuckets = $false }
$pabFile = "$env:TEMP\sahayak_pab.json"
$pabObj | ConvertTo-Json -Compress | Set-Content $pabFile -Encoding ASCII
Invoke-Cli @("s3api","put-public-access-block","--bucket",$S3_BUCKET,"--public-access-block-configuration","file://$pabFile") | Out-Null

# Bucket policy — public read
$bpObj = @{
    Version   = "2012-10-17"
    Statement = @(@{ Effect = "Allow"; Principal = "*"; Action = "s3:GetObject"; Resource = "arn:aws:s3:::$S3_BUCKET/*" })
}
$bpFile = "$env:TEMP\sahayak_bucket_policy.json"
$bpObj | ConvertTo-Json -Depth 5 -Compress | Set-Content $bpFile -Encoding ASCII
Invoke-Cli @("s3api","put-bucket-policy","--bucket",$S3_BUCKET,"--policy","file://$bpFile") | Out-Null

# Static website config (index + error both point to index.html for SPA routing)
$webObj = @{ IndexDocument = @{ Suffix = "index.html" }; ErrorDocument = @{ Key = "index.html" } }
$webFile = "$env:TEMP\sahayak_web_cfg.json"
$webObj | ConvertTo-Json -Compress | Set-Content $webFile -Encoding ASCII
Invoke-Cli @("s3api","put-bucket-website","--bucket",$S3_BUCKET,"--website-configuration","file://$webFile") | Out-Null
Write-Ok "Bucket configured for static website"

# Sync frontend dist to S3
Write-Info "Uploading frontend/dist → s3://$S3_BUCKET"
& aws s3 sync (Join-Path $frontendDir "dist") "s3://$S3_BUCKET" --delete --region $REGION --quiet
if ($LASTEXITCODE -ne 0) { throw "S3 sync failed" }
Write-Ok "Frontend uploaded"

$S3_WEBSITE_ENDPOINT = "$S3_BUCKET.s3-website.$REGION.amazonaws.com"

# ── 9. CloudFront distribution ────────────────────────────────────────
Write-Step "CloudFront: creating distribution"

# Check for existing distribution with this comment
$existingCF = $null
try {
    $cfList = Invoke-Cli @("cloudfront","list-distributions")
    $cfItems = if ($cfList.DistributionList -and $cfList.DistributionList.Quantity -gt 0) {
        $cfList.DistributionList.Items
    } else { @() }
    $existingCF = $cfItems | Where-Object { $_.Comment -eq $CF_COMMENT }
} catch { $existingCF = $null }

if ($existingCF) {
    $CF_DOMAIN  = $existingCF.DomainName
    $CF_DIST_ID = $existingCF.Id
    Write-Ok "CloudFront distribution already exists: $CF_DOMAIN"

    # Invalidate cache after S3 update
    Write-Info "Invalidating cache..."
    Invoke-Cli @("cloudfront","create-invalidation","--distribution-id",$CF_DIST_ID,"--paths","/*") | Out-Null
    Write-Ok "Cache invalidation triggered"
} else {
    $cfCfgObj = @{
        CallerReference   = [System.Guid]::NewGuid().ToString()
        Comment           = $CF_COMMENT
        DefaultRootObject = "index.html"
        Origins           = @{
            Quantity = 1
            Items    = @(@{
                Id         = "S3Origin"
                DomainName = $S3_WEBSITE_ENDPOINT
                CustomOriginConfig = @{
                    HTTPPort             = 80
                    HTTPSPort            = 443
                    OriginProtocolPolicy = "http-only"
                }
            })
        }
        DefaultCacheBehavior = @{
            TargetOriginId       = "S3Origin"
            ViewerProtocolPolicy = "redirect-to-https"
            CachePolicyId        = "658327ea-f89d-4fab-a63d-7e88639e58f6"
            AllowedMethods       = @{ Quantity = 2; Items = @("GET","HEAD") }
        }
        CustomErrorResponses = @{
            Quantity = 2
            Items    = @(
                @{ ErrorCode = 403; ResponseCode = "200"; ResponsePagePath = "/index.html"; ErrorCachingMinTTL = 0 }
                @{ ErrorCode = 404; ResponseCode = "200"; ResponsePagePath = "/index.html"; ErrorCachingMinTTL = 0 }
            )
        }
        Enabled     = $true
        HttpVersion = "http2"
        PriceClass  = "PriceClass_200"
    }
    $cfFile = "$env:TEMP\sahayak_cf_cfg.json"
    $cfCfgObj | ConvertTo-Json -Depth 20 -Compress | Set-Content $cfFile -Encoding ASCII

    $cfResult = Invoke-Cli @("cloudfront","create-distribution","--distribution-config","file://$cfFile")
    $CF_DOMAIN  = $cfResult.Distribution.DomainName
    $CF_DIST_ID = $cfResult.Distribution.Id
    Write-Ok "CloudFront distribution created: $CF_DOMAIN"
    Write-Info "Note: CloudFront takes ~10-15 min to propagate globally. The URL works once status turns Deployed."
}

$FRONTEND_URL = "https://$CF_DOMAIN"

# ── 10. Update App Runner CORS with the real frontend URL ─────────────
Write-Step "Updating App Runner CORS_ORIGINS"
Write-Info "Setting CORS_ORIGINS=$FRONTEND_URL"

# Rebuild source config with updated CORS
$runtimeEnv["CORS_ORIGINS"] = $FRONTEND_URL
$corsUpdateObj = @{
    ImageRepository = @{
        ImageIdentifier     = $IMAGE_URI
        ImageRepositoryType = "ECR"
        ImageConfiguration  = @{
            Port                        = "8000"
            RuntimeEnvironmentVariables = $runtimeEnv
        }
    }
    AuthenticationConfiguration = @{ AccessRoleArn = $ECR_ROLE_ARN }
    AutoDeploymentsEnabled      = $false
}
$corsFile = "$env:TEMP\sahayak_cors_update.json"
$corsUpdateObj | ConvertTo-Json -Depth 10 -Compress | Set-Content $corsFile -Encoding ASCII

Invoke-Cli @("apprunner","update-service","--service-arn",$SVC_ARN,"--source-configuration","file://$corsFile","--region",$REGION) | Out-Null
Write-Ok "CORS updated (App Runner will hot-reload env vars without downtime)"

# ── 11. Summary ───────────────────────────────────────────────────────
Write-Host ""
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Yellow
Write-Host "  SAHAYAK DEPLOYMENT COMPLETE" -ForegroundColor Yellow
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Yellow
Write-Host "  Frontend  :  $FRONTEND_URL" -ForegroundColor Green
Write-Host "  Backend   :  $BACKEND_URL" -ForegroundColor Green
Write-Host "  Health    :  $BACKEND_URL/health" -ForegroundColor Green
Write-Host "  ECR image :  $IMAGE_URI" -ForegroundColor Gray
Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor Yellow
Write-Host ""
Write-Host "  CloudFront may still be propagating (~10-15 min)." -ForegroundColor DarkYellow
  Write-Host "  Monitor : https://console.aws.amazon.com/cloudfront" -ForegroundColor DarkYellow
Write-Host ""
