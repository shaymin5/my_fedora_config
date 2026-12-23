-- 在 lua/config/keymaps.lua 文件中添加以下内容
local run_python = require("utils.run_python")

-- <leader>fy = 复制绝对路径到剪贴板
vim.keymap.set("n", "<leader>fy", function()
    local path = vim.fn.expand("%:p")
    vim.fn.setreg("+", path) -- + 是系统剪贴板
    vim.notify("已复制: " .. path, vim.log.levels.INFO)
end, { desc = "复制当前文件绝对路径" })

-- 运行 Python 文件
vim.keymap.set("n", "<leader>rr", function()
    run_python.run_python_file()
end, { desc = "运行当前 Python 文件" })

-- 复制运行 Python 文件的命令到剪贴板
vim.keymap.set("n", "<leader>ru", function()
    run_python.copy_python_run_command()
end, { desc = "复制运行 Python 的命令" })

-- 打开 Python 终端（查看历史，不会运行新命令）
vim.keymap.set("n", "<leader>rt", function()
    run_python.focus_terminal()
end, { desc = "打开 Python 终端（查看历史）" })

-- keymap.lua
local term_utils = require("utils.terminal")

-- Normal / Insert mode: 打开/切换终端
vim.keymap.set({ "n", "i" }, "<C-_>", function()
    term_utils.toggle_project_terminal()
end, { desc = "Toggle terminal at project root" })

vim.keymap.set({ "n", "i" }, "<C-/>", function()
    term_utils.toggle_project_terminal()
end, { desc = "Toggle terminal at project root" })

-- Terminal mode: 关闭终端
vim.keymap.set("t", "<C-_>", "<C-\\><C-n>:q<CR>", { desc = "Close terminal" })
vim.keymap.set("t", "<C-/>", "<C-\\><C-n>:q<CR>", { desc = "Close terminal" })

--终端切Normal
vim.keymap.set("t", "<Esc>", [[<C-\><C-n>]], { noremap = true })

-- 快速复制当前工作目录到系统剪贴板
vim.keymap.set("n", "<leader>cd", function()
    local cwd = vim.fn.getcwd()
    vim.fn.setreg("+", cwd)
    print("已复制项目目录: " .. cwd)
end, { desc = "复制当前项目目录路径" })

-- 按空格+r键替换当前选中文本
vim.keymap.set("v", "<leader>r", function()
    vim.cmd("normal! y")
    local text = vim.fn.getreg('"')
    text = vim.fn.escape(text, [[\/.*$^~[]])
    vim.fn.feedkeys(":%s/" .. text .. "/", "n")
end, { desc = "Replace substitute visual selection" })

-- 前进后退：Ctrl-I 后退，Ctrl-O 前进（显式映射 <C-i> 以与 ufo 的 <Tab>(折叠) 区分，需终端支持 CSI u）
vim.keymap.set("n", "<C-i>", "<C-o>")
vim.keymap.set("n", "<C-o>", "<C-i>")
