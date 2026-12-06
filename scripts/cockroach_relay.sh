#!/bin/sh
# Invoked by connect_cockroach.ps1 with validated session-specific variables.
set -eu

command -v podman >/dev/null || { echo 'Podman is not available.' >&2; exit 1; }
relay_started=0
keep_relay=0
cleanup() {
    if [ "$relay_started" = 1 ] && [ "$keep_relay" = 0 ]; then
        podman stop --time 2 "$RELAY_NAME" >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM

case "$PHASE" in
start)
podman container exists "$TARGET_CONTAINER" || { echo 'Target container does not exist.' >&2; exit 1; }
podman network exists "$TARGET_NETWORK" || { echo 'Target network does not exist.' >&2; exit 1; }
if [ "$REMOTE_PORT" = 0 ]; then
    publish_mapping='127.0.0.1::26257'
else
    publish_mapping="127.0.0.1:${REMOTE_PORT}:26257"
fi
echo "Starting temporary SQL relay $RELAY_NAME with mapping $publish_mapping..."
if [ "${RELAY_MODE:-socat}" = haproxy ]; then
echo 'Load-balanced mode; first run may download docker.io/library/haproxy:3.0-alpine.'
podman run --detach --rm --name "$RELAY_NAME" \
    --label io.indocommerce.role=sql-relay \
    --network "$TARGET_NETWORK" --publish "$publish_mapping" \
    --cap-drop=ALL --security-opt=no-new-privileges \
    --entrypoint /bin/sh docker.io/library/haproxy:3.0-alpine -c \
    "printf %s $HAPROXY_CONFIG | base64 -d > /tmp/haproxy.cfg; exec haproxy -W -db -f /tmp/haproxy.cfg" >/dev/null
else
echo 'First run may download docker.io/alpine/socat:1.8.1.3.'
podman run --detach --rm --name "$RELAY_NAME" \
    --label io.indocommerce.role=sql-relay \
    --network "$TARGET_NETWORK" \
    --publish "$publish_mapping" \
    --cap-drop=ALL --security-opt=no-new-privileges \
    docker.io/alpine/socat:1.8.1.3 \
    TCP-LISTEN:26257,fork,reuseaddr \
    "TCP:${TARGET_CONTAINER}:${SQL_PORT},connect-timeout=10" >/dev/null
fi
relay_started=1

published_mapping=$(podman port "$RELAY_NAME" 26257/tcp)
case "$published_mapping" in
    127.0.0.1:*) allocated_port=${published_mapping##*:} ;;
    *) echo 'Unexpected relay port mapping; refusing a non-loopback mapping.' >&2; exit 1 ;;
esac
case "$allocated_port" in
    ''|*[!0-9]*) echo 'Invalid relay port mapping.' >&2; exit 1 ;;
esac
[ "$allocated_port" -ge 1 ] && [ "$allocated_port" -le 65535 ] || exit 1

# Verify that the relay can reach SQL within the Podman network, before READY.
if [ "${RELAY_MODE:-socat}" = haproxy ]; then
    # A SQL connection through the proxy verifies more than a bound TCP listener.
    ready=0
    for probe in 1 2 3 4 5; do
        if podman exec "$TARGET_CONTAINER" /cockroach/cockroach sql \
            --url="postgresql://root@$RELAY_NAME:26257/defaultdb?sslmode=disable&connect_timeout=5" --execute='SELECT 1' >/dev/null 2>&1; then
            ready=1
            break
        fi
        sleep 2
    done
    if [ "$ready" != 1 ]; then
        echo 'Load balancer SQL check failed. Verify node names, ports, and HTTP readiness endpoints.' >&2
        podman logs "$RELAY_NAME" >&2 || true
        exit 1
    fi
elif ! podman exec "$RELAY_NAME" socat -u OPEN:/dev/null \
    "TCP:${TARGET_CONTAINER}:${SQL_PORT},connect-timeout=5"; then
    echo 'Relay cannot reach the CockroachDB SQL port inside the Podman network.' >&2
    podman logs "$RELAY_NAME" >&2 || true
    exit 1
fi
echo "Relay backend reachable; allocated server 127.0.0.1:$allocated_port."
echo "RELAY_PORT=$allocated_port"
# Keep the relay between the discovery connection and the forwarding session.
# Failed startup/probe/mapping still triggers cleanup above.
keep_relay=1
;;
hold)
podman container exists "$RELAY_NAME" || { echo 'This session relay is no longer running.' >&2; exit 1; }
relay_label=$(podman inspect --format '{{index .Config.Labels "io.indocommerce.role"}}' "$RELAY_NAME")
[ "$relay_label" = sql-relay ] || { echo 'Unexpected container label; refusing cleanup ownership.' >&2; exit 1; }
relay_started=1
echo "RELAY READY: SSH SQL forwarding session active (${RELAY_MODE:-socat})"
echo 'Now run: python manage.py check_cockroach --tables --diagnose'
echo "If an unexpected disconnection leaves the relay running, remove this session only: podman stop $RELAY_NAME"

# Wait in the shell builtin so a session signal can run cleanup promptly.
podman wait "$RELAY_NAME" >/dev/null &
wait "$!"
echo 'SQL relay stopped.' >&2
exit 1
;;
*) echo 'Unknown relay phase.' >&2; exit 1 ;;
esac
