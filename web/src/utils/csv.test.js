/* WEB-41: CSV text and download */

import { describe, it, expect, vi, afterEach } from 'vitest'
import { csvEuros, csvPercent, csvText, downloadCsv, toCsv } from './csv'

describe('toCsv', () => {
  it('joins cells with commas and ends every line with CRLF', () => {
    expect(
      toCsv([
        ['ID', 'Value'],
        ['A', 1],
      ]),
    ).toBe('ID,Value\r\nA,1\r\n')
  })

  it('quotes cells with a comma, quote or line break and doubles the quotes', () => {
    expect(toCsv([['Doyle, Patrick', 'say "hi"', 'two\nlines']])).toBe(
      '"Doyle, Patrick","say ""hi""","two\nlines"\r\n',
    )
  })

  it('writes a missing value as an empty cell, never 0', () => {
    expect(toCsv([['A', null, undefined, 0]])).toBe('A,,,0\r\n')
  })
})

describe('csvText (CSV injection)', () => {
  it('prefixes text that a spreadsheet would read as a formula', () => {
    expect(csvText('=HYPERLINK("x")')).toBe('\'=HYPERLINK("x")')
    expect(csvText('+353')).toBe("'+353")
    expect(csvText('@SUM')).toBe("'@SUM")
    expect(csvText('-1')).toBe("'-1")
  })

  it('leaves ordinary names alone and keeps missing values missing', () => {
    expect(csvText("Ciar\u00E1n O'Neill")).toBe("Ciar\u00E1n O'Neill")
    expect(csvText(null)).toBeNull()
  })
})

describe('csvEuros and csvPercent', () => {
  it('turn cents into euros and bps into percent, with 2 decimals', () => {
    expect(csvEuros(153642)).toBe('1536.42')
    expect(csvEuros(-12647)).toBe('-126.47')
    expect(csvPercent(9278)).toBe('92.78')
    expect(csvPercent(350)).toBe('3.50')
  })

  it('return null for a missing value', () => {
    expect(csvEuros(null)).toBeNull()
    expect(csvPercent(undefined)).toBeNull()
  })
})

describe('downloadCsv', () => {
  afterEach(() => vi.restoreAllMocks())

  it('downloads the text as a UTF-8 .csv file with a byte order mark', async () => {
    const created = []
    URL.createObjectURL = vi.fn((blob) => {
      created.push(blob)
      return 'blob:test'
    })
    URL.revokeObjectURL = vi.fn()
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
      expect(this.download).toBe('results.csv')
      expect(this.href).toBe('blob:test')
    })

    downloadCsv('results.csv', 'A,B\r\n')

    expect(click).toHaveBeenCalledTimes(1)
    expect(created[0].type).toBe('text/csv;charset=utf-8')
    const bytes = new Uint8Array(await created[0].arrayBuffer())
    expect([...bytes.slice(0, 3)]).toEqual([0xef, 0xbb, 0xbf]) // UTF-8 byte order mark
    expect(new TextDecoder().decode(bytes.slice(3))).toBe('A,B\r\n')
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:test')
    expect(document.querySelector('a[download]')).toBeNull() // the link is removed again
  })
})
