#!/usr/bin/env bash

# 更新
sudo dnf upgrade -y

# Nvidia
# sudo dnf install kernel-devel-matched kernel-headers
# sudo dnf config-manager addrepo --from-repofile=https://developer.download.nvidia.com/compute/cuda/repos/${distro}/${arch}/cuda-${distro}.repo
# sudo dnf clean expire-cache
sudo dnf install cuda-drivers -y
sudo dnf install akmod-nvidia -y

# option
# keyd，改键位软件，按需安装
sudo dnf install keyd -y
# docker
# sudo dnf config-manager addrepo --from-repofile https://download.docker.com/linux/fedora/docker-ce.repo -y
# sudo dnf install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin -y

# niri 桌面配套装备
sudo dnf install niri fuzzel kitty swaybg -y

# stow
sudo dnf install stow -y

# 输入法
sudo dnf install fcitx5 fcitx5-autostart fcitx5-configtool fcitx5-rime fcitx5-chinese-addons -y

# chrome
sudo dnf install google-chrome-stable -y

# steam
sudo dnf install steam -y

# noctalia
# sudo dnf install noctalia-shell -y
sudo dnf install noctalia -y

# jellyfin
sudo dnf install jellyfin -y
sudo systemctl enable --now jellyfin

# celluloid
sudo dnf install celluloid -y

# sqlite
sudo dnf install sqlite sqlite-devel -y

# bsdtar
sudo dnf install bsdtar -y

# syncthing
sudo dnf install syncthing -y
systemctl --user enable --now syncthing.service
