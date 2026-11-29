# Security group for node-to-node communication (ports required by k3s + Cilium)
resource "aws_security_group" "k3s" {
  name   = "${var.project_name}-k3s-sg"
  vpc_id = aws_vpc.main.id
}
resource "aws_vpc_security_group_ingress_rule" "api" {
  security_group_id            = aws_security_group.k3s.id
  from_port                    = 6443
  to_port                      = 6443
  ip_protocol                  = "tcp"
  referenced_security_group_id = aws_security_group.k3s.id
}
resource "aws_vpc_security_group_ingress_rule" "vxlan" {
  security_group_id            = aws_security_group.k3s.id
  from_port                    = 8472
  to_port                      = 8472
  ip_protocol                  = "udp" # Cilium VXLAN
  referenced_security_group_id = aws_security_group.k3s.id
}
resource "aws_vpc_security_group_ingress_rule" "health" {
  security_group_id            = aws_security_group.k3s.id
  from_port                    = 4240
  to_port                      = 4240
  ip_protocol                  = "tcp" # Cilium health
  referenced_security_group_id = aws_security_group.k3s.id
}
resource "aws_vpc_security_group_ingress_rule" "kubelet" {
  security_group_id            = aws_security_group.k3s.id
  from_port                    = 10250
  to_port                      = 10250
  ip_protocol                  = "tcp"
  referenced_security_group_id = aws_security_group.k3s.id
}
resource "aws_vpc_security_group_ingress_rule" "otel" {
  security_group_id            = aws_security_group.k3s.id
  from_port                    = 4317
  to_port                      = 4318
  ip_protocol                  = "tcp"
  referenced_security_group_id = aws_security_group.k3s.id
}
resource "aws_vpc_security_group_egress_rule" "out" {
  security_group_id = aws_security_group.k3s.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

data "aws_ami" "al2023" {
  most_recent = true
  owners      = ["amazon"]
  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }
}

resource "aws_instance" "control" {
  ami = data.aws_ami.al2023.id
  # t3.medium (4GB) can't sustain running the k3s server + Cilium (agent/operator/envoy) +
  # the full kube-prometheus-stack (Prometheus/Grafana/Alertmanager/kube-state-metrics/operator)
  # at the same time - in testing, with no swap configured, this triggers kswapd0 thrashing,
  # load average spikes past 20, and API server connections start timing out. Upgrading to
  # t3.large (8GB) keeps the same vCPU count and only adds memory.
  instance_type          = "t3.large"
  subnet_id              = aws_subnet.public["a"].id
  vpc_security_group_ids = [aws_security_group.k3s.id, aws_security_group.web.id]
  iam_instance_profile   = aws_iam_instance_profile.node.name
  metadata_options {
    http_tokens = "required" # Enforce IMDSv2
    # Traffic from a container through the veth/bridge adds an extra hop, so with hop=1 a Pod
    # gets no response at all from IMDS. LiteLLM needs Bedrock credentials and ai-agent needs
    # SES credentials, so this must be raised to 2. The trade-off: any Pod on the same node can
    # obtain the node role's permissions - this is a known gap, to be narrowed later with a
    # NetworkPolicy; the full fix is IRSA / IAM Roles Anywhere.
    http_put_response_hop_limit = 2
  }
  tags = { Name = "${var.project_name}-control" }
  user_data = templatefile("${path.module}/user_data_control.sh", {
    AWS_REGION   = var.aws_region
    PROJECT_NAME = var.project_name
  })
  lifecycle {
    ignore_changes = [ami]
  }
}

resource "aws_launch_template" "worker" {
  name_prefix            = "${var.project_name}-worker-"
  image_id               = data.aws_ami.al2023.id
  instance_type          = "t3.large" # Presidio's spaCy en_core_web_lg model needs 1-1.5GB resident memory; t3.small (2GB) can't fit it
  vpc_security_group_ids = [aws_security_group.k3s.id]

  iam_instance_profile {
    name = aws_iam_instance_profile.node.name
  }

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  tag_specifications {
    resource_type = "instance"
    tags          = { Name = "${var.project_name}-worker" }
  }

  user_data = base64encode(templatefile("${path.module}/user_data_worker.sh", {
    AWS_REGION         = var.aws_region
    PROJECT_NAME       = var.project_name
    CONTROL_PRIVATE_IP = aws_instance.control.private_ip # Creates an implicit ordering dependency: workers must be created after control
  }))
  lifecycle {
    ignore_changes = [image_id]
  }
}

resource "aws_autoscaling_group" "worker" {
  name                = "${var.project_name}-worker"
  min_size            = 2
  desired_capacity    = 2
  max_size            = 4
  vpc_zone_identifier = [aws_subnet.public["a"].id, aws_subnet.public["b"].id]

  health_check_type         = "EC2"
  health_check_grace_period = 300

  launch_template {
    id      = aws_launch_template.worker.id
    version = "$Latest"
  }

  tag {
    key                 = "Name"
    value               = "${var.project_name}-worker"
    propagate_at_launch = true
  }

  tag {
    key                 = "k8s.io/cluster-autoscaler/enabled"
    value               = "true"
    propagate_at_launch = false
  }

  tag {
    key                 = "k8s.io/cluster-autoscaler/${var.project_name}"
    value               = "owned"
    propagate_at_launch = false
  }

  depends_on = [aws_instance.control]
}
resource "aws_eip" "control" {
  instance = aws_instance.control.id
}
