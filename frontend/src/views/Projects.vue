<template>
  <div class="projects-page">
    <div class="hero">
      <div class="hero-bg"></div>
      <div class="hero-content">
        <div class="hero-tag">PROJECT MANAGEMENT · 项目管理</div>
        <h1>智能驾驶舱交互设计 — 项目列表</h1>
        <p class="hero-desc">
          管理您的航空人机交互设计项目。每个项目可独立配置多模态交互建模、冲突检测、约束验证、语音分析和感知评估模块。
          所有项目配置存储在服务器端，多用户可共享查看和协作编辑。
        </p>
      </div>
    </div>

    <!-- Loading 状态 -->
    <div v-if="projectStore.loading" class="loading-state">
      <div class="spinner"></div>
      <span>正在加载项目列表...</span>
    </div>

    <!-- 错误状态 -->
    <div v-else-if="projectStore.error" class="error-state">
      <div class="error-icon">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
          <circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>
        </svg>
      </div>
      <h3>无法连接到后端服务</h3>
      <p>{{ projectStore.error }}</p>
      <button class="btn btn-primary" @click="projectStore.fetchProjects()">重新连接</button>
    </div>

    <template v-else>
      <!-- 工具栏 -->
      <div class="toolbar">
        <span class="toolbar-info">共 {{ projectStore.projects.length }} 个项目</span>
        <button class="btn btn-primary" @click="startCreate">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          新建项目
        </button>
      </div>

      <div class="projects-grid">
        <!-- 已有项目卡片 -->
        <div
          v-for="proj in projectStore.projects"
          :key="proj.id"
          class="project-card"
          :class="{ editing: editingId === proj.id, filled: proj.name }"
        >
          <template v-if="editingId === proj.id">
            <div class="edit-form">
              <h3>编辑项目信息</h3>
              <div class="form-grid">
                <label>
                  <span>项目名称 <em>*</em></span>
                  <input v-model="editForm.name" placeholder="例：C919 驾驶舱交互设计" maxlength="30" />
                </label>
                <label>
                  <span>机型</span>
                  <input v-model="editForm.aircraftModel" placeholder="例：C919 窄体客机" maxlength="20" />
                </label>
                <label>
                  <span>研制阶段</span>
                  <select v-model="editForm.phase">
                    <option value="">请选择</option>
                    <option value="概念设计">概念设计</option>
                    <option value="初步设计">初步设计</option>
                    <option value="详细设计">详细设计</option>
                    <option value="适航取证">适航取证</option>
                    <option value="生产交付">生产交付</option>
                  </select>
                </label>
                <label>
                  <span>负责人</span>
                  <input v-model="editForm.manager" placeholder="例：张工程师" maxlength="15" />
                </label>
                <label>
                  <span>操作员</span>
                  <input v-model="editForm.operator" placeholder="例：李工" maxlength="15" />
                </label>
              </div>
              <label class="full-width">
                <span>项目目标</span>
                <textarea v-model="editForm.objective" rows="2" placeholder="例：完成C919驾驶舱多模态交互设计与安全性验证，确保符合CCAR-25适航要求" maxlength="200"></textarea>
              </label>
              <label class="full-width">
                <span>项目描述</span>
                <textarea v-model="editForm.description" rows="2" placeholder="补充描述项目的背景、范围和关键指标..." maxlength="200"></textarea>
              </label>
              <div class="form-actions">
                <span v-if="saveError" class="save-error">{{ saveError }}</span>
                <button class="btn" @click="cancelEdit" :disabled="saving">取消</button>
                <button class="btn btn-primary" @click="saveEdit(proj.id)" :disabled="saving">
                  {{ saving ? '保存中...' : '保存' }}
                </button>
              </div>
            </div>
          </template>

          <template v-else>
            <div class="card-top">
              <div class="card-icon" :class="proj.name ? 'active' : 'empty'">
                <svg v-if="proj.name" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>
                <svg v-else width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/></svg>
              </div>
              <div class="card-title-area">
                <h3 v-if="proj.name">{{ proj.name }}</h3>
                <h3 v-else class="placeholder">未配置项目</h3>
                <span v-if="proj.aircraftModel" class="model">{{ proj.aircraftModel }}</span>
              </div>
              <div class="card-top-actions">
                <button class="btn-edit" @click.stop="startEdit(proj)" title="编辑项目">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                </button>
                <button class="btn-delete" @click.stop="confirmDelete(proj)" title="删除项目">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                </button>
              </div>
            </div>
            <div v-if="proj.name" class="card-body">
              <div class="info-row" v-if="proj.objective">
                <span class="label">项目目标</span>
                <span class="value">{{ proj.objective }}</span>
              </div>
              <div class="info-row" v-if="proj.description">
                <span class="label">描述</span>
                <span class="value">{{ proj.description }}</span>
              </div>
              <div class="info-badges">
                <span v-if="proj.phase" class="badge phase">{{ proj.phase }}</span>
                <span v-if="proj.manager" class="badge manager">👤 {{ proj.manager }}</span>
                <span v-if="proj.operator" class="badge operator">🔧 {{ proj.operator }}</span>
                <span v-if="proj.createdAt" class="badge date">📅 {{ proj.createdAt }}</span>
              </div>
            </div>
            <div class="card-bottom">
              <button
                class="btn-enter"
                :class="{ disabled: !proj.name }"
                @click="enterProject(proj)"
                :disabled="!proj.name"
              >
                进入主控台
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>
              </button>
            </div>
          </template>
        </div>

        <!-- 新建项目卡片（创建中） -->
        <div v-if="isCreating" class="project-card editing">
          <div class="edit-form">
            <h3>新建项目</h3>
            <div class="form-grid">
              <label>
                <span>项目名称 <em>*</em></span>
                <input v-model="createForm.name" placeholder="例：C919 驾驶舱交互设计" maxlength="30" />
              </label>
              <label>
                <span>机型</span>
                <input v-model="createForm.aircraftModel" placeholder="例：C919 窄体客机" maxlength="20" />
              </label>
              <label>
                <span>研制阶段</span>
                <select v-model="createForm.phase">
                  <option value="">请选择</option>
                  <option value="概念设计">概念设计</option>
                  <option value="初步设计">初步设计</option>
                  <option value="详细设计">详细设计</option>
                  <option value="适航取证">适航取证</option>
                  <option value="生产交付">生产交付</option>
                </select>
              </label>
              <label>
                <span>负责人</span>
                <input v-model="createForm.manager" placeholder="例：张工程师" maxlength="15" />
              </label>
              <label>
                <span>操作员</span>
                <input v-model="createForm.operator" placeholder="例：李工" maxlength="15" />
              </label>
            </div>
            <label class="full-width">
              <span>项目目标</span>
              <textarea v-model="createForm.objective" rows="2" placeholder="例：完成C919驾驶舱多模态交互设计与安全性验证，确保符合CCAR-25适航要求" maxlength="200"></textarea>
            </label>
            <label class="full-width">
              <span>项目描述</span>
              <textarea v-model="createForm.description" rows="2" placeholder="补充描述项目的背景、范围和关键指标..." maxlength="200"></textarea>
            </label>
            <div class="form-actions">
              <span v-if="saveError" class="save-error">{{ saveError }}</span>
              <button class="btn" @click="cancelCreate" :disabled="saving">取消</button>
              <button class="btn btn-primary" @click="doCreate" :disabled="saving">
                {{ saving ? '创建中...' : '创建项目' }}
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- 空状态（无项目且不在创建中） -->
      <div v-if="!isCreating && projectStore.projects.length === 0" class="empty-state">
        <div class="empty-icon">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <rect x="3" y="3" width="18" height="18" rx="2" ry="2"/><line x1="12" y1="8" x2="12" y2="16"/><line x1="8" y1="12" x2="16" y2="12"/>
          </svg>
        </div>
        <h3>暂无项目</h3>
        <p>点击上方"新建项目"按钮创建您的第一个交互设计项目</p>
        <button class="btn btn-primary" @click="startCreate">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          新建项目
        </button>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { projectStore, type Project } from '@/stores/project'

