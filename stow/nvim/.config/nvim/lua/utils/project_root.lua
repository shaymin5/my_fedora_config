-- lua/utils/project_root.lua
-- 处理经由软链接目录（如 stow 管理的 ~/.config/opencode）访问时的项目根目录判定。
--
-- Neovim 0.12 会把 cwd、文件路径规范化为真实路径（symlink target）。
-- 例如在 ~/.config/opencode 启动时，uv.cwd() 是
-- ~/dotfiles/stow/opencode/.config/opencode，LazyVim 默认向上找 .git 会命中
-- ~/dotfiles，导致根目录变成整个 dotfiles 仓库。
--
-- 这里根据启动时保留的逻辑路径（$PWD / vim.v.argv）识别出软链接的边界，
-- 把根目录限制在该边界内；普通真实目录保持默认行为不变。

local M = {}

local function normalize(path)
    if not path or path == "" then
        return nil
    end
    path = vim.fs.normalize(path)
    if #path > 1 then
        path = path:gsub("/+$", "")
    end
    return path
end

local function realpath(path)
    if not path or path == "" then
        return nil
    end
    return normalize(vim.uv.fs_realpath(path))
end

local function is_symlink(path)
    local ok, stat = pcall(vim.uv.fs_lstat, path)
    return ok and stat ~= nil and stat.type == "link"
end

