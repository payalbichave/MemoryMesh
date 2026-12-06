// Production builds call the API on the same address (Vercel routes /api to the backend);
// local development and Docker set VITE_API_URL explicitly.
export const API_URL: string = import.meta.env.VITE_API_URL ?? (import.meta.env.PROD ? '' : 'http://localhost:8000')

// Clear any legacy localStorage token so opening localhost:5173 in a new tab always shows the Landing Page first.
if (typeof window !== 'undefined' && localStorage.getItem('memorymesh_token')) {
  localStorage.removeItem('memorymesh_token')
}

export let token = typeof window !== 'undefined' ? sessionStorage.getItem('memorymesh_token') || '' : ''

export function setToken(value: string) {
  token = value
  if (typeof window === 'undefined') return
  if (value) {
    sessionStorage.setItem('memorymesh_token', value)
  } else {
    sessionStorage.removeItem('memorymesh_token')
  }
}

function responseError(detail: unknown, status: number): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item: any) => {
        const location = Array.isArray(item?.loc)
          ? item.loc.filter((part: unknown) => part !== 'body').join('.')
          : ''
        const message = typeof item?.msg === 'string' ? item.msg : ''
        return [location, message].filter(Boolean).join(': ')
      })
      .filter(Boolean)
    if (messages.length) return messages.join('; ')
  }
  if (detail && typeof detail === 'object' && typeof (detail as any).msg === 'string') {
    return (detail as any).msg
  }
  return `Request failed (${status})`
}

export async function request<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`${API_URL}${path}`, { ...options, headers })
  const data = await response.json().catch(() => ({}))
  if (response.status === 401 && token && typeof window !== 'undefined') {
    setToken('')
    window.dispatchEvent(new Event('memorymesh:unauthorized'))
  }
  if (!response.ok) throw new Error(responseError(data.detail, response.status))
  return data as T
}

export const post = <T = any>(path: string, body: unknown) =>
  request<T>(path, { method: 'POST', body: JSON.stringify(body) })
