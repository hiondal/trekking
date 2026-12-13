import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@/styles/global.css'
import App from './App'
import { reloadForNewVersion } from '@/utils/chunkReload'

// 새 판 배포 뒤 옛 조각 미리 받기(JS · CSS)가 실패하면 한 번 새로고침해 새 판을 받음
window.addEventListener('vite:preloadError', (event) => {
  if (reloadForNewVersion()) event.preventDefault()
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
