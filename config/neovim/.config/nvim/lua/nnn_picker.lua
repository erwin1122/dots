local M = {}
local active

-- Keep one picker, and retain the invoking window rather than the last focused one.
function M.open()
  if active and vim.api.nvim_win_is_valid(active.win) then
    vim.api.nvim_set_current_win(active.win)
    vim.cmd.startinsert()
    return
  end
  if vim.fn.executable 'nnn' ~= 1 then
    vim.notify('nnn is not installed', vim.log.levels.ERROR)
    return
  end

  local target = vim.api.nvim_get_current_win()
  local name = vim.api.nvim_buf_get_name(0)
  local cwd = name ~= '' and vim.bo.buftype == '' and vim.fn.fnamemodify(name, ':h') or vim.fn.getcwd()
  local selection = vim.fn.tempname()
  local fd = assert(vim.uv.fs_open(selection, 'w', 384))
  vim.uv.fs_close(fd)

  local height = math.max(5, math.floor(vim.o.lines / 3))
  vim.cmd('botright ' .. height .. 'new')
  local state = { win = vim.api.nvim_get_current_win(), buf = vim.api.nvim_get_current_buf() }
  active = state
  vim.bo[state.buf].bufhidden = 'wipe'
  vim.bo[state.buf].swapfile = false
  vim.wo[state.win].number = false
  vim.wo[state.win].relativenumber = false
  -- Quickfix can influence split sizing. Finalize this window before creating its PTY.
  vim.wo[state.win].winfixheight = false
  vim.api.nvim_win_set_height(state.win, height)
  vim.cmd.redraw()

  local function finish(code)
    local paths = {}
    local file = io.open(selection, 'rb')
    if file then
      for path in file:read('*a'):gmatch('[^%z]+') do
        paths[#paths + 1] = path
      end
      file:close()
    end
    vim.fn.delete(selection)
    if active == state then
      active = nil
    end
    if vim.api.nvim_buf_is_valid(state.buf) then
      vim.api.nvim_buf_delete(state.buf, { force = true })
    end
    if not vim.api.nvim_win_is_valid(target) then
      if #paths > 0 then
        vim.notify('nnn: original window was closed; selection not opened', vim.log.levels.WARN)
      end
      return
    end
    vim.api.nvim_set_current_win(target)
    -- nnn's picker returns 1 when quit without a selection.
    if code ~= 0 then
      if code ~= 1 then
        vim.notify('nnn exited with status ' .. code, vim.log.levels.WARN)
      end
      return
    end
    -- :edit keeps Neovim's unsaved-buffer protection; never force replacement.
    if paths[1] then
      local ok, err = pcall(vim.cmd.edit, { args = { paths[1] } })
      if not ok then
        vim.notify(err, vim.log.levels.ERROR)
        return
      end
      for i = 2, #paths do
        vim.fn.bufadd(paths[i])
      end
    end
  end

  -- Isolate shell opener/quit-cd/session settings; return NUL-delimited paths only.
  local preview_started = false
  local job = vim.fn.jobstart({ 'nnn', '-dHAo', '-0', '-p', selection, cwd }, {
    term = true,
    env = { NNN_OPTS = '', NNN_TMPFILE = '', NNN_OPENER = '', NNN_FIFO = '', NNN_PLUG = '' },
    -- Enable native preview once nnn starts drawing; never remap user input.
    on_stdout = function(channel, data)
      if not preview_started and table.concat(data, '') ~= '' then
        preview_started = true
        vim.fn.chansend(channel, 'P')
      end
    end,
    on_exit = function(_, code)
      vim.schedule(function()
        finish(code)
      end)
    end,
  })
  if job <= 0 then
    finish(job)
    return
  end
  vim.cmd.startinsert()
end

return M
