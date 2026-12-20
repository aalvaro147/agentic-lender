/* Live (Firebase) paths of authService, with Firebase mocked.
   Stories: WEB-56 (role from the custom claim), WEB-17 (password reset). */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { getDoc } from 'firebase/firestore'
import { sendPasswordResetEmail } from 'firebase/auth'
import { getUserProfile, resetPassword } from './authService'

const getIdTokenResult = vi.fn()

vi.mock('./config', () => ({ USE_MOCKS: false }))
vi.mock('./firebase', () => ({
  db: {},
  auth: { currentUser: { getIdTokenResult: () => getIdTokenResult() } },
}))
vi.mock('firebase/firestore', () => ({ doc: vi.fn(), getDoc: vi.fn() }))
vi.mock('firebase/auth', () => ({
  signInWithEmailAndPassword: vi.fn(),
  signOut: vi.fn(),
  onAuthStateChanged: vi.fn(),
  sendPasswordResetEmail: vi.fn(),
}))

const profileDoc = (data) => ({ exists: () => true, data: () => data })

beforeEach(() => vi.clearAllMocks())

describe('getUserProfile (live)', () => {
  it('takes the role from the custom claim, not from users/{uid}', async () => {
    getDoc.mockResolvedValue(profileDoc({ displayName: 'Orla', role: 'underwriter' }))
    getIdTokenResult.mockResolvedValue({ claims: { role: 'broker' } })

    const profile = await getUserProfile('u1')

    expect(profile).toEqual({ uid: 'u1', displayName: 'Orla', role: 'broker' })
  })

  it('gives no role when the account has no role claim', async () => {
    getDoc.mockResolvedValue(profileDoc({ displayName: 'Orla', role: 'underwriter' }))
    getIdTokenResult.mockResolvedValue({ claims: {} })

    expect((await getUserProfile('u1')).role).toBeNull()
  })

  it('still fails when there is no profile document', async () => {
    getDoc.mockResolvedValue({ exists: () => false })
    getIdTokenResult.mockResolvedValue({ claims: { role: 'broker' } })

    await expect(getUserProfile('u1')).rejects.toThrow('No profile found for this account.')
  })
})

describe('resetPassword (live)', () => {
  it('asks Firebase to send the reset email to the trimmed address', async () => {
    sendPasswordResetEmail.mockResolvedValue()
    await resetPassword('  orla@bank.example ')
    expect(sendPasswordResetEmail).toHaveBeenCalledWith(expect.anything(), 'orla@bank.example')
  })

  it('does not reveal that an email has no account', async () => {
    sendPasswordResetEmail.mockRejectedValue({ code: 'auth/user-not-found' })
    await expect(resetPassword('nobody@bank.example')).resolves.toBeUndefined()
  })

  it('reports an invalid email and a lost connection', async () => {
    sendPasswordResetEmail.mockRejectedValueOnce({ code: 'auth/invalid-email' })
    await expect(resetPassword('x')).rejects.toThrow('Enter a valid email address.')

    sendPasswordResetEmail.mockRejectedValueOnce({ code: 'auth/network-request-failed' })
    await expect(resetPassword('a@b.ie')).rejects.toThrow(/No connection/)
  })
})
