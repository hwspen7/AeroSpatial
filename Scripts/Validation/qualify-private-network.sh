#!/usr/bin/env bash
# Exclusive point-to-point fixture. No default route or real device.
set -euo pipefail
interpreter="${1:?Pass a local Python interpreter}"
archive="${2:?Pass the original pinned optical archive}"
source_name="aero-source-$$"
observer_name="aero-view-$$"
source_link="aerop$$"
observer_link="aerov$$"
created_source=
created_observer=
created_link=
cleanup() {
  if [[ -n "$created_link" ]]; then
    sudo -n ip link delete "$source_link" 2>/dev/null || true
  fi
  if [[ -n "$created_observer" ]]; then
    sudo -n ip netns delete "$observer_name"
  fi
  if [[ -n "$created_source" ]]; then
    sudo -n ip netns delete "$source_name"
  fi
}
trap cleanup EXIT
sudo -n ip netns add "$source_name"
created_source=1
sudo -n ip netns add "$observer_name"
created_observer=1
sudo -n ip link add "$source_link" type veth peer name "$observer_link"
created_link=1
sudo -n ip link set "$observer_link" netns "$observer_name"
sudo -n ip link set "$source_link" netns "$source_name"
created_link=
sudo -n ip -n "$source_name" address add 198.18.0.1/30 dev "$source_link"
sudo -n ip -n "$observer_name" address add 198.18.0.2/30 dev "$observer_link"
sudo -n ip -n "$source_name" link set "$source_link" up
sudo -n ip -n "$observer_name" link set "$observer_link" up
# The observer enters via its local relay; its own unicast address is routed
# through loopback even when the relay then forwards over the virtual cable.
sudo -n ip -n "$observer_name" link set lo up
sudo -n ip -n "$observer_name" route get 198.18.0.2
sudo -n ip -n "$source_name" route get 198.18.0.2
sudo -n ip -n "$observer_name" route get 198.18.0.1
sudo -n ip netns exec "$observer_name" env "PYTHONPATH=$PWD" PYTHONDONTWRITEBYTECODE=1 \
  "$interpreter" -m aerospatial_tools.Validation.audit_gate external-network \
  --recorded-archive "$archive" --source-network-namespace "/run/netns/$source_name"
