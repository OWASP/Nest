import { handleAppError } from 'app/global-error'
import { API_URL } from 'utils/env.client'

export const fetchMetricsPDF = async (path: string, fileName: string): Promise<void> => {
  try {
    const response = await fetch(`${API_URL}owasp/project-health-metrics/${path}`, {
      credentials: 'include',
      headers: {
        accept: 'application/pdf',
      },
      method: 'GET',
    })

    if (!response.ok) {
      handleAppError(new Error(`Failed to fetch PDF: ${response.status} ${response.statusText}`))
      return
    }

    const blob = await response.blob()
    if (!blob) {
      handleAppError(new Error('No data received from the server'))
      return
    }
    const url = globalThis.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', `${fileName}-${new Date().toISOString().split('T')[0]}.pdf`)
    document.body.appendChild(link)
    link.click()
    link.remove()
    globalThis.URL.revokeObjectURL(url)
  } catch (error) {
    handleAppError(error)
  }
}
