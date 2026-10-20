#!/bin/sh
# Run inside the proxy image (OpenSSL required); synthetic files only, no volume.
set -eu
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
export TLS_DIR="$root/pair"
mkdir "$TLS_DIR"
script=${1:-/docker-entrypoint.d/05-local-tls.sh}
sh "$script"
first=$(openssl x509 -in "$TLS_DIR/localhost.crt" -fingerprint -noout)
sh "$script"
[ "$first" = "$(openssl x509 -in "$TLS_DIR/localhost.crt" -fingerprint -noout)" ]
openssl x509 -in "$TLS_DIR/localhost.crt" -checkhost localhost -noout
openssl x509 -in "$TLS_DIR/localhost.crt" -checkip 127.0.0.1 -noout
openssl x509 -in "$TLS_DIR/localhost.crt" -checkip ::1 -noout
[ "$(stat -c %a "$TLS_DIR/localhost.key")" = 600 ]
cp "$TLS_DIR/localhost.crt" "$root/good.crt"
cp "$TLS_DIR/localhost.key" "$root/good.key"
rejected() {
    before=$(sha256sum "$TLS_DIR"/*)
    if sh "$script"; then echo 'FAIL: invalid pair accepted' >&2; exit 1; fi
    [ "$before" = "$(sha256sum "$TLS_DIR"/*)" ]
}
rm "$TLS_DIR/localhost.crt"
rejected
printf 'broken certificate\n' > "$TLS_DIR/localhost.crt"
rejected
cp "$root/good.crt" "$TLS_DIR/localhost.crt"
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$TLS_DIR/localhost.key" 2>/dev/null
rejected
cp "$root/good.key" "$TLS_DIR/localhost.key"
openssl req -new -key "$TLS_DIR/localhost.key" -subj '/CN=localhost' -out "$root/request.csr"
openssl x509 -req -in "$root/request.csr" -signkey "$TLS_DIR/localhost.key" -not_before 20200101000000Z -not_after 20200102000000Z -out "$TLS_DIR/localhost.crt" 2>/dev/null
rejected
echo 'PASS certificate lifecycle | reuse/SAN/permissions/incomplete/corrupt/mismatch/expired'
