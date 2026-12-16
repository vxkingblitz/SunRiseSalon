#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
service=${1:?Supply salon or salon-green}
algorithm=${2:?Supply static, round-robin or least-conn}
release=${3:?Supply the release label}
[[ $service == salon || $service == salon-green ]]
[[ $release =~ ^[a-zA-Z0-9._:-]{1,128}$ ]]

case "$algorithm" in
    static) order=; resolve= ;;
    round-robin) order=; resolve=resolve ;;
    least-conn) order='least_conn;'; resolve=resolve ;;
    *) exit 2 ;;
esac

cat <<NGINX | "$root/compose.sh" exec -T frontend sh -ec '
    cd /etc/nginx
    cp lab-upstream.conf lab-upstream.prev
    cat > lab-upstream.next
    mv lab-upstream.next lab-upstream.conf
    if ! nginx -t || ! nginx -s reload; then
        mv lab-upstream.prev lab-upstream.conf
        exit 1
    fi
'
upstream salon_backend {
    zone salon_${service//-/_}_${algorithm//-/_} 64k;
    $order
    server $service:8000 $resolve;
}
map \$host \$lab_release {
    default "$release";
}
NGINX
