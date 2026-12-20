/* Password reset request page (mock mode). Story: WEB-17. */

import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { AuthContext } from '../auth/AuthContext'
import App from '../App'
import { ForgotPasswordPage } from './ForgotPasswordPage'

function renderPage() {
  render(
    <MemoryRouter>
      <ForgotPasswordPage />
    </MemoryRouter>,
  )
}

describe('ForgotPasswordPage (WEB-17)', () => {
  it('shows the confirmation after a reset is requested', async () => {
    renderPage()
    await userEvent.type(screen.getByLabelText('Email'), 'orla.hennessy@bank.example')
    await userEvent.click(screen.getByRole('button', { name: 'Send reset link' }))

    expect(await screen.findByRole('status')).toHaveTextContent(
      'If an account exists for orla.hennessy@bank.example, a password reset link is on its way.',
    )
    expect(screen.queryByLabelText('Email')).not.toBeInTheDocument()
  })

  it('shows the same confirmation for an unknown email', async () => {
    renderPage()
    await userEvent.type(screen.getByLabelText('Email'), 'nobody@bank.example')
    await userEvent.click(screen.getByRole('button', { name: 'Send reset link' }))

    expect(await screen.findByRole('status')).toHaveTextContent(
      'If an account exists for nobody@bank.example, a password reset link is on its way.',
    )
  })

  it('is reached from the Forgot password link on Sign in', async () => {
    render(
      <AuthContext.Provider
        value={{ user: null, role: null, loading: false, handleLogin: async () => {} }}
      >
        <MemoryRouter initialEntries={['/login']}>
          <App />
        </MemoryRouter>
      </AuthContext.Provider>,
    )
    await userEvent.click(screen.getByRole('link', { name: 'Forgot password?' }))

    expect(screen.getByRole('heading', { name: 'Reset your password' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to sign in' })).toHaveAttribute('href', '/login')
  })
})
