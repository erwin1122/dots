local function git_sync_vault()
  local vault = vim.fn.expand '~/denkarium'

  local function run_git(args)
    local cmd = { 'git', '-C', vault }
    vim.list_extend(cmd, args)
    local result = vim.system(cmd, { text = true }):wait()
    local output = ((result.stdout or '') .. (result.stderr or '')):gsub('%s+$', '')
    return result.code, output
  end

  local code = run_git { 'rev-parse', '--is-inside-work-tree' }
  if code ~= 0 then
    vim.notify('Obsidian vault is not a git repository: ' .. vault, vim.log.levels.ERROR)
    return
  end

  local has_changes = false
  code, output = run_git { 'status', '--porcelain' }
  if code ~= 0 then
    vim.notify('Git sync failed while checking status:\n' .. output, vim.log.levels.ERROR)
    return
  end
  if output ~= '' then
    has_changes = true
    code, output = run_git { 'add', '-A' }
    if code ~= 0 then
      vim.notify('Git sync failed while staging changes:\n' .. output, vim.log.levels.ERROR)
      return
    end

    local msg = 'Vault sync ' .. os.date('%Y-%m-%d %H:%M')
    code, output = run_git { 'commit', '-m', msg }
    if code ~= 0 then
      vim.notify('Git sync failed while committing:\n' .. output, vim.log.levels.ERROR)
      return
    end
  end

  code, output = run_git { 'pull', '--rebase', '--autostash' }
  if code ~= 0 then
    vim.notify('Git sync failed while pulling:\n' .. output, vim.log.levels.ERROR)
    return
  end

  code, output = run_git { 'push' }
  if code ~= 0 then
    vim.notify('Git sync failed while pushing:\n' .. output, vim.log.levels.ERROR)
    return
  end

  if has_changes then
    vim.notify('Obsidian Git Sync complete: committed, pulled, and pushed.', vim.log.levels.INFO)
  else
    vim.notify('Obsidian Git Sync complete: pulled and pushed (no local changes).', vim.log.levels.INFO)
  end
end

local function preview_rename()
  local note = require('obsidian.api').current_note()
  if not note then
    vim.notify('Open an Obsidian note before previewing a rename.', vim.log.levels.WARN)
    return
  end

  vim.ui.input({ prompt = 'Rename note (dry run): ', default = note.id }, function(name)
    if not name or vim.trim(name) == '' then return end
    -- Disabling buffer updates is required too: apply=false alone still finalizes a rename.
    note:rename(name, { apply = false, update_buffers = false }, function(err, edit, meta)
      if err or not meta then return end
      local items = {}
      for _, change in ipairs(edit and edit.documentChanges or {}) do
        if change.textDocument then
          for _, replacement in ipairs(change.edits) do
            items[#items + 1] = {
              filename = vim.uri_to_fname(change.textDocument.uri),
              lnum = replacement.range.start.line + 1,
              col = replacement.range.start.character + 1,
              text = 'Replace reference with: ' .. replacement.newText,
            }
          end
        end
      end
      vim.fn.setqflist({}, ' ', { title = 'Obsidian rename preview (no changes applied)', items = items })
      vim.notify(('Rename preview: %s -> %s\n%d references; no files or buffers changed.')
        :format(meta.old_path, meta.new_path, meta.count), vim.log.levels.INFO)
      if #items > 0 then vim.cmd 'copen' end
    end)
  end)
end

