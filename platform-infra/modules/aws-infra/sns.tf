# Task follow-up: switch ai-agent notification delivery from SES to SNS.
#
# If SES sends using a free mailbox address (Yahoo/Gmail) as the sender, any recipient that
# enforces DMARC (Gmail, Yahoo themselves) will reject the mail - SES is not an authorized
# sending server for those domains, so SPF/DKIM can't align and DMARC always fails. SNS
# notifications are sent from a domain Amazon itself already owns and authorizes, never
# impersonating the user's own mailbox address, so this problem never arises and no domain
# purchase or SPF/DKIM/DMARC setup is required.
#
# Trade-off: SNS only delivers to a fixed list of subscribers who have confirmed a subscription
# to this topic - it can't dynamically target arbitrary recipients the way SES could via
# service_catalog. The actual recipient list is maintained manually by the operator with
# `aws sns subscribe`; the agent is only responsible for publishing to a single topic.

resource "aws_sns_topic" "ai_agent_alerts" {
  name = "${var.project_name}-ai-agent-alerts"
}

resource "aws_iam_user_policy" "ai_agent_sns" {
  name = "${var.project_name}-ai-agent-sns-publish"
  user = aws_iam_user.ai_agent_ses.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "PublishAlertTopic"
        Effect   = "Allow"
        Action   = ["sns:Publish"]
        Resource = aws_sns_topic.ai_agent_alerts.arn
      }
    ]
  })
}
