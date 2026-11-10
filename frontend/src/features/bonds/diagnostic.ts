import { oneOf, nullable, text, integer, bool, list, record, shape, invalid } from '../read/decode'
import type { ReadTransport } from '../read/resource'

const update = oneOf('UNKNOWN', 'NO_RECORDS', 'UNCHANGED', 'CHANGED')
const outcome = oneOf('UNKNOWN', 'RUNNING', 'SUCCEEDED', 'FAILED', 'DEFERRED', 'PARTIAL')
const event = shape({ phase: text, at: text, elapsed_ms: integer })
const decode = shape({ run_id: nullable(text), attempt: nullable(integer), scheduled_slot: nullable(text),
  query_date: nullable(text), checked_at: nullable(text), phase: nullable(text), update_state: update, outcome,
  reason: nullable(text), failure_category: nullable(text), failure_domain: nullable(text),
  request_sent: bool, response_received: bool, http_status: nullable(integer), row_count: nullable(integer), events: list(event) })
export async function readDiagnostic(client: ReadTransport) {
  const raw = record(await client.request('/api/v1/bonds/quote-diagnostic/'))
  if (raw.schema_version !== 'abc-quote-diagnostic-v1') return invalid()
  const data = decode(raw.data)
  if (data.events.length > 32 || data.reason && !/^SOURCE05_[A-Z0-9_]{1,80}$/.test(data.reason)) return invalid()
  return data
}
export const updateNames = { UNKNOWN: '无法判断是否更新', NO_RECORDS: '本次无报价记录', UNCHANGED: '没有新信息', CHANGED: '发现新信息' }
export const outcomeNames = { UNKNOWN: '尚未取得诊断', RUNNING: '处理中', SUCCEEDED: '检查完成', FAILED: '采集失败', DEFERRED: '按计划跳过', PARTIAL: '报价已取得，后续处理失败' }
const phases: Record<string, string> = { ADMISSION: '准入检查', BROWSER_START: '启动浏览器', DNS: '解析源站地址',
  CDP_SETUP: '连接浏览器', NAVIGATE: '打开官网', BANK_SELECT: '选择农业银行', DATE_SELECT: '打开日期控件',
  DATE_PICK: '选择查询日期', WAIT_RESPONSE: '等待报价响应', RESPONSE_BODY: '读取响应', SCHEMA: '校验响应格式',
  UI_BINDING: '核对银行与查询日期', RAW_ARCHIVE: '保存原始证据', CANDIDATE_VALIDATION: '校验报价',
  COMPARE: '比较新旧信息', PUBLISH: '保存报价', REFERENCE: '补齐债券资料', CLOSE: '关闭浏览器', DONE: '完成' }
export const phaseName = (phase: string | null) => phase ? phases[phase] ?? '未分类阶段' : '尚未记录'
export function diagnosticReason(reason: string | null) {
  if (!reason) return ''
  const code = reason.replace(/^SOURCE05_/, '')
  const names: Record<string, string> = { NO_RECORDS: '已完成当天查询，当前响应没有报价记录；继续保留上次有效报价。',
    UNCHANGED: '有效报价与上次相同。', PUBLISHED: '有效报价已保存。', NO_ACCEPTED_SIDES: '取得响应，但没有可接受的买卖侧报价。',
    UI_CAPTURE_TIMEOUT: '在限定时间内未完成页面、银行或查询日期核对，无法判断今天是否发布报价。',
    CDP_TIMEOUT: '浏览器操作超时；最后完成的步骤见诊断记录。', QUOTE_WIRE_TIMEOUT: '报价响应超时，无法判断源站是否更新。',
    DB_LOCKED: '本地数据库正被占用，保存未完成。', DATABASE_ERROR: '本地数据库处理失败。',
    QUOTE_SCHEMA_SECURITY: '源站响应格式未通过校验。', QUOTE_MIME: '响应内容类型不符合要求。',
    INTERRUPTED: '本轮未生成终态记录，作业已中断；无法据此判断是否更新。',
    NOT_OBSERVED: '本轮尚无诊断记录，不能据此判断是否更新。', DIAGNOSTIC_INVALID: '诊断记录损坏或与当前轮次不符。',
    DIAGNOSTIC_ROOT_UNAVAILABLE: '诊断存储未绑定当前数据库。', BUDGET_UNAVAILABLE: '本轮预算或时间窗口不可用，等待下一计划轮次。',
    BROWSER_UNAVAILABLE: '本地浏览器不可用。', BROWSER_LAUNCH_FAILED: '本地浏览器启动失败。',
    NETWORK: '连接源站失败。', DNS: '源站地址解析失败。', CONNECT: '源站连接失败。', CONNECT_TIMEOUT: '源站连接超时。',
    TLS: '源站加密连接失败。', TLS_VERIFY: '源站证书校验失败。', UNCLASSIFIED: '发生尚未分类的故障，需按最后阶段排查。' }
  if (/^HTTP_\d{3}$/.test(code)) return code === 'HTTP_429' ? '源站限制请求频率，等待下一合法轮次。' : `源站返回 HTTP ${code.slice(5)}，不能据此判断没有新报价。`
  return names[code] ?? '本轮未完成，请结合诊断阶段和原因代码排查。'
}
