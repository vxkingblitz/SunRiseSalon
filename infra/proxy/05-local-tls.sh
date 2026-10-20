#!/bin/sh
set -eu
cert_dir=${TLS_DIR:-/etc/nginx/certs}
cert=$cert_dir/localhost.crt
key=$cert_dir/localhost.key
fail() { echo "Invalid TLS pair: $*; restore both certificate and key" >&2; exit 1; }
umask 077
mkdir -p "$cert_dir"
if [ ! -e "$cert" ] && [ ! -e "$key" ]; then
    openssl req -x509 -newkey rsa:3072 -sha256 -nodes -days 365 \
      -keyout "$key" -out "$cert" -subj '/CN=localhost' \
      -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1,IP:::1' \
      -addext 'basicConstraints=critical,CA:FALSE' \
      -addext 'keyUsage=critical,digitalSignature,keyEncipherment' \
      -addext 'extendedKeyUsage=serverAuth' 2>/dev/null
fi
[ -s "$cert" ] && [ -s "$key" ] || fail 'incomplete pair'
openssl x509 -in "$cert" -checkend 0 -noout >/dev/null 2>&1 || fail 'corrupt or expired certificate'
openssl verify -CAfile "$cert" -purpose sslserver -verify_hostname localhost "$cert" >/dev/null 2>&1 || fail 'invalid certificate'
openssl pkey -in "$key" -check -noout >/dev/null 2>&1 || fail 'corrupt key'
cert_public=$(openssl x509 -in "$cert" -pubkey -noout)
key_public=$(openssl pkey -in "$key" -pubout 2>/dev/null)
[ "$cert_public" = "$key_public" ] || fail 'key does not match certificate'
for host in localhost; do
    openssl x509 -in "$cert" -checkhost "$host" -noout >/dev/null 2>&1 || fail 'hostname missing'
done
for ip in 127.0.0.1 ::1; do
    openssl x509 -in "$cert" -checkip "$ip" -noout >/dev/null 2>&1 || fail 'IP SAN missing'
done
[ "$(stat -c %a "$key")" = 600 ] || fail 'key permissions must be 600'
