# .bashrc

# Source global definitions
if [ -f /etc/bashrc ]; then
    . /etc/bashrc
fi

# User specific environment
if ! [[ "$PATH" =~ "$HOME/.local/bin:$HOME/bin:" ]]; then
    PATH="$HOME/.local/bin:$HOME/bin:$PATH"
fi
export PATH

# Uncomment the following line if you don't like systemctl's auto-paging feature:
# export SYSTEMD_PAGER=

# User specific aliases and functions
if [ -d ~/.bashrc.d ]; then
    for rc in ~/.bashrc.d/*; do
        if [ -f "$rc" ]; then
            . "$rc"
        fi
    done
fi
unset rc

# user config

# 加载全局私有环境变量
if [ -f ~/.config/secrets/env ]; then
    source ~/.config/secrets/env
fi

# starship
eval "$(starship init bash)"

# zoxide
eval "$(zoxide init bash)"

# uv
export UV_DEFAULT_INDEX="https://mirrors.aliyun.com/pypi/simple"

# mise
eval "$(/usr/bin/mise activate bash)"

# pnpm
export PNPM_HOME="/home/shaymin/.local/share/pnpm"
case ":$PATH:" in
*":$PNPM_HOME/bin:"*) ;;
*) export PATH="$PNPM_HOME/bin:$PATH" ;;
esac
# pnpm end

# yazi
function y() {
    local tmp="$(mktemp -t "yazi-cwd.XXXXXX")" cwd
    command yazi "$@" --cwd-file="$tmp"
    IFS= read -r -d '' cwd <"$tmp"
    [ "$cwd" != "$PWD" ] && [ -d "$cwd" ] && builtin cd -- "$cwd"
    command rm -f -- "$tmp"
}

# >>> conda initialize >>>
# !! Contents within this block are managed by 'conda init' !!
__conda_setup="$('/usr/bin/conda' 'shell.bash' 'hook' 2>/dev/null)"
if [ $? -eq 0 ]; then
    eval "$__conda_setup"
else
    if [ -f "/usr/etc/profile.d/conda.sh" ]; then
        . "/usr/etc/profile.d/conda.sh"
    else
        export PATH="/usr/bin:$PATH"
    fi
fi
unset __conda_setup
# <<< conda initialize <<<

# git status 快速复制文件名
gf() {
    local file
    file=$(git status --porcelain | sed 's/^...//' | fzf) &&
        printf "%s" "$file" | wl-copy &&
        echo "$file"
}

# alias dsh='npx @deepseek-ai/dsh@latest web'
alias psr='ps -eo pid,ppid,stat,%cpu,rss,etime,comm --sort=-rss | head -15'
alias psc='ps -eo pid,ppid,stat,%cpu,rss,etime,comm --sort=-%cpu | head -15'
