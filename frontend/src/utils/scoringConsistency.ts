import * as XLSX from 'xlsx'

/**
 * Cohen's Kappa 一致性计算（前端 TypeScript 移植）。
 *
 * 忠实移植自仓库根目录 `cohen_kappa_一致性计算.py` 的 `cohen_kappa` / `consistency_level` 与主流程对齐逻辑：
 *   - 每个有效数据行 = 一个场景 / 一条分类断言，两个工具各给出离散分类 (视觉评分, 语音评分)。
 *   - 分类为 9 个离散结果之一：(0,0)(1,0)(2,0)(0,1)(1,1)(2,1)(0,2)(1,2)(2,2)。
 *   - 表面一致率 p0 = Σ_k M[k][k] / N；偶然一致率 pe = Σ_k (行边际_k/N)(列边际_k/N)；
 *     Cohen's Kappa κ = (p0 - pe) / (1 - pe)。
 *   - 一致性判断采用 Landis & Koch (1977) 五级判读。
 *
 * 此处用前端 `xlsx` 库解析上传的「工具2」文件，用面板内存 `results` 作为「工具1」，
 * 无需服务器 Python 运行时。
 */

/** 视觉评分 × 语音评分 的 9 个离散分类标签（与 .py 顺序一致）。 */
export const CATEGORIES = [
  '(0,0)', '(1,0)', '(2,0)', '(0,1)', '(1,1)', '(2,1)', '(0,2)', '(1,2)', '(2,2)',
] as const

/** 一条评分对：[视觉评分, 语音评分]，二者均为 0/1/2。 */
export type ScorePair = [number, number]

/** 以「序号」为键的评分映射（工具1 / 工具2 通用）。 */
export type ToolMap = Map<string, ScorePair>

/** 一致性计算结果。 */
export interface ConsistencyResult {
  /** 有效断言总数 N */
  N: number
  /** 表面一致率（实际一致率）p0 */
  p0: number
  /** 偶然一致率 pe */
  pe: number
  /** Cohen's Kappa κ */
  kappa: number
  /** Landis & Koch 五级判读结论 */
  level: string
  /** 9 个分类标签（行/列表头） */
  categories: string[]
  /** 9×9 列联表（行=工具1，列=工具2） */
  matrix: number[][]
  /** 行边际 */
  rowMargins: number[]
  /** 列边际 */
  colMargins: number[]
  /** 对角线一致数（= Σ_k M[k][k]） */
  diagonal: number
}

/** 把单元格值规整为 0/1/2，否则返回 null（空串/非 0/1/2 均视为无效）。 */
function toScore(x: any): number | null {
  if (x === null || x === undefined) return null
  const s = String(x).trim()
  if (s === '') return null
  const n = Number(s)
  return n === 0 || n === 1 || n === 2 ? n : null
}

/** Landis & Koch (1977) 五级判读（与 .py `consistency_level` 一致）。 */
export function consistencyLevel(kappa: number): string {
  if (kappa >= 0.81) return '几乎完全一致 (Almost Perfect)'
  if (kappa >= 0.61) return '高度一致 (Substantial)'
  if (kappa >= 0.41) return '中等一致 (Moderate)'
  if (kappa >= 0.21) return '一般一致 (Fair)'
  return '轻微或无一致 (Slight/Poor)'
}

/**
 * 解析上传的「工具2」评分表（如 场景评分2.xlsx），返回「序号 → [视觉, 语音]」映射。
 * 自动定位同时含「序号 / 视觉评分 / 语音评分」的表头行（兼容顶部标题行/空行），
 * 仅保留序号非空且视觉、语音评分均为 0/1/2 的有效数据行。
 */
export function parseTool2File(file: File): Promise<ToolMap> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = (e) => {
      try {
        const data = new Uint8Array(e.target!.result as ArrayBuffer)
        const wb = XLSX.read(data, { type: 'array' })
        const ws = wb.Sheets[wb.SheetNames[0]]
        const rows = XLSX.utils.sheet_to_json<any[]>(ws, { header: 1, defval: '' })

        const headerIdx = rows.findIndex((r) => {
          const vals = r.map((x) => String(x ?? ''))
          return vals.includes('视觉评分') && vals.includes('语音评分') && vals.includes('序号')
        })
        if (headerIdx < 0) {
          reject(new Error('未找到同时包含「序号」「视觉评分」「语音评分」的表头行'))
          return
        }

        const header = rows[headerIdx].map((x) => String(x ?? ''))
        const seqCol = header.indexOf('序号')
        const visCol = header.indexOf('视觉评分')
        const voiCol = header.indexOf('语音评分')

        const map = new Map<string, ScorePair>()
        for (let i = headerIdx + 1; i < rows.length; i++) {
          const row = rows[i]
          const seq = String(row[seqCol] ?? '').trim()
          if (!seq) continue
          const v = toScore(row[visCol])
          const s = toScore(row[voiCol])
          if (v === null || s === null) continue
          map.set(seq, [v, s])
        }
        resolve(map)
      } catch (err: any) {
        reject(new Error('文件解析失败：' + (err?.message || err)))
      }
    }
    reader.onerror = () => reject(new Error('文件读取失败'))
    reader.readAsArrayBuffer(file)
  })
}

/**
 * 计算 Cohen's Kappa：按序号对齐两工具，仅保留双方都给出有效 0/1/2 视觉+语音评分的行，
 * 构造 9×9 列联表并计算 N / p0 / pe / κ。
 *
 * 当两工具没有可对齐的有效数据行时抛出 Error。
 */
export function computeConsistency(tool1: ToolMap, tool2: ToolMap): ConsistencyResult {
  const keys = Array.from(tool1.keys()).filter((k) => tool2.has(k))
  keys.sort()
  if (keys.length === 0) {
    throw new Error('两个工具没有可对齐的有效数据行（序号一致）')
  }

  const idx: Record<string, number> = {}
  CATEGORIES.forEach((c, i) => {
    idx[c] = i
  })

  const K = CATEGORIES.length
  const matrix = Array.from({ length: K }, () => Array(K).fill(0) as number[])
  const rowMargins = Array(K).fill(0) as number[]
  const colMargins = Array(K).fill(0) as number[]

  let diagonal = 0
  for (const k of keys) {
    const p1 = tool1.get(k)!
    const p2 = tool2.get(k)!
    const a = idx[`(${p1[0]},${p1[1]})`]
    const b = idx[`(${p2[0]},${p2[1]})`]
    matrix[a][b] += 1
    rowMargins[a] += 1
    colMargins[b] += 1
    if (a === b) diagonal += 1
  }

  const N = keys.length
  const p0 = diagonal / N
  let pe = 0
  for (let i = 0; i < K; i++) {
    pe += (rowMargins[i] / N) * (colMargins[i] / N)
  }
  const kappa = pe !== 1.0 ? (p0 - pe) / (1 - pe) : 0.0

  return {
    N,
    p0,
    pe,
    kappa,
    level: consistencyLevel(kappa),
    categories: [...CATEGORIES],
    matrix,
    rowMargins,
    colMargins,
    diagonal,
  }
}
