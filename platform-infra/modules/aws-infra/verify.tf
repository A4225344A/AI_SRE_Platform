# modules/aws-infra/verify.tf
#
# Disabled: the comparison between manually-timed SSM deployment and automated deployment
# timing is complete, so this always-on verification host is no longer needed. The whole
# resource is disabled via a block comment rather than deleted, so it can be uncommented and
# reused later if a host with the same spec is needed again. While disabled, Terraform can't
# see this resource at all, which has the same effect as deleting it (the next apply won't try
# to recreate it just because it's missing from state), but the code is preserved here and in
# git history.
#
# To re-enable: remove the /* ... */ block comment markers below, push, and run the usual
# plan -> apply workflow to recreate it.

/*
resource "aws_instance" "verify" {
  ami                    = data.aws_ami.al2023.id
  instance_type          = "t3.small"
  subnet_id              = aws_subnet.public["a"].id
  vpc_security_group_ids = [aws_security_group.web.id]
  iam_instance_profile   = aws_iam_instance_profile.node.name
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }
  # Installs Docker automatically at boot - AL2023 doesn't ship with Docker by default, and
  # without this step, both a manual `docker run` over SSM and the automated deployment
  # workflow would fail immediately on the first docker command (command not found)
  user_data = <<-EOF
    #!/bin/bash
    dnf install -y docker
    systemctl enable --now docker
    usermod -aG docker ssm-user
  EOF
  tags = { Name = "${var.project_name}-verify" }
}

data "aws_ami" "al2023" {
  most_recent = true
  owners      = ["amazon"]
  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }
}
*/
