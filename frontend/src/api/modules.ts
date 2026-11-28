import request from './request'

export const api = {
  dashboard: () => request.get('/dashboard'),

  projects: {
    list: () => request.get('/projects'),
    get: (id: string) => request.get(`/projects/${id}`),
    create: (data: any) => request.post('/projects', data),
    update: (id: string, data: any) => request.put(`/projects/${id}`, data),
    delete: (id: string) => request.delete(`/projects/${id}`),
  },

  module1: {
    scenarios: () => request.get('/module1/scenarios'),
    getScenario: (id: number) => request.get(`/module1/scenarios/${id}`),
    createScenario: (data: any) => request.post('/module1/scenarios', data),
    createScenarios: (data: any[]) => request.post('/module1/scenarios/batch', data),
    updateScenario: (id: number, data: any) => request.put(`/module1/scenarios/${id}`, data),
    deleteAllScenarios: () => request.delete('/module1/scenarios/all'),
    commandMappings: () => request.get('/module1/command-mappings'),
    getCommandMapping: (id: number) => request.get(`/module1/command-mappings/${id}`),
    updateCommandMapping: (id: number, data: any) => request.put(`/module1/command-mappings/${id}`, data),
    interactionLogics: () => request.get('/module1/interaction-logics'),
    getInteractionLogic: (id: number) => request.get(`/module1/interaction-logics/${id}`),
    updateInteractionLogic: (id: number, data: any) => request.put(`/module1/interaction-logics/${id}`, data),
    timeline: (scenarioId: number = 1) => request.get(`/module1/timeline?scenarioId=${scenarioId}`),
    report: () => request.get('/module1/report'),
  },

  module2: {
    issues: () => request.get('/module2/issues'),
    events: () => request.get('/module2/events'),
    stats: () => request.get('/module2/stats'),
  },

  module3: {
    models: () => request.get('/module3/constraint-models'),
    tasks: () => request.get('/module3/tasks'),
    violations: () => request.get('/module3/violations'),
    report: () => request.get('/module3/report'),
  },

  module4: {
    noises: () => request.get('/module4/noises'),
    asrModels: () => request.get('/module4/asr-models'),
    snrWer: () => request.get('/module4/snr-wer'),
    evalProgress: () => request.get('/module4/eval-progress'),
  },

  module5: {
    candidates: () => request.get('/module5/candidates'),
    datasets: () => request.get('/module5/datasets'),
    radar: () => request.get('/module5/radar'),
    batchAccuracy: () => request.get('/module5/batch-accuracy'),
  },

  database: {
    tables: () => request.get('/database/tables'),
    tableData: (tableName: string, page?: number, size?: number) =>
      request.get('/database/tables/' + tableName, { params: { page: page || 1, size: size || 50 } }),
    updateRow: (tableName: string, rowid: number, data: any) =>
      request.put(`/database/tables/${tableName}/row/${rowid}`, data),
    insertRow: (tableName: string, data: any) =>
      request.post(`/database/tables/${tableName}/row`, data),
    deleteRow: (tableName: string, rowid: number) =>
      request.delete(`/database/tables/${tableName}/row/${rowid}`),
  },

  scoring: {
    list: (projectId: string) => request.get('/scoring', { params: { projectId } }),
    generate: (data: any) => request.post('/scoring/generate', data),
    // 批量生成：允许单独指定更长超时（默认已 600s，单批仍远低于此）
    generateBatch: (data: any, timeout?: number) =>
      request.post('/scoring/generate/batch', data, timeout ? { timeout } : undefined),
    saveBatch: (data: any[]) => request.post('/scoring/batch', data),
    clear: (projectId: string) => request.delete('/scoring', { params: { projectId } }),
    source: (projectId: string) => request.get('/scoring/source', { params: { projectId } }),
    saveSource: (data: any) => request.post('/scoring/source', data),
  },

  // 模块7 驾驶舱噪声库（数据全部持久化在后端 SQLite，见表 noise_library_*）
  noiseLibrary: {
    phases: () => request.get('/noise-library/phases'),
    recordings: () => request.get('/noise-library/recordings'),
    recordingRows: (recordingId: string) => request.get(`/noise-library/${recordingId}`),
  },
}
