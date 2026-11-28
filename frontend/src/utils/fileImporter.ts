import * as XLSX from 'xlsx'

// 定义场景数据的接口
export interface Scenario {
  id: number
  category: string        // 场景类别
  code: string            // 编号
  subScenario: string     // 细分场景
  flightPhase: string     // 飞行阶段
  flightEnv: string       // 飞行环境
  aircraftStatus: string  // 飞机状态
  crewInvolved: string    // 涉及机组方
  relatedParticipants: string  // 参与方
  interactionCommands: string   // 交互指令
  cmdResponseTime: number       // 语音交互指令响应时间 (s)
  cmdAccuracy: number           // 语音交互准确率 (%)
  touchResponseTime: number     // 触控交互响应时间 (s)
  touchAccuracy: number         // 触控交互准确率 (%)
  perceptionResponseTime: number // 视觉交互响应时间 (s)
  perceptionAccuracy: number     // 视觉交互准确率 (%)
  aircraftSystems?: string      // 涉及飞机系统 (可选)
  scenarioDesc?: string         // 场景描述 (可选)
  scenarioElements?: string     // 场景要素 (可选)
  interactionActivities?: string // 交互活动 (可选)
  interactionConstraints?: string // 交互约束 (可选)
}

// 定义导入结果类型
export interface ImportResult {
  success: boolean
  data?: Scenario[]
  error?: string
  warnings?: string[]
  summary?: {
    totalRows: number
    validRows: number
    invalidRows: number
    skippedRows: number
  }
}

// 定义验证错误
export interface ValidationError {
  row: number
  field: string
  message: string
  value?: any
}

// 列名映射：将用户的各种列名变体映射到标准字段名
// 键：用户文件中可能出现的列名（统一格式：括号内无空格）
// 值：标准字段名 (category, code, subScenario 等)
const COLUMN_MAPPING: Record<string, string> = {
  // 场景类别
  '场景大类': 'category',
  '场景类别': 'category',
  '类别': 'category',

  // 编号
  '序号': 'code',
  '编号': 'code',
  '场景编号': 'code',

  // 细分场景
  '细分名称': 'subScenario',
  '细分场景': 'subScenario',
  '场景名称': 'subScenario',
  '名称': 'subScenario',

  // 飞行阶段
  '运行阶段': 'flightPhase',
  '飞行阶段': 'flightPhase',
  '阶段': 'flightPhase',

  // 飞行环境
  '运行环境': 'flightEnv',
  '飞行环境': 'flightEnv',
  '环境': 'flightEnv',

  // 飞机状态
  '飞机状态': 'aircraftStatus',
  '状态': 'aircraftStatus',

  // 涉及机组方
  '涉及飞行机组方': 'crewInvolved',
  '涉及机组方': 'crewInvolved',
  '涉及机组': 'crewInvolved',

  // 参与方
  '与飞行机组相关的参与方': 'relatedParticipants',
  '参与方': 'relatedParticipants',
  '相关参与方': 'relatedParticipants',
  '相关方': 'relatedParticipants',

  // 交互指令
  '交互指令': 'interactionCommands',
  '指令': 'interactionCommands',

  // 语音交互响应时间（统一格式：括号内无空格）
  '语音交互延时 (s)': 'cmdResponseTime',
  '语音交互指令响应时间 (s)': 'cmdResponseTime',
  '语音响应时间 (s)': 'cmdResponseTime',
  '语音延时 (s)': 'cmdResponseTime',

  // 语音交互准确率（统一格式：括号内无空格）
  '语音交互识别准确率 (%)': 'cmdAccuracy',
  '语音交互准确率 (%)': 'cmdAccuracy',
  '语音准确率 (%)': 'cmdAccuracy',
  '语音识别准确率 (%)': 'cmdAccuracy',

  // 触控交互响应时间（统一格式：括号内无空格）
  '触控交互延时 (s)': 'touchResponseTime',
  '触控交互响应时间 (s)': 'touchResponseTime',
  '触控响应时间 (s)': 'touchResponseTime',
  '触控延时 (s)': 'touchResponseTime',

  // 触控交互准确率（统一格式：括号内无空格）
  '触控交互准确率 (%)': 'touchAccuracy',
  '触控准确率 (%)': 'touchAccuracy',

  // 视觉/感知交互响应时间（统一格式：括号内无空格）
  '感知交互延时 (s)': 'perceptionResponseTime',
  '视觉交互响应时间 (s)': 'perceptionResponseTime',
  '感知交互响应时间 (s)': 'perceptionResponseTime',
  '视觉响应时间 (s)': 'perceptionResponseTime',
  '感知响应时间 (s)': 'perceptionResponseTime',

  // 视觉/感知交互准确率（统一格式：括号内无空格）
  '感知交互准确率 (%)': 'perceptionAccuracy',
  '视觉交互准确率 (%)': 'perceptionAccuracy',
  '感知准确率 (%)': 'perceptionAccuracy',
  '视觉准确率 (%)': 'perceptionAccuracy',

  // 可选字段
  '涉及飞机本身系统': 'aircraftSystems',
  '涉及飞机系统': 'aircraftSystems',
  '飞机系统': 'aircraftSystems',
  '场景定义': 'scenarioDesc',
  '场景描述': 'scenarioDesc',
  '交互活动': 'interactionActivities',
  '交互需求': 'interactionConstraints',
  '交互约束': 'interactionConstraints',
}

