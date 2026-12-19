# Setup

```bash
# dotfiles的位置很重要，不能改到其他位置，否则脚本会出问题。
git clone https://github.com/shaymin5/my_fedora_config.git ~/dotfiles
cd ~/dotfiles
bash ./bootstrap.sh
```

# > [!IMPORTANT]
务必看一看backups/READMD.md的内容
需检查option按需安装内容

# Optional
install.sh用于安装各种其他工具

# 说明

- 解决网络问题，通过usb或无线方式拿到网络代理软件的安装包
```bash
sudo dnf install /path/to/package_name.rpm
```

- ssh key生成以后连接到github
```bash
cat ~/.ssh/id_ed25519.pub
# 复制结果填到gihub后建立连接
ssh -T git@github.com
```

# 提醒
- steam第一次打开会静默下载一些东西，桌面没有反应，让人以为没正常打开。建议用命令行打开，可以看到下载情况。

# build-stow-config

把 `~/.config` 下已有的应用配置搬进本仓库的 `stow/` 目录，交给 stow 管理（自动移动目录并创建软链接），并按 `stow/` 目录的当前内容自动同步 `script/stow.sh` 的 `packages` 列表。

- **在哪运行**：任意目录都可以，直接运行命令，不需要先 `cd ~/dotfiles`，也不需要 `sudo`。
- **命令位置**：`~/.local/bin/build-stow-config`（由 `stow/system_script` 包提供，需保证 `~/.local/bin` 在 `PATH` 中）。

```bash
# 用法：一次可以传一个或多个应用名
build-stow-config <app1> [app2] ...

# 例如：把 ~/.config/kitty 和 ~/.config/yazi 纳入 stow 管理
build-stow-config kitty yazi
```

行为说明：
- 只处理 `~/.config/<app>`。会把该目录移动到 `~/dotfiles/stow/<app>/.config/<app>`，然后执行 stow，在 `~/.config/<app>` 创建指向 dotfiles 的软链接。
- 每次命令运行结束时，都会按 `~/dotfiles/stow/` 下现有的子目录按字母顺序重写 `script/stow.sh` 的 `packages` 列表（忽略 README 这类非目录文件），不需要手动维护；手动增删 `stow/` 里的应用目录后跑一次命令即可同步。
- `~/.config/<app>` 不存在、已经是软链接（已由 stow 管理），或目标目录已存在时会跳过，不会覆盖已有内容。
- 像 `mihomo-party` 这种只把单个文件放进 `stow/<app>/...` 的 package 需要手动维护：`build-stow-config mihomo-party` 会因为目标目录已存在而跳过，不会搬动整个 `~/.config/mihomo-party`。如果应用把软链接覆盖成了普通文件，删掉该文件后执行 `stow --dir ~/dotfiles/stow -t ~ mihomo-party` 重新建立链接即可。
- 只适用于 `~/.config` 下的配置；像 `~/.bashrc` 这类不在 `.config` 里的配置需要手动处理。
- 可运行 `build-stow-config --help` 查看简要用法。





