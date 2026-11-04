local M = {}

local commands = {
  h = '2<C-w><', l = '2<C-w>>',
  j = '<C-w>-', k = '<C-w>+',
  H = '10<C-w><', L = '10<C-w>>',
  J = '5<C-w>-', K = '5<C-w>+',
  ['='] = '<C-w>=',
}

-- Read keys directly so global and buffer-local mappings never need replacing.
function M.start()
  local target = vim.api.nvim_get_current_win()
  if vim.api.nvim_win_get_config(target).relative ~= '' then
    vim.notify('Resize mode requires a split window', vim.log.levels.INFO)
    return
  end

  local hint = vim.api.nvim_create_buf(false, true)
  vim.bo[hint].bufhidden = 'wipe'
  vim.api.nvim_buf_set_lines(hint, 0, -1, false, {
    ' RESIZE | h/l: width | j/k: height | Shift: x5',
    ' =: equalize | Esc / Ctrl+c / q: exit',
  })
  -- Keep the hint inside the target split as its dimensions change.
  local function hint_layout()
    local height = math.min(2, vim.api.nvim_win_get_height(target))
    return {
      relative = 'win',
      win = target,
      row = vim.api.nvim_win_get_height(target) - height,
      col = 0,
      width = math.min(46, vim.api.nvim_win_get_width(target)),
      height = height,
    }
  end
  local popup = vim.api.nvim_open_win(hint, false, vim.tbl_extend('force', hint_layout(), {
    style = 'minimal',
    border = 'none',
    focusable = false,
    noautocmd = true,
    zindex = 200,
  }))
  vim.wo[popup].winhighlight = 'Normal:StatusLine'

  -- Always remove the hint, including when Ctrl+c interrupts getcharstr().
  local ok, err = pcall(function()
    while vim.api.nvim_win_is_valid(target) and vim.api.nvim_get_current_win() == target do
      vim.api.nvim_win_set_config(popup, hint_layout())
      vim.cmd.redraw()
      local read_ok, key = pcall(vim.fn.getcharstr)
      if not read_ok then
        local message = tostring(key)
        if message:find('Vim:Interrupt', 1, true) or message:find('Keyboard interrupt', 1, true) then
          break
        end
        error(key)
      end
      local command = commands[key]
      -- Exit keys and unsupported keys are consumed, never inserted into the file.
      if not command then
        break
      end
      if not vim.api.nvim_win_is_valid(target) or vim.api.nvim_get_current_win() ~= target then
        break
      end
      vim.cmd.normal { args = { vim.api.nvim_replace_termcodes(command, true, false, true) }, bang = true }
    end
  end)

  if vim.api.nvim_win_is_valid(popup) then
    vim.api.nvim_win_close(popup, true)
  elseif vim.api.nvim_buf_is_valid(hint) then
    vim.api.nvim_buf_delete(hint, { force = true })
  end
  vim.cmd.redraw()
  if not ok then
    vim.notify(tostring(err), vim.log.levels.ERROR)
  end
end

return M
