#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

NIX_BUILD_PACKAGES="gnumake gcc13 cmake curl.dev wxGTK32 pkg-config gtk3 libnotify gsettings-desktop-schemas shared-mime-info gdk-pixbuf git bash"

install_nix_frontend_wrapper() {
	local bin="${SCRIPT_DIR}/Release-Linux/ConverterFrontend.bin"
	local wrapper="${SCRIPT_DIR}/Release-Linux/ConverterFrontend"

	if [ -f "$wrapper" ] && file -b "$wrapper" | grep -q '^ELF'; then
		mv -f "$wrapper" "$bin"
	fi
	[ -f "$bin" ] || return 0

	# shellcheck disable=SC2016
	cat >"$wrapper" <<EOF
#!/usr/bin/env bash
export GSETTINGS_SCHEMAS_PATH='${GSETTINGS_SCHEMAS_PATH:-}'
export GDK_PIXBUF_MODULE_FILE='${GDK_PIXBUF_MODULE_FILE:-}'
export XDG_DATA_DIRS='${XDG_DATA_DIRS:-}'
unset GTK_IM_MODULE
exec '${bin}' "\$@"
EOF
	chmod +x "$wrapper"
}

build() {
	cmake -H. -Bbuild &&
	cmake --build build -- -j"${JOBS:-40}"
	if [ -n "${IN_NIX_SHELL:-}" ]; then
		install_nix_frontend_wrapper
	fi
}

if [ -n "${IN_NIX_SHELL:-}" ]; then
	build
	exit 0
fi

if command -v nix-shell >/dev/null 2>&1; then
	if command -v nixos-version >/dev/null 2>&1 || ! command -v g++ >/dev/null 2>&1; then
		exec nix-shell -p ${NIX_BUILD_PACKAGES} --run \
			"cd '${SCRIPT_DIR}' && IN_NIX_SHELL=1 JOBS=${JOBS:-40} bash build_linux.sh"
	fi
fi

build