const router = useRouter()
const editingId = ref<string | null>(null)
const isCreating = ref(false)
const saving = ref(false)
const saveError = ref('')

const editForm = reactive({
  name: '',
  aircraftModel: '',
  objective: '',
  description: '',
  phase: '',
  manager: '',
  operator: '',
})

const createForm = reactive({
  name: '',
  aircraftModel: '',
  objective: '',
  description: '',
  phase: '',
  manager: '',
  operator: '',
})

onMounted(() => {
  projectStore.fetchProjects()
})

function startEdit(proj: Project) {
  editingId.value = proj.id
  editForm.name = proj.name
  editForm.aircraftModel = proj.aircraftModel
  editForm.objective = proj.objective
  editForm.description = proj.description
  editForm.phase = proj.phase
  editForm.manager = proj.manager
  editForm.operator = proj.operator
  saveError.value = ''
}

function cancelEdit() {
  editingId.value = null
  saveError.value = ''
}

async function saveEdit(id: string) {
  if (!editForm.name.trim()) {
    saveError.value = '请填写项目名称'
    return
  }
  saving.value = true
  saveError.value = ''
  try {
    await projectStore.saveProject(id, { ...editForm })
    editingId.value = null
  } catch (e: any) {
    saveError.value = e.message || '保存失败，请重试'
  } finally {
    saving.value = false
  }
}

