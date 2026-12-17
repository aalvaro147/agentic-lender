/* WEB-41: CSV files (RFC 4180) for spreadsheet use. No React. */

// A cell is quoted when it holds a comma, a quote or a line break; quotes are doubled
function cell(value) {
  if (value === null || value === undefined) return ''
  const text = String(value)
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}

// rows: arrays of cell values, the first one being the header. Lines end with CRLF.
export function toCsv(rows) {
  return rows.map((row) => row.map(cell).join(',')).join('\r\n') + '\r\n'
}

// Text typed by people (such as a borrower name) is never read as a formula by a
// spreadsheet: a leading = + - @ or tab is prefixed with an apostrophe (CSV injection).
export function csvText(value) {
  if (value === null || value === undefined) return null
  const text = String(value)
  return /^[=+\-@\t\r]/.test(text) ? `'${text}` : text
}

// Plain numbers for spreadsheets: cents -> euros with 2 decimals, bps -> percent
export const csvEuros = (minorUnits) =>
  Number.isInteger(minorUnits) ? (minorUnits / 100).toFixed(2) : null
export const csvPercent = (bps) => (Number.isInteger(bps) ? (bps / 100).toFixed(2) : null)

// Starts a download of the text as a .csv file. The byte order mark makes Excel read
// the file as UTF-8, so accented names and the euro sign show correctly.
export function downloadCsv(filename, text) {
  const blob = new Blob(['\uFEFF', text], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.append(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
