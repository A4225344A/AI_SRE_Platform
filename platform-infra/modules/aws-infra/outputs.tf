# Provider-agnostic contract: consumers depend only on these outputs, never on AWS-specific details
output "network_id" {
  description = "ID of the network hosting the workloads (provider-agnostic name, not vpc_id)"
  value       = aws_vpc.main.id
}
output "public_subnet_ids" {
  description = "Public subnets (used by nodes)"
  value       = [for s in aws_subnet.public : s.id]
}
output "private_subnet_ids" {
  value = [for s in aws_subnet.private : s.id]
}
output "node_security_group_id" {
  value = aws_security_group.web.id
}
output "registry_url" {
  description = "Container image registry address (provider-agnostic name, not ecr_url)"
  value       = aws_ecr_repository.service.repository_url
}
output "node_instance_profile" {
  description = "IAM instance profile name for the nodes"
  value       = aws_iam_instance_profile.node.name
}
output "control_public_ip" { value = aws_eip.control.public_ip }
output "control_public_dns" { value = aws_eip.control.public_dns }
output "control_private_ip" { value = aws_instance.control.private_ip }
output "worker_asg_name" { value = aws_autoscaling_group.worker.name }
output "postgres_endpoint" { value = aws_db_instance.postgres.address }
output "backup_bucket_name" { value = aws_s3_bucket.db_backups.bucket }
output "rds_snapshot_backup_lambda_name" { value = aws_lambda_function.rds_snapshot_backup.function_name }
output "litellm_bedrock_access_key_id" {
  value     = aws_iam_access_key.litellm_bedrock.id
  sensitive = true
}
output "litellm_bedrock_secret_access_key" {
  value     = aws_iam_access_key.litellm_bedrock.secret
  sensitive = true
}
output "ai_agent_ses_user_name" {
  value = aws_iam_user.ai_agent_ses.name
}
output "ai_agent_ses_identity_arn" {
  value = aws_ses_email_identity.alert_sender.arn
}
output "ai_agent_ses_access_key_id" {
  value     = aws_iam_access_key.ai_agent_ses.id
  sensitive = true
}
output "ai_agent_ses_secret_access_key" {
  value     = aws_iam_access_key.ai_agent_ses.secret
  sensitive = true
}
output "ai_agent_alerts_topic_arn" {
  value = aws_sns_topic.ai_agent_alerts.arn
}
