/** User id from the access token `sub` claim. The signature is not checked. */
export function tokenSubject(token: string | null): string | null {
  if (token === null || token === '') {
    return null
  }
  const payload = token.split('.')[1]
  if (payload === undefined || payload === '') {
    return null
  }
  try {
    const json: unknown = JSON.parse(decodeBase64Url(payload))
    if (typeof json !== 'object' || json === null || !('sub' in json)) {
      return null
    }
    const sub = json.sub
    return typeof sub === 'string' && sub !== '' ? sub : null
  } catch {
    return null
  }
}

function decodeBase64Url(value: string): string {
  const base64 = value.replace(/-/g, '+').replace(/_/g, '/')
  const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4)
  const binary = atob(padded)
  const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0))
  return new TextDecoder().decode(bytes)
}
