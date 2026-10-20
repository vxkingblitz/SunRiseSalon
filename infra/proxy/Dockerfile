FROM nginx:1.30.5-alpine3.24@sha256:0985e772fb9f729e6fa0980da05fca5d9c468e870eed43071545afa9d2e27d94
RUN apk add --no-cache openssl=3.5.9-r0
COPY 05-local-tls.sh /docker-entrypoint.d/05-local-tls.sh
COPY default.conf.template /etc/nginx/templates/default.conf.template
RUN chmod 755 /docker-entrypoint.d/05-local-tls.sh
ENV NGINX_ENVSUBST_FILTER=PRODUCTION_HTTPS_PORT
EXPOSE 80 443
