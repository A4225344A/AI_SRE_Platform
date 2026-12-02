"""Keep unit tests independent of local credentials and cluster configuration."""
import pytest

@pytest.fixture(scope="session", autouse=True)
def agent_environment():
    with pytest.MonkeyPatch.context() as env:
        values = {
            "LITELLM_URL": "http://localhost:4000", "LITELLM_MASTER_KEY": "dummy",
            "PRESIDIO_URL": "http://localhost:3000", "PROM_URL": "http://localhost:9090",
            "PGPASSWORD": "dummy", "ALERT_EMAIL": "ops@example.com",
            "SNS_ALERT_TOPIC_ARN": "arn:aws:sns:ap-northeast-1:000000000000:dummy-topic",
            "ALERT_WEBHOOK_TOKEN": "dummy-alert-token", "ASK_TOKEN": "dummy-ask-token",
            "AWS_REGION": "ap-northeast-1", "AWS_ACCESS_KEY_ID": "testing",
            "AWS_SECRET_ACCESS_KEY": "testing", "AWS_EC2_METADATA_DISABLED": "true",
            "ENGOPS_UI_URL": "https://engops.example.com", "REQUIRE_HUMAN_APPROVAL": "true",
            "SKIP_K8S_CONFIG": "true", "OTEL_SDK_DISABLED": "true",
        }
        for key, value in values.items():
            env.setenv(key, value)
        env.delenv("OTEL_EXPORTER_OTLP_LOGS_ENDPOINT", raising=False)
        yield
