"""Regression tests for SNS notification email content."""

import unittest
from unittest.mock import patch




class NotificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global agent
        import importlib
        agent = importlib.import_module("agent.notify")

    def test_notification_includes_logs_solution_and_site_url(self):
        meta = {
            "tier": 0,
            "owner_email": "owner@example.com",
            "escalation_email": "escalate@example.com",
            "runbook_url": "https://runbook.example.com/kube-job-failed",
            "log_query_url_template": "https://logs.example.com/search?service=%s",
        }

        with patch.object(agent.sns, "publish") as publish:
            agent.notify_owner(
                meta,
                "kps-kube-state-metrics",
                "KubeJobFailed",
                "trace-123",
                kind="awaiting_decision",
                action="notify_only",
                reason="服務分級 tier-0,政策上不自動修復",
                downgraded_by="tier_policy",
                incident_id=42,
                log_excerpt="job failed: BackoffLimitExceeded",
                events_excerpt="Warning BackoffLimitExceeded Job has reached the specified backoff limit",
                alert_labels={
                    "alertname": "KubeJobFailed",
                    "namespace": "monitoring",
                    "job_name": "kps-kube-state-metrics",
                    "service": "kps-kube-state-metrics",
                },
                model_action="notify_only",
                model_reason="Kubernetes Job failed with BackoffLimitExceeded",
                escalate=True,
            )

        message = publish.call_args.kwargs["Message"]
        self.assertIn("-- 建議處置", message)
        self.assertIn("AI 原始建議: notify_only", message)
        self.assertIn("系統最後動作: notify_only", message)
        self.assertIn("AI 原始理由: Kubernetes Job failed", message)
        self.assertIn("系統改判理由: 服務分級 tier-0", message)
        self.assertIn("人工處置步驟:", message)
        self.assertIn("先確認失敗的是 Kubernetes Job", message)
        self.assertIn("kubectl -n monitoring describe job kps-kube-state-metrics", message)
        self.assertIn("-- 告警標籤", message)
        self.assertIn("namespace: monitoring", message)
        self.assertIn("job_name: kps-kube-state-metrics", message)
        self.assertIn("-- 原始證據(已脫敏摘錄)", message)
        self.assertIn("原始 logs:", message)
        self.assertIn("job failed: BackoffLimitExceeded", message)
        self.assertIn("Kubernetes Events:", message)
        self.assertIn("Warning BackoffLimitExceeded", message)
        self.assertIn("事故頁面 : https://engops.example.com/incidents/42", message)
        self.assertIn("完整日誌 : https://logs.example.com/search?service=kps-kube-state-metrics", message)
        self.assertIn("Runbook  : https://runbook.example.com/kube-job-failed", message)

    def test_notification_marks_missing_site_url_configuration(self):
        meta = {"tier": 2, "owner_email": "owner@example.com"}

        with (
            patch.object(agent, "ENGOPS_UI_URL", ""),
            patch.object(agent.sns, "publish") as publish,
        ):
            agent.notify_owner(
                meta,
                "orders-api",
                "HighErrorRate",
                "trace-456",
                kind="awaiting_decision",
                action="notify_only",
                reason="manual review required",
                incident_id=7,
                log_excerpt="HTTP 500 rate above threshold",
            )

        message = publish.call_args.kwargs["Message"]
        self.assertIn("尚未設定 ENGOPS_UI_URL", message)


if __name__ == "__main__":
    unittest.main()
