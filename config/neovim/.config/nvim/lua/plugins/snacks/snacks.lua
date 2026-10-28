return {
  {
    'folke/snacks.nvim',
    priority = 1000,
    lazy = false,
    dependencies = {
      { 'nvim-tree/nvim-web-devicons', enabled = vim.g.have_nerd_font },
    },
    opts = {
      picker = {
        enabled = true,
        ui_select = true,
        auto_close = true,
        jump = { close = true },
        -- ivy_split makes a real bottom split; "main" would preview over the editor.
        layout = { preset = 'ivy_split', preview = 'preview' },
        config = function(opts)
          -- Replace integration/select layouts, including their item-count sizing callbacks.
          local preview = opts.source ~= 'select' and (type(opts.layout) ~= 'table' or opts.layout.preview ~= false)
          opts.layout = {
            preset = 'ivy_split',
            preview = preview and 'preview' or false,
            -- This is the real split height: borders and input fit inside, like nnn.
            layout = { height = math.max(5, math.floor(vim.o.lines / 3)) },
          }
        end,
        win = {
          input = { keys = { ['<C-q>'] = { 'qflist', mode = { 'i', 'n' } } } },
          list = { keys = { ['<C-q>'] = 'qflist' } },
        },
        sources = {
          files = { cmd = 'rg' },
          buffers = { nofile = true },
          recent = {
            config = function(opts)
              opts.filter.paths = {}
            end,
          },
          select = { layout = { preset = 'ivy_split', preview = false } },
          lsp_references = { include_current = true, auto_confirm = false },
          -- Keep variables/constants too, not just Snacks' default symbol kinds.
          lsp_symbols = {
            config = function(opts)
              opts.filter = { default = true }
            end,
          },
          lsp_workspace_symbols = {
            config = function(opts)
              opts.filter = { default = true }
            end,
          },
        },
      },
    },
    config = function(_, opts)
      require('snacks').setup(opts)
      local picker = Snacks.picker

      vim.keymap.set('n', '<leader>sh', picker.help, { desc = '[S]earch [H]elp' })
      vim.keymap.set('n', '<leader>sk', picker.keymaps, { desc = '[S]earch [K]eymaps' })
      vim.keymap.set('n', '<leader>sf', picker.files, { desc = '[S]earch [F]iles' })
      vim.keymap.set('n', '<leader>sF', function()
        -- Override the finder's .git exclusion only for the all-files picker.
        picker.files { hidden = true, ignored = true, args = { '--glob', '**' } }
      end, { desc = '[S]earch [F]iles (all)' })
      vim.keymap.set('n', '<leader>ss', picker.pickers, { desc = '[S]earch [S]elect source' })
      vim.keymap.set('n', '<leader>sw', function()
        -- Literal substring search, matching the previous current-word search.
        picker.grep { search = vim.fn.expand '<cword>', live = false, regex = false }
      end, { desc = '[S]earch current [W]ord' })
      vim.keymap.set('n', '<leader>sg', picker.grep, { desc = '[S]earch by [G]rep' })
      vim.keymap.set('n', '<leader>sd', picker.diagnostics, { desc = '[S]earch [D]iagnostics' })
      vim.keymap.set('n', '<leader>sr', picker.resume, { desc = '[S]earch [R]esume' })
      vim.keymap.set('n', '<leader>s.', picker.recent, { desc = '[S]earch Recent Files ("." for repeat)' })
      vim.keymap.set('n', '<leader><leader>', picker.buffers, { desc = '[ ] Find existing buffers' })
      vim.keymap.set('n', '<leader>/', picker.lines, { desc = '[/] Fuzzily search in current buffer' })
      vim.keymap.set('n', '<leader>s/', function()
        picker.grep_buffers { title = 'Live Grep in Open Files' }
      end, { desc = '[S]earch [/] in Open Files' })
      vim.keymap.set('n', '<leader>sc', function()
        picker.files { cwd = '~/dotfiles', hidden = true, ignored = false, exclude = { '.git' } }
      end, { desc = '[S]earch [C]onfig' })

      vim.keymap.set('n', '<leader>sS', picker.smart, { desc = '[S]earch [S]mart files' })
      vim.keymap.set('n', '<leader>sm', picker.marks, { desc = '[S]earch [M]arks' })
      vim.keymap.set('n', '<leader>s"', picker.registers, { desc = '[S]earch ["] Registers' })
      vim.keymap.set('n', '<leader>sj', picker.jumps, { desc = '[S]earch [J]umps' })
      vim.keymap.set('n', '<leader>su', picker.undo, { desc = '[S]earch [U]ndo history' })
      vim.keymap.set('n', '<leader>sq', picker.qflist, { desc = '[S]earch [Q]uickfix list' })
      vim.keymap.set('n', '<leader>sl', picker.loclist, { desc = '[S]earch [L]ocation list' })
      vim.keymap.set('n', '<leader>s:', picker.command_history, { desc = '[S]earch [:] Command history' })
      vim.keymap.set('n', '<leader>sC', picker.commands, { desc = '[S]earch [C]ommands' })
      vim.keymap.set('n', '<leader>sD', picker.diagnostics_buffer, { desc = '[S]earch buffer [D]iagnostics' })

      -- Keep the existing Neogit/Diffview shortcuts under <leader>g untouched.
      vim.keymap.set('n', '<leader>sGl', picker.git_log, { desc = 'Git [L]og' })
      vim.keymap.set('n', '<leader>sGf', picker.git_log_file, { desc = 'Git [F]ile history' })
      vim.keymap.set('n', '<leader>sGL', picker.git_log_line, { desc = 'Git [L]ine history' })
      vim.keymap.set('n', '<leader>sGd', picker.git_diff, { desc = 'Git [D]iff hunks' })
      vim.keymap.set('n', '<leader>sGs', picker.git_status, { desc = 'Git [S]tatus' })
      vim.keymap.set('n', '<leader>sGb', picker.git_branches, { desc = 'Git [B]ranches' })
      vim.keymap.set('n', '<leader>sGt', picker.git_files, { desc = 'Git [T]racked files' })
    end,
  },
}
