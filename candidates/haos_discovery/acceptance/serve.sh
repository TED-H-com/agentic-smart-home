#!/usr/bin/env bash
# Start a clean Core for one acceptance command. Never use the operator's HA.
set -euo pipefail
cd "$(dirname "$0")/../../.."
version=${CORE_VERSION:-2026.12.4}
case "$version" in
  2026.12.2|2026.12.3|2026.12.4) ;;
  *) exit 2 ;;
esac
work=$(mktemp -d)
bridge=
container=
printer=
cleanup() {
  local result=$?
  for id in "$container" "$printer"; do
    if [[ -n "$id" ]]; then docker rm -f "$id" >/dev/null || result=1; fi
  done
  if [[ -n "$bridge" ]]; then docker network rm "$bridge" >/dev/null || result=1; fi
  rm -rf -- "$work" || result=1
  exit "$result"
}
trap cleanup EXIT
scripts/package-discovery.sh > "$work/discovery.zip"
unzip -q "$work/discovery.zip" -d "$work/config"
printf '%s\n' "$version" > "$work/config/.HA_VERSION"
cat > "$work/config/configuration.yaml" <<'YAML'
homeassistant: {}
automation: !include automations.yaml
demo:
history:
recorder:
frontend:
diagnostics:
config:
api:
onboarding:
conversation:
assist_pipeline:
zeroconf:
backup:
YAML
echo "[]" > "$work/config/automations.yaml"
bridge=$(docker network create --internal "discovery-test-${work##*/}")
printer=$(docker run -d --network "$bridge" --cap-drop ALL --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" -e DISCOVERY_PRINTER_LAB=1 \
  -v "$PWD/candidates/haos_discovery/acceptance:/lab:ro" --entrypoint python3 \
  "ghcr.io/home-assistant/home-assistant:$version" /lab/printer.py)
container=$(docker run -d --label agentic.discovery.lab=true --network "$bridge" --cap-drop ALL \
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
      docker logs "$container" > "$work/core.log" 2>&1
      if grep -Eq 'ERROR .*\[(custom_components.agentic_discovery|homeassistant.components.(radio_browser|ipp))[] .]' "$work/core.log"; then
        echo "Core logged a discovery, printer or radio setup error" >&2
        exit 1
      fi
      echo "PASS: no discovery, IPP or radio setup errors"
    fi
    exit 0
  fi
  sleep 1
done
docker logs --tail 30 "$container" >&2
exit 1
