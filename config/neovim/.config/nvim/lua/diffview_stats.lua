local M = {}

-- Read the displayed entry, not the panel cursor; keep statistics outside scrollable text.
function M.winbar()
  local view = require('diffview.lib').get_current_view()
  local file = view and view.cur_entry
  if not file then
    return ' Keine Datei angezeigt'
  end
  local stats = file.stats
  if stats and stats.additions ~= nil and stats.deletions ~= nil then
    return string.format(
      ' %%#DiffviewFilePanelInsertions#+%d%%*  %%#DiffviewFilePanelDeletions#-%d%%* Zeilen',
      stats.additions,
      stats.deletions
    )
  end
  -- Binary/untracked files may not have numstat data; don't present missing data as zero.
  return ' Keine Zeilenstatistik'
end

return M
