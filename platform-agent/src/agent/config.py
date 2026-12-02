"""Config support for incident diagnosis."""
import os
LITELLM_URL = os.environ["LITELLM_URL"]
LITELLM_KEY = os.environ["LITELLM_MASTER_KEY"]
PRESIDIO_URL = os.environ["PRESIDIO_URL"]
PROM_URL = os.environ["PROM_URL"]
PGHOST = os.environ.get("PGHOST", "postgres")
PGPASSWORD = os.environ["PGPASSWORD"]
ALERT_EMAIL = os.environ["ALERT_EMAIL"]          # Labels the intended recipient in notifications.
SNS_ALERT_TOPIC_ARN = os.environ["SNS_ALERT_TOPIC_ARN"] 
AWS_REGION = os.environ.get("AWS_REGION", "ap-northeast-1")
NAMESPACE = os.environ.get("TARGET_NAMESPACE", "default")
AGENT_VERSION = os.environ.get("AGENT_VERSION", "v6.1.3")
ALERT_WEBHOOK_TOKEN = os.environ.get("ALERT_WEBHOOK_TOKEN", "")
ASK_TOKEN = os.environ.get("ASK_TOKEN", "")      # Separate token for incident Q&A.
ENGOPS_UI_URL = os.environ.get("ENGOPS_UI_URL", "").strip().rstrip("/")
COOLDOWN_MIN = int(os.environ.get("COOLDOWN_MIN", "10"))
VERIFY_WAIT = int(os.environ.get("VERIFY_WAIT_SEC", "60"))
MAX_REMEDIATIONS = int(os.environ.get("MAX_REMEDIATIONS", "3"))
CIRCUIT_WINDOW_MIN = int(os.environ.get("CIRCUIT_WINDOW_MIN", "15"))
MAX_ATTEMPTS = int(os.environ.get("MAX_ATTEMPTS", "3"))
STALE_LOCK_MIN = int(os.environ.get("STALE_LOCK_MIN", "10"))
USE_STRUCTURED = os.environ.get("USE_STRUCTURED_OUTPUT", "true").lower() == "true"
REQUIRE_HUMAN_APPROVAL = os.environ.get("REQUIRE_HUMAN_APPROVAL", "true").lower() == "true"
EMBED_MODEL_VERSION = os.environ.get("EMBED_MODEL_VERSION", "titan-embed-text-v2")
