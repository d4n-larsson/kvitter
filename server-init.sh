#!/bin/sh
# A host for kvitter on Ubuntu 24.04 (README, "A server, step by step"): paste it as the instance's
# initialization script (it runs as root at the first boot), or run it with sudo. Running it again
# changes nothing. What it leaves to do by hand is .env and docker compose up (README, step 4).
set -eu
export DEBIAN_FRONTEND=noninteractive

# Oracle's image rejects everything but ssh in iptables: http and https in, before that rule, kept
# over reboots. Saved before Docker is installed, so Docker's own rules are not saved with them.
at=$(iptables -L INPUT -n --line-numbers | awk '$2 == "REJECT" { print $1; exit }')
iptables -C INPUT -p tcp -m multiport --dports 80,443 -j ACCEPT 2>/dev/null ||
    iptables -I INPUT "${at:-1}" -p tcp -m multiport --dports 80,443 -j ACCEPT
iptables -C INPUT -p udp --dport 443 -j ACCEPT 2>/dev/null ||
    iptables -I INPUT "${at:-1}" -p udp --dport 443 -j ACCEPT
if command -v netfilter-persistent >/dev/null; then
    netfilter-persistent save
fi

apt-get update
apt-get -y upgrade
apt-get -y install docker.io docker-compose-v2 make git openssl
usermod -aG docker ubuntu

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

if [ ! -d /home/ubuntu/kvitter ]; then
    runuser -u ubuntu -- git clone https://github.com/d4n-larsson/kvitter /home/ubuntu/kvitter
fi