return {
  {
    'obsidian-nvim/obsidian.nvim',
    version = 'v3.16.10',
    lazy = false,
    ft = 'markdown',
    dependencies = {
      'folke/snacks.nvim',
    },
    opts = {
      legacy_commands = false,
      footer = { enabled = false },
      ui = {
        enable = false,
        update_debounce = 200,
        max_file_length = 5000,
      },
      workspaces = {
        {
          name = 'Denkarium',
          path = '~/denkarium',
        },
      },
      notes_subdir = '00_inbox',
      new_notes_location = 'notes_subdir',
      note = { template = vim.NIL },
      note_id_func = function(title, dir)
        local base = title and title:lower():gsub('%s+', '-'):gsub('[^%w%-]', '') or ''
        if base == '' then base = tostring(os.time()) end
        -- Keep the existing slug format, but never reuse an existing note's filename.
        local id, suffix = base, 2
        while (dir / id):with_suffix('.md', true):exists() do
          id = base .. '-' .. suffix
          suffix = suffix + 1
        end
        return id
      end,
      daily_notes = {
        folder = '01_daily/2026',
        date_format = '%d_%m_%Y',
        default_tags = {},
        template = 'daily_template',
        workdays_only = false,
      },
      templates = {
        folder = 'templates',
        date_format = '%d_%m_%Y',
        time_format = '%H:%M',
        substitutions = {
          date = function(ctx, suffix)
            local date = require 'obsidian.date'
            local timestamp = os.time()
            local format = Obsidian.opts.templates.date_format
            local daily_dir = Obsidian.workspace.root / Obsidian.opts.daily_notes.folder
            -- New-from-template used ISO dates; daily notes and insertion used DD_MM_YYYY.
            if ctx.type == 'clone_template' then
              if daily_dir:is_parent_of(ctx.destination_path) then
                timestamp = os.time(assert(date.parse(ctx.destination_path.stem, 'DD_MM_YYYY')))
              else
                format = '%Y-%m-%d'
              end
            end
            return date.format(timestamp, suffix or format)
          end,
        },
      },
      attachments = {
        folder = 'assets',
      },
      picker = {
        name = 'snacks.picker',
      },
      search = {
        sort_by = 'modified',
        sort_reversed = true,
      },
      open_notes_in = 'current',
      completion = {
        -- Blink already enables its LSP source; obsidian-ls supplies completion natively.
        min_chars = 2,
      },
      frontmatter = {
        enabled = true,
        sort = { 'date', 'tags' },
        func = function(note)
          local out = vim.deepcopy(note.metadata or {})
          out.date = out.date or os.date '%Y-%m-%d'
          out.tags = note.tags or {}
          -- Do not add generated IDs/aliases; retain them when a template/note supplies them.
          out.id, out.aliases = nil, nil
          if note.has_frontmatter then
            local lines = {}
            for i = 2, (note.frontmatter_end_line or 1) - 1 do
              lines[#lines + 1] = (note.raw_contents or note.contents)[i]
            end
            local original = require('obsidian.frontmatter').parse(lines)
            out.id, out.aliases = original.id, original.aliases
          end
          return out
        end,
      },
      callbacks = {
        enter_note = function(note)
          -- The fork's embed renderer is independent of ui.enable; keep render-markdown in charge.
          require('obsidian.embed').detach(note.bufnr)
          vim.keymap.set('n', 'gf', function()
            return require('obsidian.api').cursor_link() and '<cmd>Obsidian follow_link<CR>' or 'gf'
          end, { buffer = note.bufnr, expr = true, desc = 'Obsidian: Follow link or file' })
          vim.keymap.set('n', '<leader>ox', function()
            -- Keep this binary; <leader>oc uses the configured full state cycle.
            require('obsidian.actions')._toggle_checkbox { ' ', 'x' }
          end, {
            buffer = note.bufnr,
            desc = 'Obsidian: Toggle checkbox checked/unchecked',
          })
        end,
      },
    },
    keys = {
      { '<leader>oo', '<cmd>Obsidian quick_switch<CR>', desc = 'Obsidian: Quick switch' },
      { '<leader>on', '<cmd>Obsidian new<CR>', desc = 'Obsidian: New note' },
      { '<leader>oN', '<cmd>Obsidian new_from_template<CR>', desc = 'Obsidian: New note from template' },
      { '<leader>os', '<cmd>Obsidian dailies -10 0<CR>', desc = 'Obsidian: Daily notes (last 10 days)' },
      { '<leader>oS', '<cmd>Obsidian search<CR>', desc = 'Obsidian: Search content' },
      { '<leader>ot', '<cmd>Obsidian today<CR>', desc = 'Obsidian: Today' },
      { '<leader>oy', '<cmd>Obsidian yesterday<CR>', desc = 'Obsidian: Yesterday' },
      { '<leader>om', '<cmd>Obsidian tomorrow<CR>', desc = 'Obsidian: Tomorrow' },
      { '<leader>ob', '<cmd>Obsidian backlinks<CR>', desc = 'Obsidian: Backlinks' },
      { '<leader>ol', '<cmd>Obsidian follow_link<CR>', desc = 'Obsidian: Follow link' },
      { '<leader>oL', '<cmd>Obsidian links<CR>', desc = 'Obsidian: Links in current note' },
      { '<leader>or', preview_rename, desc = 'Obsidian: Rename note (dry run)' },
      { '<leader>oR', '<cmd>Obsidian rename<CR>', desc = 'Obsidian: Rename note' },
      { '<leader>oT', '<cmd>Obsidian template<CR>', desc = 'Obsidian: Insert template' },
      { '<leader>oc', '<cmd>Obsidian toggle_checkbox<CR>', desc = 'Obsidian: Cycle checkbox state' },
      { '<leader>oO', '<cmd>Obsidian open<CR>', desc = 'Obsidian: Open in app' },
      { '<leader>og', git_sync_vault, desc = 'Obsidian: Git Sync' },
      { '<leader>oW', '<cmd>Obsidian workspace<CR>', desc = 'Obsidian: Switch workspace' },
      { '<leader>o#', '<cmd>Obsidian tags<CR>', desc = 'Obsidian: Find tags' },
      { '<leader>oP', '<cmd>Obsidian paste_img<CR>', desc = 'Obsidian: Paste image' },
      { '<leader>oa', '<cmd>Obsidian toc<CR>', desc = 'Obsidian: Table of contents' },
    },
  },
}
