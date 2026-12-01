FROM python:3.12.16-slim-bookworm AS test
ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY . .
RUN python -m unittest discover --verbose --start-directory tests --top-level-directory .

FROM flyway/flyway:13.13.0-alpine AS runtime
RUN apk add --no-cache postgresql17-client=17.12-r0 \
    && addgroup -S -g 10001 techo \
    && adduser -S -D -H -u 10001 -G techo techo
ENV HOME=/tmp \
    REDGATE_DISABLE_TELEMETRY=true \
    TECHO_DB_ROOT=/opt/techo/db \
    PATH=/opt/techo/scripts:$PATH
COPY db /opt/techo/db
COPY --chmod=0755 scripts /opt/techo/scripts
USER 10001:10001
ENTRYPOINT []
CMD ["migrate"]
