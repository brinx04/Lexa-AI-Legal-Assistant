data "aws_caller_identity" "me" {}

locals {
  parameters = "arn:aws:ssm:${var.region}:${data.aws_caller_identity.me.account_id}:parameter/lexa/prod"
}

# ── What the server may do ───────────────────────────────────────────────────
resource "aws_iam_role" "server" {
  name = "lexa-server"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Action = "sts:AssumeRole", Principal = { Service = "ec2.amazonaws.com" } }]
  })
}

resource "aws_iam_instance_profile" "server" {
  name = "lexa-server"
  role = aws_iam_role.server.name
}

resource "aws_iam_role_policy_attachment" "ssm" { # receive deployments, allow Session Manager
  role       = aws_iam_role.server.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "server" {
  name = "lexa"
  role = aws_iam_role.server.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Sid = "ReadSecrets", Effect = "Allow", Action = "ssm:GetParametersByPath", Resource = local.parameters },
      # No delete: someone who takes over the server still can't destroy the backups.
      { Sid = "WriteAndReadBackups", Effect = "Allow", Action = ["s3:PutObject", "s3:GetObject"], Resource = "${aws_s3_bucket.backups.arn}/*" },
      { Sid = "ListBackups", Effect = "Allow", Action = "s3:ListBucket", Resource = aws_s3_bucket.backups.arn },
      {
        Sid       = "ReportHealth", Effect = "Allow", Action = "cloudwatch:PutMetricData", Resource = "*",
        Condition = { StringEquals = { "cloudwatch:namespace" = "Lexa" } }
      },
    ]
  })
}

# ── What a deployment from GitHub may do ─────────────────────────────────────
resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

resource "aws_iam_role" "deploy" {
  name                 = "lexa-deploy"
  max_session_duration = 3600
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = [
            "repo:${var.repository}:environment:production",
            "repo:${var.repository_with_ids}:environment:production",
          ]
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "deploy" {
  name = "deploy"
  role = aws_iam_role.deploy.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = "ssm:SendCommand", Resource = [aws_ssm_document.deploy.arn, aws_instance.server.arn] },
      { Effect = "Allow", Action = "ssm:GetCommandInvocation", Resource = "*" }, # can't be limited further
    ]
  })
}

# The only thing GitHub can run on the server. Its one input must be a commit hash.
resource "aws_ssm_document" "deploy" {
  name            = "lexa-deploy"
  document_type   = "Command"
  document_format = "YAML"
  content = yamlencode({
    schemaVersion = "2.2"
    description   = "Deploy one commit of Lexa"
    parameters    = { Version = { type = "String", allowedPattern = "^[0-9a-f]{40}$" } }
    mainSteps = [{
      action = "aws:runShellScript"
      name   = "deploy"
      inputs = {
        timeoutSeconds = "900"
        runCommand = [
          "set -eu",
          "dir=/opt/lexa/releases/{{ Version }}",
          "mkdir -p $dir",
          "curl -fsSL https://codeload.github.com/${var.repository}/tar.gz/{{ Version }} | tar -xz -C $dir --strip-components=1 --wildcards '*/deploy/server'",
          "exec bash $dir/deploy/server/deploy.sh {{ Version }}",
        ]
      }
    }]
  })
}
