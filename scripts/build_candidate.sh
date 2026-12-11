#!/usr/bin/env bash
set -euo pipefail

arch=${1:?Specify the Home Assistant architecture}
platform=${2:?Specify the Docker platform}

case "$arch:$platform" in
  amd64:linux/amd64|aarch64:linux/arm64) ;;
  *) echo "Unsupported architecture/platform: $arch:$platform" >&2; exit 2 ;;
esac

base=$(awk -v arch="$arch:" '$1 == arch { print $2 }' openclaw_assistant/build.yaml)
version=$(sed -n 's/^version: "\([^"]*\)"$/\1/p' openclaw_assistant/config.yaml)
[[ "$base" == "ghcr.io/home-assistant/${arch}-base-debian:"* && "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+-[0-9]+$ ]] || {
  echo "Invalid build base or add-on version in metadata" >&2
  exit 1
}

docker buildx build --load --platform "$platform" \
  --build-arg "BUILD_FROM=$base" --build-arg "BUILD_VERSION=$version" \
  --tag openclaw-candidate openclaw_assistant
