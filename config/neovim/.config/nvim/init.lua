-- See `:help mapleader`
vim.g.mapleader = ' '
vim.g.maplocalleader = ' '

vim.g.have_nerd_font = true

-- Oracle source exports use object-specific suffixes; SQL syntax defaults to Oracle.
-- Register before plugins so regular files and Diffview revisions share detection.
local oracle_extensions = {}
for _, extension in ipairs {
  'sql', 'pls', 'plsql',
  'prc', 'fnc', 'trg',
  'pks', 'pkb', 'pck', 'spc', 'bdy',
  'tps', 'tpb', 'vw',
} do
  oracle_extensions[extension] = 'sql'
  oracle_extensions[extension:upper()] = 'sql'
end
vim.filetype.add { extension = oracle_extensions }
-- XAML uses XML syntax, including in historical Diffview buffers.
vim.filetype.add { extension = { xaml = 'xml', XAML = 'xml' } }

vim.o.number = true
vim.o.relativenumber = true
vim.o.mouse = 'a'
vim.o.showmode = false
vim.opt.guicursor = 'a:block,i:ver25'

vim.schedule(function()
  vim.o.clipboard = 'unnamedplus'
end)

vim.o.breakindent = true
vim.opt.expandtab = true
vim.opt.tabstop = 4
vim.opt.shiftwidth = 2
vim.o.undofile = true
-- Use disk-change checks instead of swap files; undo history is not crash recovery.
vim.o.swapfile = false
vim.o.autoread = true
vim.o.ignorecase = true
vim.o.smartcase = true
vim.o.signcolumn = 'yes'
vim.o.updatetime = 250
vim.o.timeoutlen = 300
vim.o.splitright = true
vim.o.splitbelow = true
-- Anchor the editor's top when panels open; Neovim may move a clipped cursor.
vim.o.splitkeep = 'topline'

vim.opt.conceallevel = 2
vim.opt.concealcursor = 'nc'

vim.opt.fillchars = { fold = ' ', eob = '~' }
vim.opt.foldmethod = 'indent'
vim.opt.foldenable = false
vim.opt.foldlevel = 99
vim.g.markdown_folding = 1

vim.o.list = true
vim.opt.listchars = { tab = '» ', trail = '·', nbsp = '␣' }
vim.o.inccommand = 'split'
vim.o.cursorline = true
vim.o.scrolloff = 10
vim.o.confirm = true

vim.keymap.set('n', '<Esc>', '<cmd>nohlsearch<CR>')
vim.keymap.set('n', '<leader>q', vim.diagnostic.setloclist, { desc = 'Open diagnostic [Q]uickfix list' })

local function change_cwd(path)
  if not path or path == '' then
    return
  end
  vim.cmd.cd(vim.fn.fnameescape(path))
  vim.notify('CWD: ' .. vim.fn.getcwd())
end

local cwd_history = { vim.fn.getcwd() }

