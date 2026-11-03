-- Git file navigation around Neovim's native diff mode.
-- Options and default mappings: :help diffview-config and :help diffview-defaults
-- https://github.com/sindrets/diffview.nvim#configuration

-- Track actual code-window focus per normal comparison, not per history view.
local navigation = {}
local function is_comparison(view)
  return view and view.class:name() == 'DiffView'
end

local function comparison_command(command)
  local view = require('diffview.lib').get_current_view()
  if not is_comparison(view) then
    return false
  end
  local target = view.cur_layout:get_main_win().id
  local remembered = navigation[view] and navigation[view].win
  for _, win in ipairs(view.cur_layout.windows) do
    if win.id == remembered and vim.api.nvim_win_is_valid(win.id) then
      target = win.id
      break
    end
  end
  if vim.wo.diff then
    target = vim.api.nvim_get_current_win()
  end
  if target and vim.api.nvim_win_is_valid(target) and vim.wo[target].diff then
    -- win_call restores panel focus; native diff mode synchronizes folds and scrolling.
    vim.api.nvim_win_call(target, function()
      vim.cmd.normal { args = { tostring(vim.v.count1) .. command }, bang = true }
    end)
  end
  return true
end

local function next_change()
  if not comparison_command(']c') then
    vim.cmd.cnext()
  end
end

local function previous_change()
  if not comparison_command('[c') then
    vim.cmd.cprevious()
  end
end

-- Panel focus must not determine the code windows' next wrap state.
local function toggle_diff_wrap()
  local wrap
  if vim.wo.diff then
    wrap = not vim.wo.wrap
  end
  for _, win in ipairs(vim.api.nvim_tabpage_list_wins(0)) do
    if vim.wo[win].diff then
      if wrap == nil then
        wrap = not vim.wo[win].wrap
      end
      vim.wo[win].wrap = wrap
    end
  end
end

return {
  'sindrets/diffview.nvim',
  cmd = { 'DiffviewOpen', 'DiffviewClose', 'DiffviewFileHistory', 'DiffviewToggleFiles', 'DiffviewFocusFiles', 'DiffviewRefresh' },
  keys = {
    { '<leader>gd', '<cmd>DiffviewOpen<CR>', desc = 'Diff view' },
    {
      '<leader>gh',
      function()
        -- In Neogit's special buffer there is no current file: show repository history.
        local file = vim.api.nvim_buf_get_name(0)
        local path = vim.bo.buftype == '' and file ~= '' and (' ' .. vim.fn.fnameescape(file)) or ''
        vim.cmd('DiffviewFileHistory' .. path)
      end,
      desc = 'File/repository history',
    },
  },
  opts = {
    -- Reuse the central WSL Git bridge, including its path translations.
    git_cmd = { 'git' },
    -- Keep native diff highlighting and omit binary file comparisons.
    diff_binaries = false,
    enhanced_diff_hl = false,
    -- Reuse the already installed icon provider and show discoverable help hints.
    use_icons = true,
    show_help_hints = true,
    -- Refresh the view when staging changes the Git index.
    watch_index = true,
    hooks = {
      view_opened = function(view)
        if not is_comparison(view) then
          return
        end
        local state = {}
        navigation[view] = state
        state.autocmd = vim.api.nvim_create_autocmd('WinEnter', {
          desc = 'Remember the last code window of this Diffview comparison',
          callback = function()
            if vim.api.nvim_get_current_tabpage() == view.tabpage and vim.wo.diff then
              state.win = vim.api.nvim_get_current_win()
            end
          end,
        })
      end,
      view_closed = function(view)
        local state = navigation[view]
        if state then
          vim.api.nvim_del_autocmd(state.autocmd)
          navigation[view] = nil
        end
      end,
      diff_buf_win_enter = function()
        -- Apply to each revision/worktree window, including after switching files.
        vim.wo.wrap = false
        vim.wo.foldtext = 'foldtext()'
        vim.opt_local.fillchars:append { diff = '~' }
        if is_comparison(require('diffview.lib').get_current_view()) then
          -- Show all code on each new file; zM can still collapse unchanged context.
          vim.wo.foldlevel = 99
        end
      end,
    },
    view = {
      default = {
        -- Two side-by-side buffers. Labels distinguish index, working tree and revisions.
        layout = 'diff2_horizontal',
        disable_diagnostics = false,
        winbar_info = true,
      },
      merge_tool = {
        -- Separate ours/result/theirs buffers for conflicts; do not guess which side wins.
        layout = 'diff3_horizontal',
        disable_diagnostics = true,
        winbar_info = true,
      },
      file_history = {
        layout = 'diff2_horizontal',
        disable_diagnostics = false,
        winbar_info = true,
      },
    },
    file_panel = {
      listing_style = 'tree',
      tree_options = { flatten_dirs = true, folder_statuses = 'only_folded' },
      win_config = {
        position = 'left',
        width = 35,
        -- A window-local header stays visible while the file list scrolls.
        win_opts = { winbar = "%{%v:lua.require'diffview_stats'.winbar()%}" },
      },
    },
    file_history_panel = {
      win_config = { position = 'bottom', height = 16 },
    },
    -- History retains quickfix navigation and its native commit-fold bindings.
    keymaps = {
      disable_defaults = false,
      view = {
        { 'n', '<leader>n', next_change, { desc = 'Next change / history quickfix next' } },
        { 'n', '<leader>p', previous_change, { desc = 'Previous change / history quickfix previous' } },
        {
          'n',
          '<leader>tw',
          toggle_diff_wrap,
          { desc = 'Toggle [W]rap in all diff windows' },
        },
      },
      file_panel = {
        { 'n', '<leader>n', next_change, { desc = 'Next change in diff code' } },
        { 'n', '<leader>p', previous_change, { desc = 'Previous change in diff code' } },
        { 'n', ']c', next_change, { desc = 'Next change in diff code' } },
        { 'n', '[c', previous_change, { desc = 'Previous change in diff code' } },
        { 'n', '<leader>zR', function() comparison_command('zR') end, { desc = 'Open all code folds' } },
        { 'n', '<leader>zM', function() comparison_command('zM') end, { desc = 'Close all code folds' } },
        { 'n', '<leader>tw', toggle_diff_wrap, { desc = 'Toggle [W]rap in all diff windows' } },
      },
      file_history_panel = {
        { 'n', '<leader>tw', toggle_diff_wrap, { desc = 'Toggle [W]rap in all diff windows' } },
      },
    },
  },
}