---@param path string
---@param parent string
---@return boolean
function M.is_within(path, parent)
    path = normalize(path)
    parent = normalize(parent)
    if not path or not parent then
        return false
    end
    if path == parent then
        return true
    end
    if parent == "/" then
        return path:sub(1, 1) == "/"
    end
    return path:sub(1, #parent + 1) == parent .. "/"
end

-- canonical_path -> logical_path：记录启动时经由软链接访问到的路径
local logical_paths = {}

local function record_logical(logical)
    logical = normalize(logical)
    if not logical or logical:sub(1, 1) ~= "/" then
        return
    end
    local canonical = realpath(logical)
    if canonical and canonical ~= logical then
        logical_paths[canonical] = logical
    end
end

--- 根据规范化后的真实路径，找回经由软链接访问时的逻辑路径
---@param canonical string
---@return string|nil
local function logical_for(canonical)
    canonical = normalize(canonical)
    if not canonical then
        return nil
    end
    if logical_paths[canonical] then
        return logical_paths[canonical]
    end
    local best_canonical, best_logical
    for c, l in pairs(logical_paths) do
        if M.is_within(canonical, c) and (not best_canonical or #c > #best_canonical) then
            best_canonical, best_logical = c, l
        end
    end
    if best_canonical then
        return normalize(best_logical .. canonical:sub(#best_canonical + 1))
    end
    return nil
end

--- 若路径是通过软链接目录访问的，返回该软链接所指目录的真实路径（边界）；否则返回 nil
---@param canonical string
---@return string|nil
local function boundary_for(canonical)
    canonical = normalize(canonical)
    if not canonical then
        return nil
    end
    local logical = logical_for(canonical)
    if not logical or logical == canonical then
        return nil
    end
    local candidate = logical
    while candidate and candidate ~= "/" and candidate ~= "" do
        if is_symlink(candidate) then
            local target = realpath(candidate)
            if target then
                return target
            end
        end
        local parent = normalize(vim.fs.dirname(candidate))
        if not parent or parent == candidate then
            break
        end
        candidate = parent
    end
    return nil
end

-- 启动参数中以软链接目录打开时对应的边界目录
local startup_dir_boundaries = {}

local function init()
    local pwd = normalize(vim.env.PWD)
    local cwd = normalize(vim.uv.cwd())
    -- 仅当 $PWD 指向的就是当前工作目录时才信任它
    if pwd and cwd and realpath(pwd) == cwd then
        record_logical(pwd)
        local base = pwd
        for i, arg in ipairs(vim.v.argv or {}) do
            if i > 1 and arg ~= "" and arg:sub(1, 1) ~= "-" and arg:sub(1, 1) ~= "+" then
                local abs = arg
                if arg:sub(1, 1) ~= "/" then
                    abs = base .. "/" .. arg
                end
                record_logical(abs)
                local logical = normalize(abs)
                local stat = logical and vim.uv.fs_stat(logical)
                if stat and stat.type == "directory" then
                    local boundary = boundary_for(realpath(logical))
                    if boundary then
                        startup_dir_boundaries[#startup_dir_boundaries + 1] = boundary
                    end
                end
            end
        end
    end
end

init()

--- 当前工作目录对应的软链接边界（真实路径），无则返回 nil
---@return string|nil
function M.boundary_for_cwd()
    return boundary_for(vim.uv.cwd())
end

--- 指定 buffer（默认当前 buffer）对应的软链接边界（真实路径），无则返回 nil
---@param buf? integer
---@return string|nil
function M.boundary(buf)
    if buf == nil then
        buf = 0
    end
    local name = vim.api.nvim_buf_get_name(buf)
    if name == "" then
        if #startup_dir_boundaries > 0 then
            return startup_dir_boundaries[1]
        end
        return boundary_for(vim.uv.cwd())
    end
    return boundary_for(realpath(name) or normalize(name))
end

--- 供 vim.g.root_spec 使用的 lsp 探测：有边界时过滤掉边界之外的根（如 ~/dotfiles）
---@param buf integer
---@return string[]
function M.detect_lsp(buf)
    local roots = require("lazyvim.util.root").detectors.lsp(buf) or {}
    local boundary = M.boundary(buf)
    if not boundary then
        return roots
    end
    return vim.tbl_filter(function(p)
        return M.is_within(realpath(p) or normalize(p), boundary)
    end, roots)
end

--- 供 vim.g.root_spec 使用的标记探测：有边界时不越过边界向上查找
---@param buf integer
---@param patterns string[]|string
---@return string[]
function M.detect_pattern(buf, patterns)
    local boundary = M.boundary(buf)
    if not boundary then
        return require("lazyvim.util.root").detectors.pattern(buf, patterns)
    end
    patterns = type(patterns) == "string" and { patterns } or patterns
    local name = vim.api.nvim_buf_get_name(buf)
    local start = (name ~= "" and realpath(name)) or normalize(vim.uv.cwd())
    if not start or not M.is_within(start, boundary) then
        return {}
    end
    local stop = normalize(vim.fs.dirname(boundary))
    local pattern = vim.fs.find(function(entry)
        for _, p in ipairs(patterns) do
            if entry == p then
                return true
            end
            if p:sub(1, 1) == "*" and entry:find(vim.pesc(p:sub(2)) .. "$") then
                return true
            end
        end
        return false
    end, { path = start, upward = true, stop = stop == "/" and nil or stop })[1]
    return pattern and { normalize(vim.fs.dirname(pattern)) } or {}
end

--- 供 vim.g.root_spec 使用：边界内没有命中标记时，以边界目录作为根
---@param buf integer
---@return string[]
function M.detect_boundary(buf)
    local boundary = M.boundary(buf)
    return boundary and { boundary } or {}
end

local function git_toplevel()
    local out = vim.fn.system({ "git", "rev-parse", "--show-toplevel" })
    if vim.v.shell_error == 0 then
        return normalize(vim.trim(out))
    end
    return nil
end

--- 终端 / Python 运行使用的项目根目录：
--- 普通目录沿用 git 根（没有则 cwd）；软链接目录不越过软链接边界向上取 git 根
---@return string
function M.get_project_root()
    local git_root = git_toplevel()
    local boundary = M.boundary_for_cwd()
    if boundary then
        if git_root and M.is_within(git_root, boundary) then
            return git_root
        end
        return boundary
    end
    return git_root or vim.fn.getcwd()
end

return M
