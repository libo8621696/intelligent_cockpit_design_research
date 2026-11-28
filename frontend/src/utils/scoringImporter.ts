import * as XLSX from 'xlsx'

// 源表（整体表格_20260702.xlsx）行：以中文列名为键
export type ScoringRow = Record<string, any>

// 源表前 14 列（与《场景评分.xlsx》源列一致）
export const SOURCE_COLUMNS = [
  '场景大类',
  '序号',
  '细分名称',
  '场景定义',
  '交互描述',
  '运行阶段',
  '运行环境',
  '飞机状态',
  '涉及飞行机组方',
  '与飞行机组相关的参与方',
  '涉及飞机本身系统',
  '交互活动',
  '交互需求',
  '交互指令文本',
]

// 评分列（6 个）
export const SCORING_COLUMNS = [
  '视觉评分',
  '语音评分',
  '简短依据',
  '任务类型',
  '逻辑叶节点',
  '证据、补全依据或设计缺失',
]

// 导出格式 = 源表前 14 列 + 6 个评分列
export const EXPORT_COLUMNS = [...SOURCE_COLUMNS, ...SCORING_COLUMNS]

// 左侧表格展示的关键列
export const DISPLAY_COLUMNS = [
  '序号',
  '细分名称',
  '场景大类',
  '运行阶段',
  '涉及飞机本身系统',
  '交互活动',
  '交互指令文本',
]

export function rowNo(row: ScoringRow): string {
  return String(row['序号'] ?? row['编号'] ?? '').trim()
}

/** 解析源表 xlsx / xls / csv，返回按行（以表头为键）的数组。 */
export function parseSourceFile(file: File): Promise<ScoringRow[]> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = (e) => {
      try {
        const data = new Uint8Array(e.target!.result as ArrayBuffer)
        const wb = XLSX.read(data, { type: 'array' })
        const ws = wb.Sheets[wb.SheetNames[0]]
        const rows = XLSX.utils.sheet_to_json<ScoringRow>(ws, { defval: '' })
        resolve(rows)
      } catch (err: any) {
        reject(new Error('文件解析失败：' + (err?.message || err)))
      }
    }
    reader.onerror = () => reject(new Error('文件读取失败'))
    reader.readAsArrayBuffer(file)
  })
}
