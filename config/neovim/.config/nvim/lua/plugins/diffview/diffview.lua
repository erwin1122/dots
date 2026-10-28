-- Git file navigation around Neovim's native diff mode.
-- Options and default mappings: :help diffview-config and :help diffview-defaults
-- https://github.com/sindrets/diffview.nvim#configuration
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
      win_config = { position = 'left', width = 35 },
    },
    file_history_panel = {
      win_config = { position = 'bottom', height = 16 },
    },
    -- Do not remap native ]c/[c, do/dp, or window navigation. Use g? for plugin keys.
    keymaps = { disable_defaults = false },
  },
}
