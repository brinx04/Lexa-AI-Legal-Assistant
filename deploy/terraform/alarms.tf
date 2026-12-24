# All of this fits in CloudWatch's free allowance: 10 custom metrics and 10 alarms.
# The server reports the "Lexa" metrics itself (deploy/server/monitor.sh, backup.sh),
# so silence is treated as a problem.

resource "aws_sns_topic" "alerts" {
  name = "lexa-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

locals {
  alarms = {
    site-down = {
      text   = "The site has not answered for 15 minutes, or the server stopped reporting."
      metric = "SiteUp", stat = "Minimum", op = "LessThanThreshold", threshold = 1, period = 300, periods = 3, missing = "breaching"
    }
    backup-missing = {
      text   = "No database backup has succeeded for 30 hours."
      metric = "BackupSucceeded", stat = "Sum", op = "LessThanThreshold", threshold = 1, period = 21600, periods = 5, missing = "breaching"
    }
    disk-full = {
      text   = "The disk is more than 80% full."
      metric = "DiskUsedPercent", stat = "Maximum", op = "GreaterThanThreshold", threshold = 80, period = 300, periods = 3, missing = "missing"
    }
    memory-low = {
      text   = "Less than 10% of memory has been available for 15 minutes."
      metric = "MemoryAvailablePercent", stat = "Maximum", op = "LessThanThreshold", threshold = 10, period = 300, periods = 3, missing = "missing"
    }
  }
}

resource "aws_cloudwatch_metric_alarm" "lexa" {
  for_each            = local.alarms
  alarm_name          = "lexa-${each.key}"
  alarm_description   = each.value.text
  namespace           = "Lexa"
  metric_name         = each.value.metric
  statistic           = each.value.stat
  comparison_operator = each.value.op
  threshold           = each.value.threshold
  period              = each.value.period
  evaluation_periods  = each.value.periods
  treat_missing_data  = each.value.missing
  alarm_actions       = [aws_sns_topic.alerts.arn]
  ok_actions          = [aws_sns_topic.alerts.arn]
}

resource "aws_cloudwatch_metric_alarm" "cpu_credits" {
  alarm_name          = "lexa-cpu-credits-low"
  alarm_description   = "The server has used up most of its CPU allowance and will soon run slowly."
  namespace           = "AWS/EC2"
  metric_name         = "CPUCreditBalance"
  dimensions          = { InstanceId = aws_instance.server.id }
  statistic           = "Minimum"
  comparison_operator = "LessThanThreshold"
  threshold           = 30
  period              = 300
  evaluation_periods  = 3
  alarm_actions       = [aws_sns_topic.alerts.arn]
}

resource "aws_budgets_budget" "monthly" {
  name         = "lexa-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alert_email]
  }
}
