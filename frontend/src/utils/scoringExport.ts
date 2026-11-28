import * as XLSX from 'xlsx'
import { EXPORT_COLUMNS, rowNo, type ScoringRow } from './scoringImporter'

// 单行评分结果
export interface ScoringResult {
  rowNo: string
  visualScore: number | null
  voiceScore: number | null
  briefBasis: string
  taskType: string
  leafNode: string
  evidence: string
}

/**
 * 将源行 + 评分结果导出为《场景评分.xlsx》格式（源表前 14 列 + 6 评分列）。
 * @param rows    源表所有行
 * @param results 以 rowNo 为键的评分结果 Map
 * @param fileName 下载文件名
 */
export function exportScoring(
  rows: ScoringRow[],
  results: Map<string, ScoringResult>,
  fileName = '场景评分.xlsx',
) {
  const data = rows.map((r) => {
    const no = rowNo(r)
    const res = results.get(no)
    const obj: Record<string, any> = {}
    for (const c of EXPORT_COLUMNS) {
      if (c === '视觉评分') obj[c] = res?.visualScore ?? ''
      else if (c === '语音评分') obj[c] = res?.voiceScore ?? ''
      else if (c === '简短依据') obj[c] = res?.briefBasis ?? ''
      else if (c === '任务类型') obj[c] = res?.taskType ?? ''
      else if (c === '逻辑叶节点') obj[c] = res?.leafNode ?? ''
      else if (c === '证据、补全依据或设计缺失') obj[c] = res?.evidence ?? ''
      else obj[c] = r[c] ?? ''
    }
    return obj
  })
  const ws = XLSX.utils.json_to_sheet(data, { header: EXPORT_COLUMNS })
  const wb = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(wb, ws, 'Sheet')
  XLSX.writeFile(wb, fileName)
}
