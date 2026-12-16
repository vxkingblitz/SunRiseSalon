#!/bin/sh
set -eu

snapshot() {
    find /etc/nginx/lab-bans -maxdepth 1 -name '*.conf' -type f -exec sha256sum {} + | sort
}

previous=$(snapshot)
(
    while sleep 1; do
        current=$(snapshot)
        if [ "$current" != "$previous" ] && [ -s /var/run/nginx.pid ]; then
            if nginx -t && nginx -s reload; then
                previous=$current
            fi
        fi
    done
) &
