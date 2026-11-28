import axios from 'axios'

const request = axios.create({
  baseURL: '/api',
  timeout: 600000,  // 10 minutes – large batch imports / LLM batch chunks can be slow
})

request.interceptors.response.use(
  (res) => res.data,
  (err) => {
    console.error('API Error:', err)
    return Promise.reject(err)
  }
)

export default request
