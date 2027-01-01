-- Neovim on Omarchy: runs after Omarchy's LazyVim, so what is here wins. Keys that LazyVim uses for
-- menus (<leader>w, q and e) are left to it.

local opt = vim.opt
opt.relativenumber = true
opt.clipboard = "unnamedplus"
opt.undofile = true
opt.expandtab = true
opt.shiftwidth = 4
opt.tabstop = 4
opt.wrap = false
opt.scrolloff = 8
opt.list = true
opt.listchars = { tab = "» ", trail = "·", nbsp = "␣" }

local map = vim.keymap.set
map("v", "J", ":m '>+1<CR>gv=gv", { desc = "Move selection down" })
map("v", "K", ":m '<-2<CR>gv=gv", { desc = "Move selection up" })

-- Two-space indent for languages that conventionally use it.
vim.api.nvim_create_autocmd("FileType", {
  pattern = { "lua", "yaml", "json", "javascript", "typescript", "html", "css", "terraform", "hcl" },
  callback = function() vim.opt_local.shiftwidth = 2; vim.opt_local.tabstop = 2 end,
})
