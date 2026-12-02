"""Clients support for incident diagnosis."""
from .config import AWS_REGION
from kubernetes import client as k8s
from kubernetes import config as k8s_config
from kubernetes.config.config_exception import ConfigException
import boto3
import os


def configure_kubernetes():
    if os.environ.get("SKIP_K8S_CONFIG", "false").lower() == "true":
        return
    try:
        k8s_config.load_incluster_config()
    except ConfigException:
        k8s_config.load_kube_config()


configure_kubernetes()
apps_v1 = k8s.AppsV1Api()
core_v1 = k8s.CoreV1Api()
autoscaling_v2 = k8s.AutoscalingV2Api()
batch_v1 = k8s.BatchV1Api()
sns = boto3.client("sns", region_name=AWS_REGION)
