#!/bin/sh
# A host for kvitter on Ubuntu 24.04 or later (README, "A server, step by step"): paste it as the
# instance's initialization script (it runs as root at the first boot, for the user ubuntu), or run
# it with sudo (for the user who runs it). Running it again changes nothing. What it leaves to do by
# hand is .env and docker compose up (README, step 4).
set -eu
export DEBIAN_FRONTEND=noninteractive
user=${SUDO_USER:-ubuntu}
home=$(getent passwd "$user" | cut -d: -f6)

# Oracle's image rejects everything but ssh in iptables: http and https in, before that rule, kept
# over reboots. Saved before Docker is installed, so Docker's own rules are not saved with them.
# Other hosts have no such rule, and nothing is done.
at=$(iptables -L INPUT -n --line-numbers 2>/dev/null | awk '$2 == "REJECT" { print $1; exit }' || true)
if [ -n "$at" ]; then
    iptables -C INPUT -p tcp -m multiport --dports 80,443 -j ACCEPT 2>/dev/null ||
        iptables -I INPUT "$at" -p tcp -m multiport --dports 80,443 -j ACCEPT
    iptables -C INPUT -p udp --dport 443 -j ACCEPT 2>/dev/null ||
        iptables -I INPUT "$at" -p udp --dport 443 -j ACCEPT
    if command -v netfilter-persistent >/dev/null; then
        netfilter-persistent save
    fi
fi

apt-get update
apt-get -y upgrade
apt-get -y install docker.io docker-compose-v2 make git openssl
usermod -aG docker "$user"

# ssh with keys only, once the user has one (else this would lock them out): bots try passwords on
# every public host. The first setting sshd reads wins, and cloud images turn passwords on in
# 50-cloud-init.conf.
if [ -s "$home/.ssh/authorized_keys" ]; then
    printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' > /etc/ssh/sshd_config.d/10-keys-only.conf
    sshd -t && systemctl reload ssh
fi

# The privacy policy's 30 days of log (README).
mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nMaxRetentionSec=30day\nMaxFileSec=1day\n' > /etc/systemd/journald.conf.d/kvitter.conf
systemctl restart systemd-journald

# Under 2 GB of memory (a free AMD micro instance): 2 GB of swap for the build.
if [ "$(awk '/MemTotal/ { print $2 }' /proc/meminfo)" -lt 2000000 ] && [ ! -e /swapfile ]; then
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

if [ ! -d "$home/kvitter" ]; then
    runuser -u "$user" -- git clone https://github.com/d4n-larsson/kvitter "$home/kvitter"
fi
