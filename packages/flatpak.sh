#!/usr/bin/env bash

# 更新
sudo flatpak upgrade -y

# localsend
flatpak install flathub org.localsend.localsend_app -y

# jellyfin desktop
flatpak install flathub org.jellyfin.JellyfinDesktop -y

# tauonmb
flatpak install flathub com.github.taiko2k.tauonmb -y
flatpak override --user --filesystem=/srv/media/music/ com.github.taiko2k.tauonmb
flatpak override --user --filesystem=~/Music/ com.github.taiko2k.tauonmb

# Obsidian
flatpak install flathub md.obsidian.Obsidian -y
