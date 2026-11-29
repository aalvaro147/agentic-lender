/* Before/after bar chart for the stress test (WEB-40), drawn with plain bars (no chart
   library). Every bar also shows its value as text, so the chart is readable without
   colour (WEB-54). Bars are scaled to the largest value in the chart. */

import { EMPTY } from '../utils/format'

const isNumber = (value) => typeof value === 'number' && Number.isFinite(value)

// items: [{ id, label, before, after }], format: value -> display text
export function BeforeAfterBars({ title, items, format, beforeLabel, afterLabel }) {
  const values = items.flatMap((item) => [item.before, item.after]).filter(isNumber)
  const max = values.length > 0 ? Math.max(...values) : 0
  const width = (value) => (isNumber(value) && max > 0 ? `${(value / max) * 100}%` : '0%')

  return (
    <figure aria-label={title} className="mt-6">
      <figcaption className="text-sm font-semibold">{title}</figcaption>
      <p className="mt-1 flex gap-4 text-xs text-muted">
        <span className="flex items-center gap-1">
          <span aria-hidden="true" className="inline-block h-2 w-4 rounded-sm bg-slate-400" />
          {beforeLabel}
        </span>
        <span className="flex items-center gap-1">
          <span aria-hidden="true" className="inline-block h-2 w-4 rounded-sm bg-brand" />
          {afterLabel}
        </span>
      </p>

      <ul className="mt-3 flex flex-col gap-3">
        {items.map((item) => (
          <li key={item.id} aria-label={item.label} className="grid grid-cols-[8rem_1fr] gap-3">
            <span className="font-mono text-xs leading-5">{item.label}</span>
            <div className="flex flex-col gap-1">
              <div className="flex items-center gap-2">
                <div className="h-2 flex-1 rounded-full bg-page">
                  <div
                    data-testid="bar-before"
                    className="h-2 rounded-full bg-slate-400"
                    style={{ width: width(item.before) }}
                  />
                </div>
                <span className="w-40 text-right text-xs tabular-nums">
                  {beforeLabel}: {isNumber(item.before) ? format(item.before) : EMPTY}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <div className="h-2 flex-1 rounded-full bg-page">
                  <div
                    data-testid="bar-after"
                    className="h-2 rounded-full bg-brand"
                    style={{ width: width(item.after) }}
                  />
                </div>
                <span className="w-40 text-right text-xs font-semibold tabular-nums">
                  {afterLabel}: {isNumber(item.after) ? format(item.after) : EMPTY}
                </span>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </figure>
  )
}
