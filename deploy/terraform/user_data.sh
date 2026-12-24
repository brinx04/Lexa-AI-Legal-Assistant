#!/bin/bash
# Runs once, on first boot. Everything else is installed by the first deployment.
set -euxo pipefail

dnf install -y docker jq
mkdir -p /usr/local/lib/docker/cli-plugins
curl -fsSL -o /usr/local/lib/docker/cli-plugins/docker-compose \
  https://github.com/docker/compose/releases/download/v5.8.1/docker-compose-linux-aarch64
echo "e169103deb35aa6633a78eca0a2a0658275d573dd689a33c839c71badfa00cce  /usr/local/lib/docker/cli-plugins/docker-compose" | sha256sum -c
chmod +x /usr/local/lib/docker/cli-plugins/docker-compose
systemctl enable --now docker

# Room for a short peak (OCR) on 4 GB of memory.
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
echo 'vm.swappiness=10' > /etc/sysctl.d/90-lexa.conf && sysctl --system

# Security updates install themselves; a kernel update waits for the next restart.
dnf install -y dnf-automatic
sed -i 's/^apply_updates.*/apply_updates = yes/; s/^upgrade_type.*/upgrade_type = security/' /etc/dnf/automatic.conf
systemctl enable --now dnf-automatic.timer

mkdir -p /etc/lexa /opt/lexa/releases
cat > /etc/lexa/config <<CONFIG
DOMAIN=${domain}
AWS_REGION=${region}
BACKUP_BUCKET=${bucket}
IMAGE_PREFIX=${image_prefix}
CONFIG
