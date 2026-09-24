// The launcher supplies a per-process capability in a fragment, never a query.
const base = new URL(import.meta.env.VITE_API_BASE || location.origin, location.origin)
const params = new URLSearchParams(location.hash.slice(1))
if (params.has('access_token')) {
  sessionStorage.setItem('survey-ginf-access', params.get('access_token'))
  history.replaceState(null, '', location.pathname + location.search)
}
export function authorizedFetch(input, options = {}) {
  const url = new URL(input, location.href)
  if (url.origin !== base.origin || !url.pathname.startsWith('/api/')) throw new Error('Destino de solicitud no permitido.')
  const headers = new Headers(options.headers)
  const token = sessionStorage.getItem('survey-ginf-access')
  if (token) headers.set('Authorization', `Bearer ${token}`)
  return fetch(url, { ...options, headers, redirect: 'error' })
}
// Download links use the same authenticated transport as forms.
document.addEventListener('click', async event => {
  const link = event.target.closest?.('a[href]')
  if (!link) return
  const url = new URL(link.href)
  if (url.origin !== base.origin || !url.pathname.startsWith('/api/')) return
  event.preventDefault()
  try {
    const response = await authorizedFetch(url)
    if (!response.ok) {
      const payload = await response.json()
      throw new Error(payload.detail || 'No se pudo descargar el archivo.')
    }
    const blob = URL.createObjectURL(await response.blob())
    const save = document.createElement('a')
    save.href = blob
    save.download = response.headers.get('Content-Disposition')?.match(/filename="?([^";]+)/i)?.[1] || 'descarga'
    save.click()
    setTimeout(() => URL.revokeObjectURL(blob), 60000)
  } catch (error) { window.alert(error.message) }
})
