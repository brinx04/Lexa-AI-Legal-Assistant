# `terraform test` with a mocked AWS: no account needed. Checks the promises that
# matter most, so an edit can't quietly break them.
mock_provider "aws" {
  mock_data "aws_ssm_parameter" { defaults = { insecure_value = "ami-00000000000000000" } }
  mock_data "aws_caller_identity" { defaults = { account_id = "111111111111" } }
  mock_resource "aws_s3_bucket" { defaults = { arn = "arn:aws:s3:::lexa-backups-x", bucket = "lexa-backups-x" } }
  mock_resource "aws_iam_openid_connect_provider" { defaults = { arn = "arn:aws:iam::111111111111:oidc-provider/token.actions.githubusercontent.com" } }
  mock_resource "aws_iam_role" { defaults = { arn = "arn:aws:iam::111111111111:role/x" } }
  mock_resource "aws_ssm_document" { defaults = { arn = "arn:aws:ssm:ap-south-1:111111111111:document/lexa-deploy" } }
  mock_resource "aws_instance" { defaults = { arn = "arn:aws:ec2:ap-south-1:111111111111:instance/i-1", id = "i-1" } }
  mock_resource "aws_sns_topic" { defaults = { arn = "arn:aws:sns:ap-south-1:111111111111:lexa-alerts" } }
}

variables {
  domain      = "lexa.example.com"
  alert_email = "alerts@example.com"
}

run "promises" {
  command = apply

  assert {
    condition     = toset([for r in aws_vpc_security_group_ingress_rule.web : r.from_port]) == toset([80, 443])
    error_message = "Only HTTP and HTTPS may be open."
  }
  assert {
    condition     = aws_instance.server.metadata_options[0].http_tokens == "required" && aws_instance.server.metadata_options[0].http_put_response_hop_limit == 1
    error_message = "Containers must not be able to use the server's role."
  }
  assert {
    condition     = aws_instance.server.credit_specification[0].cpu_credits == "standard"
    error_message = "CPU use must not cost extra."
  }
  assert {
    condition     = !strcontains(aws_iam_role_policy.server.policy, "Delete")
    error_message = "The server must not be able to delete backups."
  }
  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role.deploy.assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] :
      endswith(s, ":environment:production") && !strcontains(s, "*")
    ])
    error_message = "Only this repository's production environment may deploy."
  }
  assert {
    condition     = length(aws_cloudwatch_metric_alarm.lexa) == 4
    error_message = "An alarm is missing."
  }
}

run "an_x86_server_is_refused" {
  command = plan
  variables { instance_type = "t3.medium" }
  expect_failures = [var.instance_type]
}
