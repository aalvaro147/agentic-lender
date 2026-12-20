/* AuthProvider in mock mode. Story: WEB-56 (only brokers and underwriters get in). */

import { describe, it, expect, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AuthProvider } from './AuthProvider'
import { useAuth } from './useAuth'

// Shows the auth state and offers one sign-in button per account
function Probe() {
  const { user, role, authError, handleLogin } = useAuth()
  return (
    <div>
      <p>{user ? `Signed in as ${role}` : 'Signed out'}</p>
      {authError && <p role="alert">{authError}</p>}
      <button onClick={() => handleLogin('borrower-0148@borrower.example', 'password123')}>
        Borrower
      </button>
      <button onClick={() => handleLogin('emma.byrne@broker.example', 'password123')}>
        Broker
      </button>
    </div>
  )
}

beforeEach(() => localStorage.clear())

describe('AuthProvider role check (WEB-56)', () => {
  it('refuses a borrower, signs them out and points them to AL-Mobile', async () => {
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'Borrower' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'AL-Web is for brokers and underwriters. Borrowers use the AL-Mobile app.',
    )
    await waitFor(() => expect(screen.getByText('Signed out')).toBeInTheDocument())
  })

  it('lets a broker in', async () => {
    render(
      <AuthProvider>
        <Probe />
      </AuthProvider>,
    )
    await userEvent.click(await screen.findByRole('button', { name: 'Broker' }))

    expect(await screen.findByText('Signed in as broker')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
