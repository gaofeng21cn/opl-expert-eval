#!/usr/bin/env bash
# Ubuntu 24.04 LTS Host Hardening for OPL Eval (2C2G baseline)
# Enforces: SSH key-only login, tcp_bbr+fq, zram 1GiB, journald 200M/14d,
# Docker json-file log rotation (10m x 3), unused daemon pruning, OOMScoreAdjust,
# physically separated deploy-tokens / admin-tokens directories, and UFW 22/80/443/ICMP.
set -euo pipefail

# 1. SSH key-only hardening
install -d -m 0755 /etc/ssh/sshd_config.d
cat >/etc/ssh/sshd_config.d/01-opl-hardening.conf <<'EOF'
PasswordAuthentication no
KbdInteractiveAuthentication no
ChallengeResponseAuthentication no
PermitRootLogin prohibit-password
PubkeyAuthentication yes
EOF
sshd -t && systemctl reload ssh

# 2. Kernel TCP BBR + fq & low-memory swappiness tuning
cat >/etc/sysctl.d/90-opl-eval.conf <<'EOF'
net.core.default_qdisc = fq
net.ipv4.tcp_congestion_control = bbr
net.ipv4.tcp_notsent_lowat = 131072
vm.swappiness = 20
EOF
sysctl --system >/dev/null

# 3. 1 GiB zram swap device (priority 100 > disk swap)
if ! swapon --show | grep -q zram; then
  DEBIAN_FRONTEND=noninteractive apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq zram-tools >/dev/null
  cat >/etc/default/zramswap <<'EOF'
ALGO=zstd
SIZE=1024
PRIORITY=100
EOF
  systemctl enable --now zramswap.service
  systemctl restart zramswap.service
fi

# 4. journald 200M / 14d cap
install -d -m 0755 /etc/systemd/journald.conf.d
cat >/etc/systemd/journald.conf.d/90-opl-eval.conf <<'EOF'
[Journal]
SystemMaxUse=200M
MaxRetentionSec=14day
EOF
systemctl restart systemd-journald

# 5. Disable unnecessary VM daemons to save ~90 MiB RAM on 2C2G
for svc in multipathd.service multipathd.socket ModemManager.service fwupd.service udisks2.service unattended-upgrades.service networkd-dispatcher.service; do
  if systemctl list-unit-files "$svc" >/dev/null 2>&1; then
    systemctl disable --now "$svc" >/dev/null 2>&1 || true
  fi
done

# 6. Docker Engine + global json-file log rotation (10m x 3)
if ! command -v docker >/dev/null 2>&1; then
  DEBIAN_FRONTEND=noninteractive apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker.io >/dev/null
fi
install -d -m 0755 /etc/docker
cat >/etc/docker/daemon.json <<'EOF'
{
  "log-driver": "json-file",
  "log-opts": {
    "max-size": "10m",
    "max-file": "3"
  },
  "live-restore": true
}
EOF
systemctl enable --now docker
systemctl reload-or-restart docker

# 7. OOMScoreAdjust hierarchy: caddy (-500), optional co-hosted ingress units (-500), agent (-300), core (-100), apps (+100)
install -d -m 0755 /etc/systemd/system/caddy.service.d /etc/caddy/sites.d
cat >/etc/systemd/system/caddy.service.d/opl-oom.conf <<'EOF'
[Service]
OOMScoreAdjust=-500
MemoryHigh=192M
MemoryMax=256M
EOF

for co_svc in ${COHOSTED_CRITICAL_SERVICES:-}; do
  if systemctl list-unit-files "${co_svc}" >/dev/null 2>&1; then
    install -d -m 0755 "/etc/systemd/system/${co_svc}.d"
    cat >"/etc/systemd/system/${co_svc}.d/opl-oom.conf" <<'EOF'
[Service]
OOMScoreAdjust=-500
EOF
  fi
done
systemctl daemon-reload

# 8. Metrics JSONL logrotate (30 days compressed)
cat >/etc/logrotate.d/opl-eval-metrics <<'EOF'
/var/log/opl-eval-metrics.jsonl {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
}
EOF

# 9. UFW firewall (strictly TCP 22, 80, 443 + ICMP; outbound allowed)
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw allow 22/tcp >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null

# 10. Base directories with strict physical privilege separation (uid/gid 1000 for containers)
install -d -m 0755 /etc/opl-eval /etc/opl-eval/routes.d /opt/opl-eval /srv/opl-eval/data /var/lib/opl-eval/health
install -d -m 0750 -o 1000 -g 1000 /srv/opl-eval/data/core /srv/opl-eval/data/apps
install -d -m 0700 -o 0 -g 0 /etc/opl-eval/deploy-tokens /etc/opl-eval/capabilities /var/lib/opl-eval/locks /var/lib/opl-eval/apps
install -d -m 0710 -o 0 -g 1000 /etc/opl-eval/admin-tokens