// 必需字段列表（用于格式验证）- 使用标准字段名
const REQUIRED_FIELDS = [
  { key: 'category', name: '场景类别' },
  { key: 'code', name: '编号' },
  { key: 'subScenario', name: '细分场景' },
  { key: 'flightPhase', name: '飞行阶段' },
  { key: 'flightEnv', name: '飞行环境' },
  { key: 'aircraftStatus', name: '飞机状态' },
  { key: 'crewInvolved', name: '涉及机组方' },
  { key: 'relatedParticipants', name: '参与方' },
  { key: 'interactionCommands', name: '交互指令' },
  { key: 'cmdResponseTime', name: '语音交互响应时间' },
  { key: 'cmdAccuracy', name: '语音交互准确率' },
  { key: 'touchResponseTime', name: '触控交互响应时间' },
  { key: 'touchAccuracy', name: '触控交互准确率' },
  { key: 'perceptionResponseTime', name: '视觉交互响应时间' },
  { key: 'perceptionAccuracy', name: '视觉交互准确率' },
]

// 飞行阶段有效值（包括组合值）
const VALID_FLIGHT_PHASES = [
  '航前', '推出', '滑行', '起飞', '爬升', '巡航', '下降', '进近', '着陆', '复飞', '航后',
  '推出/牵引', '滑行/推出', '进近/着陆', '起飞/爬升', '下降/进近'
]

// 飞行环境有效值
const VALID_FLIGHT_ENVS = ['正常', '异常', '紧急']

// 是否字段的有效值
const VALID_YES_NO = ['是', '否']

/**
 * 读取文件并转换为 ArrayBuffer
 */
function readFileAsArrayBuffer(file: File): Promise<ArrayBuffer> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = (e) => {
      if (e.target?.result) {
        resolve(e.target.result as ArrayBuffer)
      } else {
        reject(new Error('文件读取失败'))
      }
    }
    reader.onerror = () => reject(new Error('文件读取错误'))
    reader.readAsArrayBuffer(file)
  })
}

/**
 * 读取 CSV 文件内容
 */
function readCSVFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = (e) => {
      if (e.target?.result) {
        resolve(e.target.result as string)
      } else {
        reject(new Error('文件读取失败'))
      }
    }
    reader.onerror = () => reject(new Error('文件读取错误'))
    reader.readAsText(file, 'UTF-8')
  })
}

/**
 * 解析 XLSX 文件
 */
async function parseXLSX(file: File): Promise<ImportResult> {
  try {
    const buffer = await readFileAsArrayBuffer(file)
    const workbook = XLSX.read(buffer, { type: 'array' })

    const firstSheetName = workbook.SheetNames[0]
    if (!firstSheetName) {
      return { success: false, error: 'Excel 文件中没有工作表' }
    }

    const worksheet = workbook.Sheets[firstSheetName]
    const jsonData: any[] = XLSX.utils.sheet_to_json(worksheet, {
      defval: '',
      raw: false,
    })

    if (jsonData.length === 0) {
      return { success: false, error: 'Excel 文件中没有数据' }
    }

    return validateAndTransformData(jsonData)
  } catch (err: any) {
    return { success: false, error: `Excel 文件解析失败：${err.message}` }
  }
}

/**
 * 解析 CSV 文件
 */
async function parseCSV(file: File): Promise<ImportResult> {
  try {
    const csvText = await readCSVFile(file)
    const workbook = XLSX.read(csvText, { type: 'string' })

    const firstSheetName = workbook.SheetNames[0]
    if (!firstSheetName) {
      return { success: false, error: 'CSV 文件解析失败' }
    }

    const worksheet = workbook.Sheets[firstSheetName]
    const jsonData: any[] = XLSX.utils.sheet_to_json(worksheet, {
      defval: '',
      raw: false,
    })

    if (jsonData.length === 0) {
      return { success: false, error: 'CSV 文件中没有数据' }
    }

    return validateAndTransformData(jsonData)
  } catch (err: any) {
    return { success: false, error: `CSV 文件解析失败：${err.message}` }
  }
}

/**
 * 规范化列名：移除括号内的所有空格
 * 将 '延时 (s )'、'延时 (s)'、'延时 (s)' 都规范化为 '延时 (s)'
 */
