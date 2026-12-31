-- Permit line breaks inside plain inline paths without changing visible text.
-- Run only for LaTeX/PDF. Other code and attributed spans keep Pandoc's writer.
local escaped = {
  ['\\'] = '\\textbackslash{}', ['{'] = '\\{', ['}'] = '\\}',
  ['$'] = '\\$', ['&'] = '\\&', ['#'] = '\\#', ['%'] = '\\%',
  ['_'] = '\\_', ['^'] = '\\textasciicircum{}', ['~'] = '\\textasciitilde{}',
}
local separators = {['/'] = true, ['\\'] = true, ['.'] = true, ['_'] = true, ['-'] = true}

function Code(element)
  if FORMAT ~= 'latex' or element.identifier ~= '' or #element.classes > 0
      or #element.attributes > 0 or element.text:find('%s')
      or not (element.text:find('/', 1, true) or element.text:find('\\', 1, true)) then
    return nil
  end
  local parts = {}
  -- Bytewise traversal preserves UTF-8 bytes; only ASCII characters are replaced.
  for character in element.text:gmatch('.') do
    parts[#parts + 1] = escaped[character] or character
    if separators[character] then
      parts[#parts + 1] = '\\allowbreak{}'
    end
  end
  return pandoc.RawInline('latex', '\\texttt{' .. table.concat(parts) .. '}')
end
