# RDS PostgreSQL, replacing a self-managed Postgres StatefulSet.
#
# This is deliberately kept in the same state as the VPC/nodes rather than a separate
# platform-persistent state, as is sometimes recommended: terraform-destroy.yml's daily
# destroy only -targets control/worker/EIP, so it never touches this resource and RDS is
# unaffected by the daily rebuild cycle. The trade-off is that there's no automatic
# stop/start - pausing or resuming the instance requires scheduling
# `aws rds stop-db-instance`/`start-db-instance` yourself; the workflows in this repo don't
# handle it.

data "aws_ssm_parameter" "postgres_password" {
  name            = "/${var.project_name}/postgres-password"
  with_decryption = true
}

resource "aws_db_subnet_group" "postgres" {
  name       = "${var.project_name}-postgres"
  subnet_ids = [for s in aws_subnet.private : s.id]
}

resource "aws_security_group" "rds" {
  name        = "${var.project_name}-rds-sg"
  description = "Allow control/worker nodes to reach PostgreSQL"
  vpc_id      = aws_vpc.main.id
}
resource "aws_vpc_security_group_ingress_rule" "postgres" {
  for_each          = aws_subnet.public
  security_group_id = aws_security_group.rds.id
  from_port         = 5432
  to_port           = 5432
  ip_protocol       = "tcp"
  cidr_ipv4         = each.value.cidr_block
}
resource "aws_vpc_security_group_egress_rule" "rds_out" {
  security_group_id = aws_security_group.rds.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

# Mitigates pgvector CVE-2026-3172 (a buffer overflow in the parallel HNSW index build path).
#
# This RDS instance's current engine minor version can't yet be upgraded to the patched
# pgvector 0.8.2. Until that upgrade is available, this custom parameter group disables
# max_parallel_maintenance_workers so CREATE INDEX/REINDEX runs single-threaded, avoiding the
# parallel scan path that triggers the vulnerability. The trade-off is longer index build times
# on large tables; the incidents table in this project is small enough that the impact is
# negligible.
#
# This parameter is itself dynamic (takes effect without a reboot), but RDS treats switching to
# a different parameter group as a change that requires a reboot to fully apply. After `apply`,
# check DBParameterGroups[].ParameterApplyStatus with `aws rds describe-db-instances`; if it
# shows pending-reboot, manually run `aws rds reboot-db-instance` once (this is Single-AZ with
# no standby to fail over to, so the reboot causes roughly 1-2 minutes of connection downtime).
resource "aws_db_parameter_group" "postgres" {
  name   = "${var.project_name}-postgres16"
  family = "postgres16"

  parameter {
    name         = "max_parallel_maintenance_workers"
    value        = "0"
    apply_method = "immediate"
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_db_instance" "postgres" {
  identifier             = "${var.project_name}-postgres"
  engine                 = "postgres"
  engine_version         = "16"
  instance_class         = "db.t4g.small"
  allocated_storage      = 20
  storage_type           = "gp3"
  storage_encrypted      = true # Uses the default aws/rds managed key; no separate CMK is provisioned
  db_subnet_group_name   = aws_db_subnet_group.postgres.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  parameter_group_name   = aws_db_parameter_group.postgres.name
  publicly_accessible    = false
  multi_az               = false # Deliberately Single-AZ to avoid doubling compute cost for a standby replica
  username               = "postgres"
  password               = data.aws_ssm_parameter.postgres_password.value
  skip_final_snapshot    = true
  apply_immediately      = true

  lifecycle {
    prevent_destroy = true
  }
}
