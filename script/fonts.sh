#!/usr/bin/env bash

# 系统字体（GTK / GNOME 系应用读取）
# fontconfig 的通用族别名在 stow/fontconfig/.config/fontconfig/fonts.conf
set -e

FONT_DIR="$HOME/.local/share/fonts"
COMIC_VERSION="3.5.1"
LXGW_VERSION="1.530"

for cmd in curl unzip tar fc-cache; do
    command -v "$cmd" >/dev/null 2>&1 || {
        echo "缺少命令：$cmd" >&2
        exit 1
    }
done

has_font() {
    fc-list 2>/dev/null | grep -qiF "$1"
}

install_comic_shanns() {
    if has_font "ComicShannsMono Nerd Font"; then
        echo "ComicShannsMono Nerd Font 已安装，跳过"
        return
    fi

    echo "安装 ComicShannsMono Nerd Font v${COMIC_VERSION}..."
    local zip="$TMP_DIR/ComicShannsMono.zip"
    curl -fL --retry 3 -o "$zip" \
        "https://github.com/ryanoasis/nerd-fonts/releases/download/v${COMIC_VERSION}/ComicShannsMono.zip"
    mkdir -p "$FONT_DIR/ComicShannsMono"
    unzip -oq "$zip" -d "$FONT_DIR/ComicShannsMono"
}

install_lxgw_wenkai() {
    if has_font "LXGW WenKai"; then
        echo "LXGW WenKai 已安装，跳过"
        return
    fi

    echo "安装 LXGW WenKai v${LXGW_VERSION}..."
    local tar="$TMP_DIR/lxgw-wenkai-v${LXGW_VERSION}.tar.gz"
    curl -fL --retry 3 -o "$tar" \
        "https://github.com/lxgw/LxgwWenKai/releases/download/v${LXGW_VERSION}/lxgw-wenkai-v${LXGW_VERSION}.tar.gz"
    mkdir -p "$FONT_DIR/lxgw-wenkai-v${LXGW_VERSION}"
    tar -xzf "$tar" -C "$FONT_DIR/lxgw-wenkai-v${LXGW_VERSION}" --strip-components=1
}

mkdir -p "$FONT_DIR"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

install_comic_shanns
install_lxgw_wenkai
fc-cache -f "$FONT_DIR"

if command -v gsettings >/dev/null 2>&1 && [[ -n ${DBUS_SESSION_BUS_ADDRESS:-} ]]; then
    gsettings set org.gnome.desktop.interface font-name 'ComicShannsMono Nerd Font Mono 11'
    gsettings set org.gnome.desktop.interface document-font-name 'ComicShannsMono Nerd Font Mono 12'
    gsettings set org.gnome.desktop.interface monospace-font-name 'ComicShannsMono Nerd Font Mono 11'
    gsettings set org.gnome.desktop.wm.preferences titlebar-font 'ComicShannsMono Nerd Font Mono Bold 11'
fi
