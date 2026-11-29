#!/bin/bash
set +x
set -euo pipefail
# Never trace expanded IMDS or K3s credentials, including when invoked with bash -x.
# Restrict new log files without changing permissions created by child installers.
exec > >(umask 077; tee /var/log/k3s-bootstrap.log) 2>&1

REGION="${AWS_REGION}"
PROJECT="${PROJECT_NAME}"
GWAPI_VERSION=v1.3.0
CILIUM_VERSION=1.17.6

IMDS_TOKEN=$(curl -sS -X PUT "http://169.254.169.254/latest/api/token" \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 21600")
INSTANCE_ID=$(curl -sS -H "X-aws-ec2-metadata-token: $IMDS_TOKEN" \
  http://169.254.169.254/latest/meta-data/instance-id)
AZ=$(curl -sS -H "X-aws-ec2-metadata-token: $IMDS_TOKEN" \
  http://169.254.169.254/latest/meta-data/placement/availability-zone)

# External downloads (GitHub / dl.k8s.io release CDN) occasionally suffer a transient
# failure, which in testing has killed the entire user_data script at this step (the small
# hash file succeeds, but the multi-ten-MB binary fails). Under set -e a single failure aborts
# the whole script, so adding a retry here is cheaper than manually resuming over Session
# Manager.
retry() {
  local n=1 max=5 delay=15
  until "$@"; do
    if [ "$n" -ge "$max" ]; then
      echo "重試 $max 次後仍失敗: $*" >&2
      return 1
    fi
    echo "第 $n 次失敗,$${delay}s 後重試: $*" >&2
    n=$((n + 1))
    sleep "$delay"
  done
}

# --- 1. eBPF prerequisites ---
mount bpffs -t bpf /sys/fs/bpf
echo "bpffs /sys/fs/bpf bpf defaults 0 0" >> /etc/fstab
echo "* soft memlock unlimited" >> /etc/security/limits.conf
echo "* hard memlock unlimited" >> /etc/security/limits.conf

# --- 2. Install k3s (disabling the defaults we're replacing) ---
install_k3s() {
  curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="\
    --flannel-backend=none \
    --disable-network-policy \
    --disable-kube-proxy \
    --disable=traefik \
    --disable=servicelb \
    --kubelet-arg=provider-id=aws:///$${AZ}/$${INSTANCE_ID} \
    --node-label=topology.kubernetes.io/region=$${REGION} \
    --node-label=topology.kubernetes.io/zone=$${AZ}" sh -
}
retry install_k3s

export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
echo 'export KUBECONFIG=/etc/rancher/k3s/k3s.yaml' >> /root/.bashrc

# --- 3. Store the node-token in SSM so workers can retrieve it themselves ---
TOKEN=$(cat /var/lib/rancher/k3s/server/node-token)
aws ssm put-parameter --region "$REGION" \
  --name "/$PROJECT/k3s/node-token" --type SecureString \
  --value "$TOKEN" --overwrite

# --- 4. Wait until the API server is actually serving (the node is still NotReady here, so `kubectl wait node Ready` can't be used) ---
until kubectl get --raw /readyz >/dev/null 2>&1; do sleep 3; done

# --- 5. Install the toolchain ---
install_kubectl() {
  curl -LO "https://dl.k8s.io/release/$(curl -Ls https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
  chmod +x kubectl && mv kubectl /usr/local/bin/
}
retry install_kubectl

install_cilium_cli() {
  CILIUM_CLI_VERSION=$(curl -s https://raw.githubusercontent.com/cilium/cilium-cli/main/stable.txt)
  curl -L --fail --remote-name-all \
    "https://github.com/cilium/cilium-cli/releases/download/$${CILIUM_CLI_VERSION}/cilium-linux-amd64.tar.gz"
  tar xzvfC cilium-linux-amd64.tar.gz /usr/local/bin
}
retry install_cilium_cli

# Helm is needed to install kube-prometheus-stack; it wasn't previously installed here.
install_helm() {
  curl -fsSL -o /tmp/get_helm.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3
  chmod +x /tmp/get_helm.sh
  /tmp/get_helm.sh
}
retry install_helm

# --- 6. Gateway API CRDs (must be applied before Cilium, and must reach Established) ---
apply_gwapi_crds() {
  kubectl apply -f "https://github.com/kubernetes-sigs/gateway-api/releases/download/$${GWAPI_VERSION}/standard-install.yaml"
  kubectl apply -f "https://raw.githubusercontent.com/kubernetes-sigs/gateway-api/$${GWAPI_VERSION}/config/crd/experimental/gateway.networking.k8s.io_tlsroutes.yaml"
}
retry apply_gwapi_crds

for crd in gateways httproutes tlsroutes; do
  kubectl wait --for=condition=Established \
    "crd/$${crd}.gateway.networking.k8s.io" --timeout=120s
done

# --- 7. Install Cilium, resolving the internal IP live (this is exactly the value of automation: it can never end up with a stale IP) ---
CONTROL_IP=$(hostname -I | awk '{print $1}')
cat > /root/cilium-values.yaml << EOF
kubeProxyReplacement: true
k8sServiceHost: $${CONTROL_IP}
k8sServicePort: 6443
ipam: { mode: kubernetes }
resources:
  requests: { memory: 256Mi }
  limits:   { memory: 512Mi }
operator: { replicas: 1 }
gatewayAPI:
  enabled: true
  hostNetwork: { enabled: true }
envoy:
  enabled: true
  securityContext:
    capabilities:
      keepCapNetBindService: true
      envoy: [NET_ADMIN, PERFMON, BPF, NET_BIND_SERVICE]
EOF

# cilium install itself is not retried - re-running a Helm install that failed partway
# through can collide with a leftover release ("cannot re-use a name that is still in use"),
# which is harder to clean up than the original failure. The external downloads above are the
# steps observed to fail transiently, and they're already retried; by this point the network is
# generally stable, so a real failure here is left to abort the script and be handled manually.
cilium install --version "$${CILIUM_VERSION}" -f /root/cilium-values.yaml
cilium status --wait

echo "=== k3s + Cilium bootstrap 完成 ==="
