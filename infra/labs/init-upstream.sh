#!/bin/sh
set -eu
mkdir -p /var/log/sunrise-lab

if [ ! -f /etc/nginx/lab-upstream.conf ]; then
    cat > /etc/nginx/lab-upstream.conf <<'NGINX'
upstream salon_backend {
    zone salon_blue_static 64k;
    server salon:8000;
}
map $host $lab_release {
    default bootstrap;
}
NGINX
fi
