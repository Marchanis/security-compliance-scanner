resource "aws_iam_role" "lambda_execution_role" {
  name                 = "security-compliance-scanner-${var.environment}-lambda-role"
  permissions_boundary = var.permissions_boundary_arn
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "lambda.amazonaws.com"
        }
      },
    ]
    }

  )
}
resource "aws_iam_role_policy" "custom_policy" {
  name = "security-compliance-scanner-inline-permissions"
  role = aws_iam_role.lambda_execution_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = [
          "s3:ListAllMyBuckets",
          "s3:GetBucketPolicyStatus",
          "s3:GetBucketAcl",
          "s3:GetBucketPublicAccessBlock",
          "s3:GetAccountPublicAccessBlock",
          "ec2:DescribeSecurityGroups",
          "ec2:DescribeRegions",
          "rds:DescribeDBInstances",
          "iam:ListUsers",
          "iam:ListMFADevices",
          "iam:GetLoginProfile",
        ]
        Effect   = "Allow"
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = "sns:Publish"
        Resource = aws_sns_topic.sns_topic.arn
      }
    ]
  })
}



resource "aws_iam_role_policy_attachment" "lambda_basic_execution" {
  role       = aws_iam_role.lambda_execution_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

