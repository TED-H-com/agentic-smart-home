#!/usr/bin/env bash
# Start a clean Core for one acceptance command. Never use the operator's HA.
set -euo pipefail
cd "$(dirname "$0")/../../.."
version=${CORE_VERSION:-2026.12.3}
case "$version" in
  2026.12.2|2026.12.3) ;;
  *) exit 2 ;;
esac
work=$(mktemp -d)
bridge=
container=
printer=
cleanup() {
  if [[ -n "$container" ]]; then docker rm -f "$container" >/dev/null; fi
  if [[ -n "$printer" ]]; then docker rm -f "$printer" >/dev/null; fi
  if [[ -n "$bridge" ]]; then docker network rm "$bridge" >/dev/null; fi
  rm -rf -- "$work"
}
trap cleanup EXIT
scripts/package-discovery.sh > "$work/discovery.zip"
unzip -q "$work/discovery.zip" -d "$work/config"
printf '%s\n' "$version" > "$work/config/.HA_VERSION"
cat > "$work/config/configuration.yaml" <<'YAML'
homeassistant: {}
frontend:
diagnostics:
config:
api:
onboarding:
conversation:
zeroconf:
YAML
bridge=$(docker network create --internal "discovery-test-${work##*/}")
printer=$(docker run -d --network "$bridge" --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" -e DISCOVERY_PRINTER_LAB=1 \
  -v "$PWD/candidates/haos_discovery/acceptance:/lab:ro" --entrypoint python3 \
  "ghcr.io/home-assistant/home-assistant:$version" /lab/printer.py)
container=$(docker run -d --rm --label agentic.discovery.lab=true --network "$bridge" --cap-drop ALL \
  --security-opt no-new-privileges --user "$(id -u):$(id -g)" -e HOME=/config \
  -v "$work/config:/config" --entrypoint python3 \
  "ghcr.io/home-assistant/home-assistant:$version" -m homeassistant --skip-pip --config /config)
address=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$container")
[[ "$address" =~ ^[0-9]+(\.[0-9]+){3}$ ]]
export DISCOVERY_TEST_CONTAINER="$container"
export DISCOVERY_TEST_URL="http://$address:8123"
for _ in {1..90}; do
  if curl --noproxy '*' -fs --max-time 2 "$DISCOVERY_TEST_URL/api/onboarding" | grep -q '"user"'; then
    echo "PASS: fresh Core $version ready on the isolated bridge"
    if (( $# )); then
      "$@" || { docker logs --tail 10 "$printer" >&2; exit 1; }
    fi
    exit 0
  fi
  sleep 1
done
docker logs --tail 30 "$container" >&2
exit 1
