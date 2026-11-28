import { reactive } from 'vue'
import { api } from '@/api/modules'

export interface Project {
  id: string
  name: string
  aircraftModel: string
  objective: string
  description: string
  phase: string
  manager: string
  operator: string
  createdAt: string
}

/** 生成新项目 ID */
function generateId(): string {
  return 'proj-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8)
}

/** 将后端返回的字段名转为 camelCase */
function normalizeProject(raw: any): Project {
  return {
    id: raw.id || '',
    name: raw.name || '',
    aircraftModel: raw.aircraftModel || '',
    objective: raw.objective || '',
    description: raw.description || '',
    phase: raw.phase || '',
    manager: raw.manager || '',
    operator: raw.operator || '',
    createdAt: raw.createdAt || raw.created_at || '',
  }
}

export const projectStore = reactive({
  projects: [] as Project[],
  loading: false,
  loaded: false,
  error: '',

  /** 从后端加载项目列表 */
  async fetchProjects() {
    this.loading = true
    this.error = ''
    try {
      const res: any = await api.projects.list()
      if (res && res.code === 200 && Array.isArray(res.data)) {
        this.projects = res.data.map(normalizeProject)
        this.loaded = true
      } else {
        this.projects = []
        this.loaded = true
      }
    } catch (e: any) {
      console.error('获取项目列表失败:', e)
      this.error = e.message || '无法连接后端服务'
      this.projects = []
    } finally {
      this.loading = false
    }
  },

  /** 同步获取单个项目 (用于 computed) */
  getProject(id: string): Project | undefined {
    return this.projects.find(p => p.id === id)
  },

  /** 更新项目 (保存到后端) */
  async saveProject(id: string, data: Partial<Project>) {
    this.error = ''
    const payload: any = { ...data }
    // 转换字段名
    if (payload.aircraftModel !== undefined) payload.aircraftModel = payload.aircraftModel
    if (payload.createdAt !== undefined) payload.createdAt = payload.createdAt

    try {
      const res: any = await api.projects.update(id, payload)
      if (res && res.code === 200) {
        // 更新本地数据
        const idx = this.projects.findIndex(p => p.id === id)
        if (idx !== -1) {
          Object.assign(this.projects[idx], data)
        }
      } else {
        throw new Error(res?.msg || '保存失败')
      }
    } catch (e: any) {
      console.error('保存项目失败:', e)
      this.error = e.message || '保存失败'
      throw e
    }
  },

  /** 创建新项目 */
  async createProject(data: Partial<Project>): Promise<Project> {
    this.error = ''
    const id = generateId()
    const now = new Date().toISOString().split('T')[0]
    const project: Project = {
      id,
      name: data.name || '',
      aircraftModel: data.aircraftModel || '',
      objective: data.objective || '',
      description: data.description || '',
      phase: data.phase || '',
      manager: data.manager || '',
      operator: data.operator || '',
      createdAt: data.createdAt || now,
    }

    try {
      const res: any = await api.projects.create(project)
      if (res && res.code === 200) {
        this.projects.push(project)
        return project
      } else {
        throw new Error(res?.msg || '创建失败')
      }
    } catch (e: any) {
      console.error('创建项目失败:', e)
      this.error = e.message || '创建失败'
      throw e
    }
  },

  /** 删除项目 */
  async deleteProject(id: string) {
    this.error = ''
    try {
      const res: any = await api.projects.delete(id)
      if (res && res.code === 200) {
        const idx = this.projects.findIndex(p => p.id === id)
        if (idx !== -1) {
          this.projects.splice(idx, 1)
        }
      } else {
        throw new Error(res?.msg || '删除失败')
      }
    } catch (e: any) {
      console.error('删除项目失败:', e)
      this.error = e.message || '删除失败'
      throw e
    }
  },
})
