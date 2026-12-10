# Security Compliance Scanner

[![CI](https://github.com/Marchanis/security-compliance-scanner/actions/workflows/ci.yml/badge.svg)](https://github.com/Marchanis/security-compliance-scanner/actions/workflows/ci.yml)
[![Deploy](https://github.com/Marchanis/security-compliance-scanner/actions/workflows/deploy.yml/badge.svg)](https://github.com/Marchanis/security-compliance-scanner/actions/workflows/deploy.yml)
![Python](https://img.shields.io/badge/python-3.11-blue)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC)
![AWS](https://img.shields.io/badge/AWS-Lambda%20%7C%20SNS%20%7C%20EventBridge-FF9900)

A serverless AWS security scanner. Every week it checks **IAM, EC2, S3 and RDS** for common misconfigurations and emails a report. It stays silent when the account is clean.

It is **detection-only**: it reports problems and never changes anything in the account.

## Contents

- [Architecture](#architecture)
- [What it checks](#what-it-checks)
- [Example alert](#example-alert)
- [Repository layout](#repository-layout)
- [CI/CD pipeline](#cicd-pipeline)
- [Security design](#security-design)
- [Configuration](#configuration)
- [Development and testing](#development-and-testing)
- [Operations and troubleshooting](#operations-and-troubleshooting)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)

## Architecture

```mermaid
flowchart LR
    SCH["EventBridge Scheduler<br/>cron: Tuesday 08:00<br/>(Africa/Casablanca)"] -->|invokes| LAM

    subgraph LAM["Lambda: lambda_function.py (Python 3.11)"]
        direction TB
        R["region_utils<br/>list enabled regions"]
        IAM["check_iam"]
        S3["check_s3"]
        EC2["check_ec2<br/>per region"]
        RDS["check_rds<br/>per region"]
    end

    LAM -->|"findings or errors only"| SNS["SNS topic"]
    SNS --> MAIL["Email report"]
    LAM -.->|logs| CW["CloudWatch Logs<br/>14 day retention"]
```

**Run flow**

1. EventBridge Scheduler invokes the Lambda on a weekly cron: `cron(0 8 ? * TUE *)`, **08:00 every Tuesday**, timezone `Africa/Casablanca`.
2. The Lambda asks EC2 for the enabled regions (`ec2:DescribeRegions`).
3. It runs the four checks. EC2 and RDS run once per region. IAM and S3 run once per account.
4. If any check returned a finding or an error, the Lambda publishes the full result to SNS as indented JSON. The subject line says whether it contains findings, errors, or both.
5. If everything is clean, no message is sent. The run is only logged.

**Failure isolation:** every check runs inside a wrapper. If one check (or one region) crashes, the error is recorded in the report and the other checks still run. A broken check never silences the rest of the scan.

## What it checks

| Service | Scope | Finding |
| --- | --- | --- |
| **IAM** | Account | Users that **have a console password** and **no MFA device**. Users without a console login (for example service users) are skipped. |
| **EC2** | Each enabled region | Security group **inbound** rules open to `0.0.0.0/0` or `::/0` for: all traffic; risky TCP ports; risky UDP ports; wide port ranges. |
| **S3** | Account | Buckets with a public bucket policy; ACL grants to `AllUsers` or `AuthenticatedUsers`; missing Block Public Access settings. |
| **RDS** | Each enabled region | Instances with **unencrypted storage**; instances that are **publicly accessible**. |

**EC2 details**

| Rule type | Detail |
| --- | --- |
| Risky TCP ports | 22 (SSH), 3389 (RDP), 5432 (PostgreSQL), 3306 (MySQL), 1433 (SQL Server), 27017 (MongoDB), 6379 (Redis) |
| Risky UDP ports | 161 (SNMP), 1434 (SQL Server Browser), 1900 (SSDP), 11211 (Memcached) |
| Wide range | Any TCP or UDP rule covering **1000 or more ports** |
| All traffic | Protocol `-1` open to the internet |
| Address families | IPv4 (`0.0.0.0/0`) and IPv6 (`::/0`) |

**S3 details**

- *Public bucket policy*: `GetBucketPolicyStatus` reports the bucket as public.
- *Public ACL*: a grant to the `AllUsers` or `AuthenticatedUsers` group.
- *Block Public Access*: the four settings `BlockPublicAcls`, `IgnorePublicAcls`, `BlockPublicPolicy` and `RestrictPublicBuckets` are checked. A setting counts as enabled if the **bucket or the account** turns it on, which matches how AWS evaluates it. A bucket with no configuration is flagged as `NotConfigured`.

**RDS: what "unencrypted" means.** Encryption at rest scrambles the database's stored files with a key. The check flags any instance where `StorageEncrypted` is `false`.

## Example alert

Subject: `Security Scanner: Security Findings`

The values below are made up to show the format.

```json
{
  "findings": {
    "IAM": [
      {
        "UserName": "example-user",
        "UserId": "AIDAEXAMPLE",
        "Arn": "arn:aws:iam::123456789012:user/example-user",
        "CreateDate": "2025-01-15 09:30:00+00:00"
      }
    ],
    "EC2_Risky_Ports": [
      {
        "GroupId": "sg-0123456789abcdef0",
        "GroupName": "launch-wizard-1",
        "Protocol": "tcp",
        "FromPort": 22,
        "ToPort": 22,
        "CidrIp": "0.0.0.0/0",
        "Region": "us-east-1"
      }
    ],
    "EC2_All_Traffic": [],
    "EC2_Wide_Port_Range": [],
    "S3_Public_Policy": [],
    "S3_Public_ACL": [],
    "S3_Block_Public_Access": [],
    "RDS_Unencrypted": [],
    "RDS_Public": []
  },
  "errors": {
    "IAM": [],
    "EC2": [],
    "S3": [],
    "RDS": [],
    "Region_Discovery": []
  }
}
```

Subject lines: `Security Findings`, `Inspection Errors`, or `Findings and Errors`.

> **Two output formats.** The email uses the grouped names above (for example
> `S3_Public_Policy`). The Lambda's return value, which is what
> `aws lambda invoke` writes to `output.json`, uses each check's raw result,
> grouped by check: `checking_iam`, `checking_ec2`, `checking_s3`, `checking_rds`.
> For S3 the raw keys are `Public_bucket`, `Public_bucket_ACL` and
> `Public_access_block`. `lambda_handler` renames them when it builds the email.

## Repository layout

```text
.
├── lambda/                     Code that runs in Lambda
│   ├── lambda_function.py      Entry point: runs checks, builds and sends the report
│   ├── check_iam.py            MFA check
│   ├── check_ec2.py            Security group check
│   ├── check_s3.py             Bucket policy, ACL and Block Public Access checks
│   ├── check_rds.py            Encryption and public access check
│   └── region_utils.py         Lists enabled regions
├── tests/                      pytest tests, one file per module (boto3 mocked)
├── modules/scanner/            Reusable Terraform module
│   ├── lambda.tf               Function, zip package, log group
│   ├── iam.tf                  Lambda execution role and scheduler role
│   ├── sns.tf                  Alert topic and email subscription
│   ├── eventbridge.tf          Weekly schedule
│   ├── variables.tf
│   └── outputs.tf
├── environments/
│   ├── dev/                    Dev stack (uses modules/scanner)
│   └── production/             Production stack (uses modules/scanner)
├── foundation/                 Shared account setup
│   ├── iam.tf                  GitHub OIDC roles and Lambda permission boundaries
│   ├── s3.tf                   State bucket versioning, artifact bucket
│   └── ...
└── .github/workflows/
    ├── ci.yml                  Runs on pull requests
    └── deploy.yml              Runs on merge to main
```

## CI/CD pipeline

```mermaid
flowchart LR
    PR["Pull request to main"] --> CI
    subgraph CI["CI (ci.yml)"]
        direction TB
        A["Terraform fmt + validate<br/>foundation / dev / production"]
        B["pytest (Python 3.11)"]
    end
    CI -->|"checks must pass"| MERGE["Merge to main"]
    MERGE --> CD
    subgraph CD["CD (deploy.yml)"]
        direction LR
        F["foundation<br/>plan + apply"] --> D["dev<br/>plan + apply"] --> P["production<br/>plan + apply"]
    end
```

- **CI** runs on every pull request to `main`. It checks Terraform formatting and validity for all three Terraform roots and runs the Python tests. Branch rules require these checks to pass before merging.
- **CD** runs on every push to `main`. The stages run in order, and each needs the previous one to succeed: `foundation`, then `dev`, then `production`.
- **Authentication uses OIDC.** GitHub Actions gets short-lived AWS credentials by assuming a role. No AWS access keys are stored in GitHub. Each stage assumes its own role.
- A `concurrency` group allows only one Terraform run at a time, and it does not cancel a run that is in progress.
- **Terraform state** lives in an S3 bucket with versioning, encryption and state locking, with a separate state file per environment.

## Security design

- **Least privilege.** The Lambda role can only run the read-only calls the checks need, plus `sns:Publish` on its own topic.
- **Permission boundaries.** Each Lambda role has a boundary created in `foundation/`. A call succeeds only if the role policy **and** the boundary both allow it.
- **Separate roles per environment and per purpose.** Deployment roles for dev and production are separate, and the EventBridge scheduler has its own role that can only invoke this one function.
- **No long-lived secrets.** CI/CD uses OIDC. The alert email address is a GitHub environment variable.
- **Failures are reported, not hidden.** Access errors appear in the alert instead of silently producing an empty report.

**Permissions the Lambda uses**

| Service | Actions |
| --- | --- |
| IAM | `ListUsers`, `ListMFADevices`, `GetLoginProfile` |
| EC2 | `DescribeSecurityGroups`, `DescribeRegions` |
| S3 | `ListAllMyBuckets`, `GetBucketPolicyStatus`, `GetBucketAcl`, `GetBucketPublicAccessBlock`, `GetAccountPublicAccessBlock` |
| RDS | `DescribeDBInstances` |
| SNS | `Publish` (this stack's topic only) |
| Logs | Basic Lambda logging (`AWSLambdaBasicExecutionRole`) |

> **Adding a permission: edit two places.** The permission must be in the role policy (`modules/scanner/iam.tf`) **and** in the dev and production boundaries (`foundation/iam.tf`). If you change only the policy, the call fails with `AccessDenied`.

## Configuration

Inputs of `modules/scanner`:

| Variable | Purpose |
| --- | --- |
| `function_name` | Name of the Lambda function |
| `environment` | Environment name, used in resource names (`dev`, `production`) |
| `topic_name` | Name of the SNS topic |
| `sns_email` | Address that receives the alert |
| `lambda_timeout` | Maximum run time in seconds (currently 60) |
| `permissions_boundary_arn` | Boundary attached to the Lambda role |
| `schedule_state` | Turns the weekly schedule on or off |

The Lambda reads one environment variable, `SNS_TOPIC_ARN`, which Terraform sets.

## Development and testing

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

The tests mock boto3, so they need no AWS credentials. They cover each check, the multi-region logic, error handling, and the JSON format of the email.

**Deploying.** Do not run `terraform apply` by hand. Open a pull request, let CI pass, and merge. CD deploys it. The first time, confirm the SNS subscription email, or reports will not arrive.

## Operations and troubleshooting

**Run the scanner by hand**

```bash
aws lambda invoke --function-name security-scanner-dev output.json
cat output.json
```

| Symptom | Likely cause |
| --- | --- |
| No email ever arrives | The SNS subscription was never confirmed, or the schedule is turned off (`schedule_state`). A clean account also sends nothing. |
| `AccessDenied` entries in the alert | A permission is in the role policy but missing from the permission boundary (or the reverse). |
| Run is cut off, no email | The Lambda hit its timeout. Check `Duration` in the CloudWatch `REPORT` line and raise `lambda_timeout`. |
| Region errors in the alert | Check the `Region_Discovery` entry in `errors`. |

## Known limitations

- **Detection only.** Nothing is fixed automatically.
- **EC2 outbound rules are not checked.** Only inbound rules are.
- **Fixed 60 second timeout.** The scan time grows with the number of regions, buckets and users, so watch `Duration`.
- **IAM and S3 are not scanned per region.** They are account-wide services, so one scan covers them.
- **One email per run**, with all results in a single JSON body.

## Roadmap

- [x] Multi-region scanning for EC2 and RDS
- [x] S3 ACL and Block Public Access checks, including account level
- [x] Wider EC2 coverage (more ports, UDP, wide ranges)
- [x] CI with tests and Terraform checks, CD with OIDC
- [ ] Package the scanner as a container image (Docker, ECR)
- [ ] Run the container on ECS Fargate