#!/bin/bash
# Run this on the control-plane node (as root), not from CloudShell -- CloudShell has no cluster access
set +x
set -euo pipefail
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml

echo "--- 確認叢集就緒 ---"
kubectl wait --for=condition=Ready node --all --timeout=300s
kubectl get gatewayclass cilium

echo "--- 安裝 Argo CD ---"
kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
# WARNING: required -- applying this install.yaml with a regular (client-side) kubectl apply
# fails, because the applicationsets.argoproj.io CRD is too large to fit in the
# kubectl.kubernetes.io/last-applied-configuration annotation once K8s's 262144-byte
# per-annotation limit is hit, which aborts this step (and the whole script, under set -e).
# Server-side apply isn't subject to that limit, so it's used instead.
kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl wait --for=condition=available --timeout=300s deployment/argocd-server -n argocd

echo "--- 接回 GitOps ---"
# If platform-gitops is a private repo, create repo credentials first (this whole block is
# skipped for a public repo). Pass the PAT via environment variables instead of hardcoding it:
# Set GITHUB_USER, GITOPS_REPO (owner/repository), and GITOPS_PAT securely before running.
if [ -n "${GITOPS_PAT:-}" ]; then
  kubectl create secret generic gitops-repo -n argocd \
    --from-literal=type=git \
    --from-literal=url="https://github.com/${GITOPS_REPO:?Set GITOPS_REPO to owner/repository}.git" \
    --from-literal=username="${GITHUB_USER}" \
    --from-literal=password="${GITOPS_PAT}" \
    --dry-run=client -o yaml | kubectl apply -f -
  kubectl label secret gitops-repo -n argocd \
    argocd.argoproj.io/secret-type=repository --overwrite
fi
kubectl apply -f "$(dirname "$0")/../application.yaml"

password_file=$(mktemp "${TMPDIR:-/tmp}/argocd-initial-admin-password.XXXXXXXX")
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath="{.data.password}" | base64 -d > "$password_file"
printf 'Argo initial admin password written to %s\n' "$password_file"