function startCreate() {
  isCreating.value = true
  createForm.name = ''
  createForm.aircraftModel = ''
  createForm.objective = ''
  createForm.description = ''
  createForm.phase = ''
  createForm.manager = ''
  createForm.operator = ''
  saveError.value = ''
}

function cancelCreate() {
  isCreating.value = false
  saveError.value = ''
}

async function doCreate() {
  if (!createForm.name.trim()) {
    saveError.value = '请填写项目名称'
    return
  }
  saving.value = true
  saveError.value = ''
  try {
    const proj = await projectStore.createProject({ ...createForm })
    isCreating.value = false
    // 创建后自动进入编辑（或直接进入主控台）
    router.push(`/project/${proj.id}`)
  } catch (e: any) {
    saveError.value = e.message || '创建失败，请重试'
  } finally {
    saving.value = false
  }
}

async function confirmDelete(proj: Project) {
  const name = proj.name || '未配置项目'
  if (!confirm(`确定要删除项目"${name}"吗？此操作不可恢复。`)) return
  try {
    await projectStore.deleteProject(proj.id)
    if (editingId.value === proj.id) {
      editingId.value = null
    }
  } catch (e: any) {
    alert('删除失败: ' + (e.message || '未知错误'))
  }
}

function enterProject(proj: Project) {
  if (!proj.name) return
  router.push(`/project/${proj.id}`)
}
</script>

<style scoped>
.projects-page {
  display: flex;
  flex-direction: column;
  gap: 24px;
  padding: 24px 32px;
  max-width: 1320px;
  margin: 0 auto;
  width: 100%;
}

