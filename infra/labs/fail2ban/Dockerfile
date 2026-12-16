FROM python:3.13.16-slim-bookworm@sha256:a1165e272e578941b84abc79e4ab38a0305cd12803a5c4247979ac7655f4d641
RUN apt-get update \
    && apt-get install -y --no-install-recommends fail2ban=1.0.2-2 \
    && rm -rf /var/lib/apt/lists/*
COPY jail.local /etc/fail2ban/jail.d/sunrise.local
COPY filter.conf /etc/fail2ban/filter.d/sunrise-lab.conf
COPY action.conf /etc/fail2ban/action.d/sunrise-nginx.conf
CMD ["fail2ban-server", "-f", "-x", "start"]
