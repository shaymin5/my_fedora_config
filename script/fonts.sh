#!/usr/bin/env bash

# 系统字体（GTK / GNOME 系应用读取）
# fontconfig 的通用族别名在 stow/fontconfig/.config/fontconfig/fonts.conf
set -e

if command -v gsettings >/dev/null 2>&1 && [[ -n ${DBUS_SESSION_BUS_ADDRESS:-} ]]; then
    gsettings set org.gnome.desktop.interface font-name 'ComicShannsMono Nerd Font Mono 11'
    gsettings set org.gnome.desktop.interface document-font-name 'ComicShannsMono Nerd Font Mono 12'
    gsettings set org.gnome.desktop.interface monospace-font-name 'ComicShannsMono Nerd Font Mono 11'
    gsettings set org.gnome.desktop.wm.preferences titlebar-font 'ComicShannsMono Nerd Font Mono Bold 11'
fi
