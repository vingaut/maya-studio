#!/usr/bin/env bash
# Construit un .deb à partir de l'arborescence onedir.
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION="$(.venv/bin/python -c 'import maya_studio; print(maya_studio.__version__)')"
./packaging/build-onedir.sh

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$STAGE/DEBIAN" \
         "$STAGE/opt/maya-studio" \
         "$STAGE/usr/bin" \
         "$STAGE/usr/share/applications" \
         "$STAGE/usr/lib/systemd/user"

cp -a dist/maya-studio/. "$STAGE/opt/maya-studio/"
ln -s /opt/maya-studio/maya-studio "$STAGE/usr/bin/maya-studio"
cp packaging/maya-studio.desktop "$STAGE/usr/share/applications/"
cp packaging/maya-studio.service "$STAGE/usr/lib/systemd/user/"
chmod 0644 "$STAGE/usr/share/applications/maya-studio.desktop" "$STAGE/usr/lib/systemd/user/maya-studio.service"

cat > "$STAGE/DEBIAN/control" <<EOF
Package: maya-studio
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: Vincent <vingaut@users.noreply.github.com>
Description: Bootstrap et interface de lancement pour Project Maya
 Detection du materiel, clone du depot, toolchain CUDA, choix et
 telechargement du modele, configuration, demarrage et /health.
EOF

dpkg-deb --root-owner-group --build "$STAGE" "dist/maya-studio_${VERSION}_amd64.deb"
echo "Paquet : $(pwd)/dist/maya-studio_${VERSION}_amd64.deb"
