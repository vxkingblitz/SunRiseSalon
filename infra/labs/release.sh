#!/usr/bin/env bash
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
compose="$root/compose.sh"
image=${1:?Supply an existing local image or a pulled registry digest}
[[ ${LAB_ENV_FILE:?Set LAB_ENV_FILE} == /* ]]
replicas=3
[[ ${LAB_READY_TIMEOUT:-90} =~ ^[0-9]+$ ]]

exec 9>"${LAB_ENV_FILE}.release.lock"
flock -n 9 || { echo 'A release is already in progress' >&2; exit 1; }

active=$("$compose" exec -T frontend awk '/^[[:space:]]*server salon/ {print $2}' /etc/nginx/lab-upstream.conf)
case "$active" in
    salon:8000|salon:8000\;) target=salon-green; export LAB_GREEN_IMAGE="$image" ;;
    salon-green:8000|salon-green:8000\;) target=salon; export LAB_BLUE_IMAGE="$image" ;;
    *) echo "Unexpected upstream: $active" >&2; exit 1 ;;
esac

image_id=$(docker image inspect "$image" --format '{{.Id}}')
release=$(docker image inspect "$image" --format '{{index .Config.Labels "org.opencontainers.image.revision"}}')
[[ $release =~ ^[a-zA-Z0-9._:-]{1,128}$ ]] || { echo 'Missing or invalid revision label' >&2; exit 1; }

if ! "$compose" up -d --no-build --no-deps --wait --wait-timeout "${LAB_READY_TIMEOUT:-90}" --scale "$target=$replicas" "$target"; then
    "$compose" stop "$target"
    echo "Candidate $target did not become ready; active upstream is $active" >&2
    exit 1
fi

mapfile -t instances < <("$compose" ps -q "$target")
[[ ${#instances[@]} == "$replicas" ]]
for container in "${instances[@]}"; do
    [[ $(docker inspect "$container" --format '{{.Image}} {{.State.Health.Status}}') == "$image_id healthy" ]]
done

"$root/route.sh" "$target" round-robin "$release"
printf 'Active pool %s, revision %s, image %s\n' "$target" "$release" "$image_id"
