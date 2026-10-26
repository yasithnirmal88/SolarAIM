self.__solaraimAcceptApiCache = true

self.addEventListener('message', (event) => {
  if (event.data === 'pause-api-cache') {
    self.__solaraimAcceptApiCache = false
    event.waitUntil(caches.delete('solaraim-api'))
    return
  }
  if (event.data === 'resume-api-cache') {
    self.__solaraimAcceptApiCache = true
  }
})