function normalizeColumnName(name: string): string {
  return name.replace(/\(\s*/g, '(').replace(/\s*\)/g, ')')
}

/**
 * 将原始数据行的列名映射到标准字段名
 */
function mapRowColumns(row: any): any {
  const mappedRow: any = {}

  for (const [originalKey, value] of Object.entries(row)) {
    // 先尝试直接匹配
    let standardKey = COLUMN_MAPPING[originalKey]

    // 如果没有找到，尝试规范化后匹配
    if (!standardKey) {
      const normalizedKey = normalizeColumnName(originalKey)
      standardKey = COLUMN_MAPPING[normalizedKey]
    }

    if (standardKey) {
      mappedRow[standardKey] = value
    } else {
      mappedRow[originalKey] = value
    }
  }

  return mappedRow
}

/**
 * 验证并转换数据
 */
function validateAndTransformData(rawData: any[]): ImportResult {
  const scenarios: Scenario[] = []
  const warnings: string[] = []
  const errors: ValidationError[] = []
  let validCount = 0
  let invalidCount = 0
  let skippedCount = 0

  // 首先映射第一行的列名
  if (rawData.length > 0) {
    const originalHeaders = Object.keys(rawData[0])
    const mappedHeaders = Object.keys(mapRowColumns(rawData[0]))

    // 检查是否包含所有必需字段（通过映射后）
    const missingFields = REQUIRED_FIELDS.filter(f => !mappedHeaders.includes(f.key))

    if (missingFields.length > 0) {
      const userHeaders = originalHeaders.join('、')
      return {
        success: false,
        error: `文件缺少必需列：${missingFields.map(f => f.name).join('、')}\n\n提示：请确保文件包含以下必需列（列名可以有不同表述）：\n• 场景类别（或：场景大类、类别）\n• 编号（或：序号、场景编号）\n• 细分场景（或：细分名称、场景名称）\n• 飞行阶段（或：运行阶段、阶段）\n• 飞行环境（或：运行环境、环境）\n• 飞机状态\n• 涉及机组方（或：涉及飞行机组方）\n• 参与方（或：与飞行机组相关的参与方）\n• 交互指令\n• 语音交互响应时间（或：语音交互延时）\n• 语音交互准确率（或：语音交互识别准确率）\n• 触控交互响应时间（或：触控交互延时）\n• 触控交互准确率\n• 视觉交互响应时间（或：感知交互延时）\n• 视觉交互准确率（或：感知交互准确率）\n\n当前文件列名：${userHeaders}`,
        summary: {
          totalRows: rawData.length,
          validRows: 0,
          invalidRows: 0,
          skippedRows: 0
        }
      }
    }
  }

  // 处理每一行数据
  rawData.forEach((row: any, index: number) => {
    const rowNum = index + 2
    const rowErrors: ValidationError[] = []
    const mappedRow = mapRowColumns(row)

    // 检查必需字段
    for (const field of REQUIRED_FIELDS) {
      const value = mappedRow[field.key]

      if (!(field.key in mappedRow)) {
        rowErrors.push({
          row: rowNum,
          field: field.name,
          message: '字段缺失'
        })
        continue
      }

      if (value === null || value === undefined || value === '') {
        rowErrors.push({
          row: rowNum,
          field: field.name,
          message: '字段不能为空',
          value: null
        })
      }
    }

    if (rowErrors.length > 0) {
      errors.push(...rowErrors)
      invalidCount++
      warnings.push(`第${rowNum}行：存在${rowErrors.length}个必填字段错误，已跳过`)
    } else {
      // 验证飞行阶段
      const flightPhase = String(mappedRow.flightPhase || '').trim()
      if (flightPhase && !VALID_FLIGHT_PHASES.includes(flightPhase)) {
        warnings.push(`第${rowNum}行：飞行阶段"${flightPhase}"不是有效值，已保留原值`)
      }

      // 验证飞行环境
      const flightEnv = String(mappedRow.flightEnv || '').trim()
      if (flightEnv && !VALID_FLIGHT_ENVS.includes(flightEnv)) {
        warnings.push(`第${rowNum}行：飞行环境"${flightEnv}"不是有效值，已保留原值`)
      }

      // 验证是否字段
      const crewInvolved = String(mappedRow.crewInvolved || '').trim()
      if (crewInvolved && !VALID_YES_NO.includes(crewInvolved)) {
        warnings.push(`第${rowNum}行：涉及机组方"${crewInvolved}"不是有效值（应为"是"或"否"），已保留原值`)
      }

      // 验证数值字段
      const numericFields = [
        { key: 'cmdResponseTime', name: '语音交互响应时间' },
        { key: 'cmdAccuracy', name: '语音交互准确率' },
        { key: 'touchResponseTime', name: '触控交互响应时间' },
        { key: 'touchAccuracy', name: '触控交互准确率' },
        { key: 'perceptionResponseTime', name: '视觉交互响应时间' },
        { key: 'perceptionAccuracy', name: '视觉交互准确率' },
      ]

      for (const nf of numericFields) {
        const numValue = parseFloat(mappedRow[nf.key])
        if (isNaN(numValue)) {
          warnings.push(`第${rowNum}行：${nf.name}不是有效数字，已设为 0`)
        }
      }

      // 转换数据
      const scenario: Scenario = {
        id: mappedRow.id || (scenarios.length + 1),
        category: String(mappedRow.category || '').trim(),
        code: String(mappedRow.code || '').trim(),
        subScenario: String(mappedRow.subScenario || '').trim(),
        flightPhase: flightPhase,
        flightEnv: flightEnv,
        aircraftStatus: String(mappedRow.aircraftStatus || '').trim(),
        crewInvolved: crewInvolved,
        relatedParticipants: String(mappedRow.relatedParticipants || '').trim(),
        interactionCommands: String(mappedRow.interactionCommands || '').trim(),
        cmdResponseTime: parseFloat(mappedRow.cmdResponseTime) || 0,
        cmdAccuracy: parseFloat(mappedRow.cmdAccuracy) || 0,
        touchResponseTime: parseFloat(mappedRow.touchResponseTime) || 0,
        touchAccuracy: parseFloat(mappedRow.touchAccuracy) || 0,
        perceptionResponseTime: parseFloat(mappedRow.perceptionResponseTime) || 0,
        perceptionAccuracy: parseFloat(mappedRow.perceptionAccuracy) || 0,
        aircraftSystems: mappedRow.aircraftSystems ? String(mappedRow.aircraftSystems).trim() : undefined,
        scenarioDesc: mappedRow.scenarioDesc ? String(mappedRow.scenarioDesc).trim() : undefined,
        scenarioElements: mappedRow.scenarioElements ? String(mappedRow.scenarioElements).trim() : undefined,
        interactionActivities: mappedRow.interactionActivities ? String(mappedRow.interactionActivities).trim() : undefined,
        interactionConstraints: mappedRow.interactionConstraints ? String(mappedRow.interactionConstraints).trim() : undefined,
      }

      scenarios.push(scenario)
      validCount++
    }
  })

  // 重新分配 ID，确保连续
  scenarios.forEach((s, i) => {
    s.id = i + 1
  })

  return {
    success: true,
    data: scenarios,
    warnings: warnings.length > 0 ? warnings : undefined,
    summary: {
      totalRows: rawData.length,
      validRows: validCount,
      invalidRows: invalidCount,
      skippedRows: skippedCount
    }
  }
}

