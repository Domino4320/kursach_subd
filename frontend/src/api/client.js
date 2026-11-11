import axios from 'axios'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 25000,
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('pulseprice_access_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

export default api
