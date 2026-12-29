#!/usr/bin/env bash
# Reproducible Debian package builder for DockVIT (dockvit_1.0.0_amd64.deb).
# Run on Ubuntu/Debian amd64: ./deployment/build_deb.sh

set -euo pipefail

PKG_NAME="dockvit"
VERSION="1.0.0"
ARCH="amd64"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_DIR="${ROOT_DIR}/deployment/pkg_root"
DEB_OUT="${ROOT_DIR}/${PKG_NAME}_${VERSION}_${ARCH}.deb"

rm -rf "$BUILD_DIR"
mkdir -p \
    "${BUILD_DIR}/DEBIAN" \
    "${BUILD_DIR}/opt/dockvit/app" \
    "${BUILD_DIR}/opt/dockvit/data" \
    "${BUILD_DIR}/opt/dockvit/reference/professor_scripts" \
    "${BUILD_DIR}/usr/bin" \
    "${BUILD_DIR}/lib/systemd/system" \
    "${BUILD_DIR}/usr/share/applications" \
    "${BUILD_DIR}/usr/share/icons/hicolor/scalable/apps" \
    "${BUILD_DIR}/etc/dockvit"

cp -r "${ROOT_DIR}/main.py" "${ROOT_DIR}/pyproject.toml" "${ROOT_DIR}/requirements.txt" \
    "${ROOT_DIR}/dockvit" "${ROOT_DIR}/scripts" \
    "${BUILD_DIR}/opt/dockvit/app/"

find "${BUILD_DIR}/opt/dockvit/app" -type d -name __pycache__ -prune -exec rm -rf {} +

cp -r "${ROOT_DIR}/reference/professor_scripts/"* "${BUILD_DIR}/opt/dockvit/reference/professor_scripts/"
chmod 0444 "${BUILD_DIR}/opt/dockvit/reference/professor_scripts/"*.sh
chmod 0755 "${BUILD_DIR}/opt/dockvit/app/scripts/"*.sh

cat > "${BUILD_DIR}/usr/bin/dockvit" <<'EOF'
#!/usr/bin/env bash
export DOCKVIT_ENV_FILE="${DOCKVIT_ENV_FILE:-/etc/dockvit/dockvit.env}"
exec /opt/dockvit/venv/bin/python3 /opt/dockvit/app/main.py "$@"
EOF
chmod 0755 "${BUILD_DIR}/usr/bin/dockvit"

cat > "${BUILD_DIR}/usr/bin/dockvit-agent" <<'EOF'
#!/usr/bin/env bash
export DOCKVIT_ENV_FILE="${DOCKVIT_ENV_FILE:-/etc/dockvit/dockvit.env}"
exec /opt/dockvit/venv/bin/python3 -m dockvit.agent "$@"
EOF
chmod 0755 "${BUILD_DIR}/usr/bin/dockvit-agent"

cp "${ROOT_DIR}/deployment/dockvit-agent.service" "${BUILD_DIR}/lib/systemd/system/dockvit-agent.service"
cp "${ROOT_DIR}/deployment/dockvit.desktop" "${BUILD_DIR}/usr/share/applications/dockvit.desktop"
cp "${ROOT_DIR}/dockvit/desktop/resources/icons/dockvit.svg" "${BUILD_DIR}/usr/share/icons/hicolor/scalable/apps/dockvit.svg"
cp "${ROOT_DIR}/.env.example" "${BUILD_DIR}/etc/dockvit/dockvit.env.example"

cat > "${BUILD_DIR}/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: admin
Priority: optional
Architecture: ${ARCH}
Depends: python3 (>= 3.11), python3-venv, docker.io | docker-ce,
 libegl1, libgl1, libglib2.0-0t64 | libglib2.0-0, libdbus-1-3, libfontconfig1, libfreetype6,
 libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0,
 libwayland-client0, libwayland-cursor0, libwayland-egl1
Maintainer: University Infrastructure Team <admin@vit.ac.in>
Description: DockVIT University Docker & NVIDIA H100 Management Controller
 PySide6 desktop application and independent systemd background agent
 for managing employee container requests, resource allocations, and
 NVIDIA H100 GPU workloads.
EOF

cat > "${BUILD_DIR}/DEBIAN/conffiles" <<'EOF'
/etc/dockvit/dockvit.env.example
EOF

cat > "${BUILD_DIR}/DEBIAN/postinst" <<'EOF'
#!/usr/bin/env bash
set -e
if ! getent group dockvit >/dev/null 2>&1; then
    groupadd --system dockvit
fi
mkdir -p /opt/dockvit/data /var/log/dockvit /run/dockvit
chown root:dockvit /opt/dockvit/data /var/log/dockvit
chmod 0750 /opt/dockvit/data /var/log/dockvit
if [ ! -f /etc/dockvit/dockvit.env ]; then
    cp /etc/dockvit/dockvit.env.example /etc/dockvit/dockvit.env
fi
# Holds the controller secret: readable by the dockvit group, writable only by root.
chown root:dockvit /etc/dockvit/dockvit.env
chmod 0640 /etc/dockvit/dockvit.env
# Give the installing administrator access, unless someone already manages the group.
if [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != "root" ] \
    && [ -z "$(getent group dockvit | cut -d: -f4)" ]; then
    usermod -aG dockvit "$SUDO_USER"
    echo "Added $SUDO_USER to the dockvit group. Log out and back in before opening DockVIT."
fi
if [ ! -d /opt/dockvit/venv ]; then
    python3 -m venv /opt/dockvit/venv
fi
/opt/dockvit/venv/bin/pip install --no-cache-dir -r /opt/dockvit/app/requirements.txt
systemctl daemon-reload || true
systemctl enable dockvit-agent.service || true
systemctl restart dockvit-agent.service || true
EOF
chmod 0755 "${BUILD_DIR}/DEBIAN/postinst"

cat > "${BUILD_DIR}/DEBIAN/prerm" <<'EOF'
#!/usr/bin/env bash
set -e
if [ "$1" = "remove" ]; then
    systemctl stop dockvit-agent.service || true
    systemctl disable dockvit-agent.service || true
fi
EOF
chmod 0755 "${BUILD_DIR}/DEBIAN/prerm"

dpkg-deb --root-owner-group --build "$BUILD_DIR" "$DEB_OUT"
echo "Built Debian package: $DEB_OUT"