/**
 * 主导入函数
 */
export async function importFile(file: File): Promise<ImportResult> {
  const fileName = file.name.toLowerCase()
  let result: ImportResult

  if (fileName.endsWith('.xlsx') || fileName.endsWith('.xls')) {
    result = await parseXLSX(file)
  } else if (fileName.endsWith('.csv')) {
    result = await parseCSV(file)
  } else {
    return {
      success: false,
      error: '不支持的文件格式。请上传 .xlsx 或 .csv 文件'
    }
  }

  if (result.success && result.data && result.data.length === 0) {
    return {
      success: false,
      error: '文件中没有有效的数据记录'
    }
  }

  return result
}

/**
 * 获取文件导入的提示信息
 */
export function getImportFormatInfo(): string {
  return `
支持的文件格式：
• .xlsx / .xls (Excel 文件)
• .csv (逗号分隔值文件)

必需列（表头，支持多种表述方式）：
• 场景类别（或：场景大类、类别）
• 编号（或：序号、场景编号）
• 细分场景（或：细分名称、场景名称）
• 飞行阶段（或：运行阶段、阶段）
• 飞行环境（或：运行环境、环境）
• 飞机状态
• 涉及机组方（或：涉及飞行机组方）
• 参与方（或：与飞行机组相关的参与方）
• 交互指令
• 语音交互响应时间（或：语音交互延时）
• 语音交互准确率（或：语音交互识别准确率）
• 触控交互响应时间（或：触控交互延时）
• 触控交互准确率
• 视觉交互响应时间（或：感知交互延时）
• 视觉交互准确率（或：感知交互准确率）

可选列：
• 涉及飞机系统
• 场景描述
• 场景要素
• 交互活动
• 交互约束

有效值参考：
• 飞行阶段：航前、推出、滑行、起飞、爬升、巡航、下降、进近、着陆、复飞、航后
• 飞行环境：正常、异常、紧急
• 涉及机组方：是、否

数值字段：
• 响应时间字段应为数字（秒）
• 准确率字段应为数字（百分比）
  `.trim()
}
