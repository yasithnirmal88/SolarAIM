const ACCESS_TOKEN_KEY = 'solaraim.access_token'
const EXPIRES_AT_KEY = 'solaraim.expires_at'

let accessToken: string | null = null
let expiresAt: string | null = null

export function loadSession(): void {
  accessToken = sessionStorage.getItem(ACCESS_TOKEN_KEY)
  expiresAt = sessionStorage.getItem(EXPIRES_AT_KEY)
}

loadSession()

export function getAccessToken(): string | null {
  return accessToken
}

export function getExpiresAt(): string | null {
  return expiresAt
}

export function setSession(token: string, expiresAtValue: string): void {
  accessToken = token
  expiresAt = expiresAtValue
  sessionStorage.setItem(ACCESS_TOKEN_KEY, token)
  sessionStorage.setItem(EXPIRES_AT_KEY, expiresAtValue)
}

export function clearSession(): void {
  accessToken = null
  expiresAt = null
  sessionStorage.removeItem(ACCESS_TOKEN_KEY)
  sessionStorage.removeItem(EXPIRES_AT_KEY)
}