local function push_cwd()
  local current = vim.fn.getcwd()
  local last = cwd_history[#cwd_history]
  if current ~= last then
    table.insert(cwd_history, current)
  end
end

local function pop_cwd()
  push_cwd()
  if #cwd_history <= 1 then
    vim.notify('No previous directory in history', vim.log.levels.WARN)
    return
  end
  table.remove(cwd_history)
  change_cwd(cwd_history[#cwd_history])
end

vim.keymap.set('n', '<leader>dc', function()
  push_cwd()
  local buf_name = vim.api.nvim_buf_get_name(0)
  local buf_dir = vim.fn.fnamemodify(buf_name, ':p:h')
  if buf_dir == '' then
    vim.notify('No file path in current buffer', vim.log.levels.WARN)
    return
  end
  change_cwd(buf_dir)
end, { desc = '[D]irectory: [C]hange from buffer' })

vim.keymap.set('n', '<leader>dr', function()
  push_cwd()
  local root = vim.fs.root(0, { '.git' })
  if not root then
    vim.notify('No git root found from current buffer', vim.log.levels.WARN)
    return
  end
  change_cwd(root)
end, { desc = '[D]irectory: Change to project [R]oot' })

vim.keymap.set('n', '<leader>dp', function()
  vim.notify('CWD: ' .. vim.fn.getcwd())
end, { desc = '[D]irectory: [P]rint current path' })

vim.keymap.set('n', '<leader>df', function()
  Snacks.picker.files {
    title = 'Pick file to set CWD',
    cmd = 'rg',
    hidden = true,
    ignored = true,
    -- Include .git too: this picker has always searched all files.
    args = { '--glob', '**' },
    confirm = function(picker, item)
      local file = Snacks.picker.util.path(item)
      if not file then
        return
      end
      picker:close()
      push_cwd()
      change_cwd(vim.fn.fnamemodify(file, ':p:h'))
    end,
  }
end, { desc = '[D]irectory: Change from [F]ile picker' })

vim.keymap.set('n', '<leader>dh', function()
  push_cwd()
  change_cwd(vim.fn.expand '~')
end, { desc = '[D]irectory: Change to [H]ome' })

vim.keymap.set('n', '<leader>dd', function()
  push_cwd()
  change_cwd(vim.fn.expand '~/dotfiles')
end, { desc = '[D]irectory: Change to [D]otfiles' })

vim.keymap.set('n', '<leader>do', function()
  push_cwd()
  change_cwd(vim.fn.expand '~/denkarium')
end, { desc = '[D]irectory: Change to [O]bsidian (denkarium)' })

vim.keymap.set('n', '<leader>db', pop_cwd, { desc = '[D]irectory: [B]ack to previous' })

vim.keymap.set('t', '<Esc><Esc>', '<C-\\><C-n>', { desc = 'Exit terminal mode' })
vim.keymap.set('n', 'J', 'mzJ`z')
vim.keymap.set('n', '<C-d>', '<C-d>zz')
vim.keymap.set('n', '<C-u>', '<C-u>zz')
vim.keymap.set('i', '<C-c>', '<Esc>')
vim.keymap.set('v', 'J', ":m '>+1<CR>gv=gv")
vim.keymap.set('v', 'K', ":m '<-2<CR>gv=gv")

vim.keymap.set('n', '<C-h>', '<C-w><C-h>', { desc = 'Move focus to the left window' })
vim.keymap.set('n', '<C-l>', '<C-w><C-l>', { desc = 'Move focus to the right window' })
vim.keymap.set('n', '<C-j>', '<C-w><C-j>', { desc = 'Move focus to the lower window' })
vim.keymap.set('n', '<C-k>', '<C-w><C-k>', { desc = 'Move focus to the upper window' })

vim.keymap.set('n', '<leader>wr', function()
  require('window_resize').start()
end, { desc = '[R]esize mode' })
vim.keymap.set('n', '<leader>wU', '<C-w>r', { desc = 'Rotate windows downwards/rightwards' })
vim.keymap.set('n', '<leader>wR', '<C-w>R', { desc = 'Rotate windows upwards/leftwards' })
vim.keymap.set('n', '<leader>wq', '<C-w>q', { desc = 'Quit the window' })
vim.keymap.set('n', '<leader>wQ', '<cmd>tabclose<CR>', { desc = 'Close the tab page' })
vim.keymap.set('n', '<leader>wv', '<C-w>v', { desc = 'Split window vertically' })
vim.keymap.set('n', '<leader>wh', '<C-w>s', { desc = 'Split window horizontally' })
vim.keymap.set('n', '<leader>ww', 'gt', { desc = 'Switch tab forward' })
vim.keymap.set('n', '<leader>wW', 'gT', { desc = 'Switch tab backward' })
vim.keymap.set('n', '<leader>wT', '<C-w>T', { desc = 'Move the current window to a new tab page' })
vim.keymap.set('n', '<leader>wH', '<C-w>H', { desc = 'Move window to the left' })
vim.keymap.set('n', '<leader>wJ', '<C-w>J', { desc = 'Move window to the bottom' })
vim.keymap.set('n', '<leader>wK', '<C-w>K', { desc = 'Move window to the top' })
vim.keymap.set('n', '<leader>wL', '<C-w>L', { desc = 'Move window to the right' })
vim.keymap.set('n', '<leader>wu', '<C-w><', { desc = 'Decrease width' })
vim.keymap.set('n', '<leader>wi', '<C-w>>', { desc = 'Increase width' })
vim.keymap.set('n', '<leader>wo', '<C-w>-', { desc = 'Decrease height' })
vim.keymap.set('n', '<leader>wp', '<C-w>+', { desc = 'Increase height' })
vim.keymap.set('n', '<leader>wO', '<C-w>o', { desc = 'Close other windows' })
vim.keymap.set('n', '<leader>w=', '<C-w>=', { desc = 'Equalize window sizes' })
vim.keymap.set('n', '<leader>wm', '<C-w>|', { desc = 'Maximize window width' })
vim.keymap.set('n', '<leader>wM', '<C-w>_', { desc = 'Maximize window height' })
vim.keymap.set('n', '<leader>wx', '<C-w>x', { desc = 'Exchange windows' })
vim.keymap.set('n', '<leader>wt', '<C-w>t', { desc = 'Go to top-left window' })
vim.keymap.set('n', '<leader>wb', '<C-w>b', { desc = 'Go to bottom-right window' })
vim.keymap.set('n', '<leader>wn', '<C-w>n', { desc = 'Create new window' })
vim.keymap.set('n', '<leader>n', '<cmd>cnext<CR>', { desc = 'Quickfix next' })
vim.keymap.set('n', '<leader>p', '<cmd>cprevious<CR>', { desc = 'Quickfix previous' })
vim.keymap.set('n', '<leader>e', function()
  require('nnn_picker').open()
end, { desc = '[E]xplorer (nnn)' })

-- Soft wrapping is window-local and does not change the file's line breaks.
vim.keymap.set('n', '<leader>tw', function()
  vim.wo.wrap = not vim.wo.wrap
end, { desc = 'Toggle [W]rap' })

-- Hide diagnostic decorations for this buffer without stopping language servers.
vim.keymap.set('n', '<leader>td', function()
  local filter = { bufnr = vim.api.nvim_get_current_buf() }
  vim.diagnostic.enable(not vim.diagnostic.is_enabled(filter), filter)
end, { desc = 'Toggle [D]iagnostics' })

-- Display toggles affect this window only and preserve language/character settings.
vim.keymap.set('n', '<leader>ts', function()
  vim.wo.spell = not vim.wo.spell
end, { desc = 'Toggle [S]pell' })
vim.keymap.set('n', '<leader>tl', function()
  vim.wo.list = not vim.wo.list
end, { desc = 'Toggle [L]ist chars (whitespace)' })

vim.api.nvim_create_autocmd('TextYankPost', {
  desc = 'Highlight when yanking (copying) text',
  group = vim.api.nvim_create_augroup('dotfiles-highlight-yank', { clear = true }),
  callback = function()
    vim.hl.on_yank()
  end,
})

local file_reload_group = vim.api.nvim_create_augroup('dotfiles-file-reload', { clear = true })
vim.api.nvim_create_autocmd({ 'FocusGained', 'BufEnter' }, {
  desc = 'Check for external changes without discarding modified buffers',
  group = file_reload_group,
  -- Allow reload events to reach renderers and the notification below.
  nested = true,
  callback = function()
    -- Keep Neovim's native conflict handling; never force :edit! or override FileChangedShell.
    vim.cmd 'checktime'
  end,
})
vim.api.nvim_create_autocmd('FileChangedShellPost', {
  desc = 'Report externally changed files after native reload or conflict handling',
  group = file_reload_group,
  callback = function(event)
    local name = vim.fn.fnamemodify(vim.api.nvim_buf_get_name(event.buf), ':~:.')
    vim.schedule(function()
      vim.notify('External file change: ' .. name, vim.log.levels.INFO)
    end)
  end,
})

vim.api.nvim_create_autocmd('BufWinEnter', {
  desc = 'Keep quickfix full-width at the shared bottom-panel height',
  group = vim.api.nvim_create_augroup('dotfiles-quickfix-panel', { clear = true }),
  pattern = 'quickfix',
  callback = function(event)
    local win = vim.api.nvim_get_current_win()
    local info = vim.fn.getwininfo(win)[1]
    if not info or info.quickfix ~= 1 then
      return
    end
    vim.wo[win].wrap = false
    -- Location lists also stay unwrapped, but keep their window-local placement.
    if info.loclist == 1 then
      return
    end
    -- :copen finishes its own sizing after BufWinEnter, including on reopen.
    vim.schedule(function()
      if not vim.api.nvim_win_is_valid(win) or vim.api.nvim_win_get_buf(win) ~= event.buf then
        return
      end
      vim.api.nvim_win_call(win, function()
        vim.cmd 'wincmd J'
        vim.api.nvim_win_set_height(win, math.max(5, math.floor(vim.o.lines / 3)))
      end)
    end)
  end,
})

-- Muss vor lazy.nvim laufen: Plugins registrieren ihre Treesitter-Direktiven
-- beim Laden, der Shim muss also vorher aktiv sein.
require 'compat.treesitter_directives'

local lazypath = vim.fn.stdpath 'data' .. '/lazy/lazy.nvim'
if not (vim.uv or vim.loop).fs_stat(lazypath) then
  local lazyrepo = 'https://github.com/folke/lazy.nvim.git'
  local out = vim.fn.system { 'git', 'clone', '--filter=blob:none', '--branch=stable', lazyrepo, lazypath }
  if vim.v.shell_error ~= 0 then
    error('Error cloning lazy.nvim:\n' .. out)
  end
end

local rtp = vim.opt.rtp
rtp:prepend(lazypath)

require('lazy').setup({
  { import = 'plugins' },
}, {
  ui = {
    icons = vim.g.have_nerd_font and {} or {
      cmd = '⌘',
      config = '🛠',
      event = '📅',
      ft = '📂',
      init = '⚙',
      keys = '🗝',
      plugin = '🔌',
      runtime = '💻',
      require = '🌙',
      source = '📄',
      start = '🚀',
      task = '📌',
      lazy = '💤 ',
    },
  },
})

vim.api.nvim_create_autocmd('User', {
  pattern = 'VeryLazy',
  callback = function()
    local ok, wk = pcall(require, 'which-key')
    if not ok then
      return
    end

    wk.add {
      { '<leader>w', group = '[W]indow navigation' },
      { '<leader>s', group = '[S]earch' },
      { '<leader>sG', group = '[S]earch [G]it' },
      { '<leader>d', group = '[D]irectory' },
      { '<leader>t', group = '[T]oggle' },
      { '<leader>g', group = 'Neogit' },
      { '<leader>h', group = 'Git [H]unk', mode = { 'n', 'v' } },
      { '<leader>o', group = 'Obsidian' },
      { '<leader>a', group = 'AI' },
    }
  end,
})

-- vim: ts=2 sts=2 sw=2 et