.hero {
  position: relative;
  border-radius: 16px;
  padding: 28px 32px;
  background: linear-gradient(135deg, #0c1f3a 0%, #0d2b4a 50%, #071628 100%);
  border: 1px solid #1a3a5c;
  overflow: hidden;
}
.hero-bg {
  position: absolute; inset: 0; opacity: 0.08;
  background-image: radial-gradient(circle at 15% 50%, #00b4d8 0%, transparent 50%),
                    radial-gradient(circle at 85% 50%, #7209b7 0%, transparent 50%);
}
.hero-content { position: relative; z-index: 1; }
.hero-tag {
  font-size: 11px; color: #00b4d8; letter-spacing: 0.12em; margin-bottom: 8px;
}
.hero h1 { font-size: 22px; margin: 0 0 8px; color: #e2e8f0; }
.hero-desc {
  font-size: 13px; color: #7aadcc; line-height: 1.6; margin: 0; max-width: 750px;
}

/* Toolbar */
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.toolbar-info {
  font-size: 13px;
  color: #4a7a9b;
}

/* Loading state */
.loading-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 16px;
  padding: 60px 0;
  color: #4a7a9b;
  font-size: 14px;
}
.spinner {
  width: 32px; height: 32px;
  border: 3px solid rgba(0,180,216,0.2);
  border-top-color: #00b4d8;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* Error state */
.error-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 60px 0;
  color: #e63946;
  text-align: center;
}
.error-state h3 { margin: 0; font-size: 16px; color: #e2e8f0; }
.error-state p { margin: 0; font-size: 13px; color: #7aadcc; max-width: 400px; }
.error-icon { opacity: 0.6; }

/* Empty state */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  padding: 60px 0;
  color: #3d6b8e;
  text-align: center;
}
.empty-state h3 { margin: 0; font-size: 16px; color: #7aadcc; }
.empty-state p { margin: 0 0 8px; font-size: 13px; }
.empty-icon { opacity: 0.3; }

.projects-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 18px;
}

.project-card {
  position: relative;
  border-radius: 16px;
  padding: 20px;
  background: linear-gradient(145deg, rgba(0,50,80,0.4) 0%, rgba(0,20,40,0.5) 100%);
  border: 1px solid #1a3a5c;
  transition: all 0.3s;
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-height: 280px;
}
.project-card:hover {
  border-color: #00b4d8;
  box-shadow: 0 4px 24px rgba(0,180,216,0.15);
}
.project-card.editing {
  border-color: #f77f00;
  box-shadow: 0 4px 24px rgba(247,127,0,0.2);
}

.card-top {
  display: flex;
  align-items: flex-start;
  gap: 14px;
}
.card-icon {
  width: 44px; height: 44px; border-radius: 12px;
  display: flex; align-items: center; justify-content: center;
  flex-shrink: 0;
  border: 1px solid;
}
.card-icon.active {
  background: rgba(0,180,216,0.12);
  border-color: rgba(0,180,216,0.3);
  color: #00b4d8;
}
.card-icon.empty {
  background: rgba(255,255,255,0.03);
  border-color: rgba(255,255,255,0.08);
  color: #3d6b8e;
}
.card-title-area { flex: 1; min-width: 0; }
.card-title-area h3 {
  margin: 0 0 4px; font-size: 15px; color: #e2e8f0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.card-title-area h3.placeholder { color: #3d6b8e; }
.model { font-size: 12px; color: #00b4d8; }
.card-top-actions {
  display: flex;
  gap: 6px;
  flex-shrink: 0;
}
.btn-edit, .btn-delete {
  display: flex; align-items: center; justify-content: center;
  width: 30px; height: 30px; border-radius: 6px; cursor: pointer;
  background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08);
  color: #4a7a9b; transition: all 0.2s;
}
.btn-edit:hover { color: #00b4d8; border-color: rgba(0,180,216,0.3); }
.btn-delete:hover { color: #e63946; border-color: rgba(230,57,70,0.3); }

.card-body { flex: 1; display: flex; flex-direction: column; gap: 10px; }
.info-row { display: flex; flex-direction: column; gap: 2px; }
.info-row .label { font-size: 11px; color: #3d6b8e; }
.info-row .value { font-size: 12px; color: #7aadcc; line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.info-badges { display: flex; flex-wrap: wrap; gap: 6px; margin-top: auto; }
.badge {
  padding: 2px 8px; border-radius: 4px; font-size: 11px;
  background: rgba(0,180,216,0.1); border: 1px solid rgba(0,180,216,0.2); color: #00b4d8;
}
.badge.phase { background: rgba(114,9,183,0.1); border-color: rgba(114,9,183,0.2); color: #b48aea; }
.badge.manager { background: rgba(6,214,160,0.1); border-color: rgba(6,214,160,0.2); color: #06d6a0; }
.badge.operator { background: rgba(247,127,0,0.1); border-color: rgba(247,127,0,0.2); color: #f77f00; }
.badge.date { background: rgba(255,255,255,0.04); border-color: rgba(255,255,255,0.08); color: #4a7a9b; }

.card-bottom {
  padding-top: 12px;
  border-top: 1px solid rgba(255,255,255,0.06);
}
.btn-enter {
  width: 100%;
  display: flex; align-items: center; justify-content: center; gap: 6px;
  padding: 10px 0; border-radius: 10px;
  font-size: 13px; cursor: pointer;
  background: linear-gradient(135deg, rgba(0,180,216,0.2), rgba(0,119,182,0.15));
  border: 1px solid rgba(0,180,216,0.3);
  color: #00b4d8;
  transition: all 0.3s;
}
.btn-enter:hover {
  background: linear-gradient(135deg, rgba(0,180,216,0.35), rgba(0,119,182,0.25));
  box-shadow: 0 4px 16px rgba(0,180,216,0.25);
}
.btn-enter.disabled {
  background: rgba(255,255,255,0.03);
  border-color: rgba(255,255,255,0.06);
  color: #3d6b8e;
  cursor: not-allowed;
}

/* Edit form */
.edit-form {
  display: flex; flex-direction: column; gap: 14px;
}
.edit-form h3 { margin: 0; font-size: 14px; color: #e2e8f0; }
.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
label { display: flex; flex-direction: column; gap: 4px; }
label span { font-size: 11px; color: #4a7a9b; }
label span em { color: #e63946; font-style: normal; }
label input, label select, label textarea {
  padding: 7px 10px;
  border-radius: 6px;
  background: rgba(0,0,0,0.3);
  border: 1px solid #1a3a5c;
  color: #e2e8f0;
  font-size: 12px;
  font-family: inherit;
  outline: none;
  transition: border-color 0.2s;
}
label input:focus, label select:focus, label textarea:focus {
  border-color: #00b4d8;
}
label textarea { resize: vertical; }
label select option { background: #0c1f3a; color: #e2e8f0; }
.full-width { grid-column: 1 / -1; }
.form-actions {
  display: flex; justify-content: flex-end; align-items: center; gap: 8px; padding-top: 4px;
}
.save-error {
  font-size: 11px; color: #e63946; margin-right: auto;
}
.btn {
  display: flex; align-items: center; gap: 6px;
  padding: 7px 16px;
  border-radius: 6px;
  font-size: 12px; cursor: pointer;
  background: rgba(255,255,255,0.04);
  border: 1px solid rgba(255,255,255,0.08);
  color: #7aadcc;
  transition: all 0.2s;
}
.btn:hover { border-color: rgba(255,255,255,0.2); color: #e2e8f0; }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-primary {
  background: linear-gradient(135deg, #00b4d8, #0077b6);
  border-color: #00b4d8;
  color: #fff;
}
.btn-primary:hover {
  box-shadow: 0 4px 16px rgba(0,180,216,0.3);
}
</style>
