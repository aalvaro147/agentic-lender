/* Password reset request (public page, linked from Sign in).
   Story: WEB-17. The confirmation is the same whether or not an account exists for the
   address, so the page cannot be used to find out who has an account. */

import { useState } from 'react'
import { Link } from 'react-router'
import { resetPassword } from '../services/authService'

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [sentTo, setSentTo] = useState('') // the address the confirmation is about
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await resetPassword(email)
      setSentTo(email.trim())
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-page p-6">
      <div className="flex w-full max-w-sm flex-col gap-5 rounded-xl border border-line bg-white p-8">
        <div>
          <h1 className="text-2xl font-semibold">Reset your password</h1>
          <p className="mt-1 text-sm text-muted">
            Enter your work email and we will send you a link to choose a new password.
          </p>
        </div>

        {sentTo ? (
          <p role="status" className="rounded-md bg-risk-low-bg px-3 py-2 text-sm text-risk-low">
            If an account exists for {sentTo}, a password reset link is on its way. Check your inbox
            and spam folder.
          </p>
        ) : (
          <form onSubmit={handleSubmit} className="flex flex-col gap-5">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="reset-email" className="text-sm font-medium">
                Email
              </label>
              <input
                id="reset-email"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="h-11 rounded-lg border border-slate-400 px-3"
              />
            </div>

            {error && (
              <p
                role="alert"
                className="rounded-md bg-risk-high-bg px-3 py-2 text-sm text-risk-high"
              >
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="h-11 rounded-lg bg-brand font-semibold text-white hover:bg-brand-dark disabled:opacity-60"
            >
              {submitting ? 'Sending…' : 'Send reset link'}
            </button>
          </form>
        )}

        <Link to="/login" className="text-sm text-brand underline hover:text-brand-dark">
          Back to sign in
        </Link>
      </div>
    </div>
  )
}
