/* WEB-31: timeline of an application's status changes on the loan file, oldest first.
   Each event shows its name, date and time, and who made it (built by toTimeline()).
   States as in WEB-52: loading, error, and empty ("No events recorded yet"). */

import { EMPTY, formatDateTime } from '../utils/format'

const DATE_NOT_RECORDED = 'Date not recorded'

function TimelineEvent({ event }) {
  return (
    <li className="relative pb-5 pl-6 last:pb-0">
      {/* the dot on the vertical line */}
      <span
        aria-hidden="true"
        className="absolute top-1.5 -left-[5px] h-2.5 w-2.5 rounded-full bg-brand ring-4 ring-white"
      />
      <p className="font-semibold">{event.label}</p>
      <p className="text-sm text-muted">
        {event.at ? <time dateTime={event.at}>{formatDateTime(event.at)}</time> : DATE_NOT_RECORDED}
        {' · '}
        {event.actor ?? EMPTY}
      </p>
      {event.reason && <p className="mt-1 text-sm">Reason: {event.reason}</p>}
    </li>
  )
}

export function StatusTimeline({ loading, events, error }) {
  return (
    <section
      aria-labelledby="timeline-heading"
      className="rounded-lg border border-line bg-white p-6"
    >
      <h2 id="timeline-heading" className="text-xl font-semibold">
        Timeline
      </h2>

      {loading && (
        <p role="status" className="mt-4 text-muted">
          Loading timeline…
        </p>
      )}

      {!loading && error && (
        <p
          role="alert"
          className="mt-4 rounded-md bg-risk-high-bg px-3 py-2 text-sm text-risk-high"
        >
          {error}
        </p>
      )}

      {!loading && !error && events.length === 0 && (
        <p className="mt-4 text-muted">No events recorded yet</p>
      )}

      {!loading && !error && events.length > 0 && (
        <ol className="mt-4 ml-1 border-l-2 border-line">
          {events.map((event) => (
            <TimelineEvent key={event.type} event={event} />
          ))}
        </ol>
      )}
    </section>
  )
}
