/**
 * Matches backend `format_tool_result_for_display` in graphs/mode2_tools.py
 * so the UI can render pickers even if SSE `selection_list` is missing.
 */

export type TelegramChatRow = {
  index: number
  chat_id: number
  name: string
  chat_type: string
}

export type EmailContactRow = {
  index: number
  name: string
  email: string
}

export type TelegramMessageRow = {
  chat_name: string
  sender_name: string
  message_text: string
}

export type SelectionListData =
  | { kind: "telegram_chats"; items: TelegramChatRow[] }
  | { kind: "email_contacts"; items: EmailContactRow[] }
  | { kind: "telegram_messages"; items: TelegramMessageRow[] }

const TELEGRAM_LINE =
  /^(\d+)\.\s+(.+?)\s+\(ID:\s*(-?\d+),\s*Type:\s*([^)]+)\)\s*$/
const EMAIL_LINE = /^(\d+)\.\s*(.+?)\s+<([^>]+)>\s*$/
const MSG_LINE = /^\[([^\]]+)\]\s+([^:]+):\s*(.*)$/

export function parseSelectionListFromContent(
  content: string
): SelectionListData | null {
  if (!content.trim()) return null

  if (content.includes("Here are your saved Telegram chats:")) {
    const items = parseTelegramLines(content)
    return items.length ? { kind: "telegram_chats", items } : null
  }

  if (content.includes("Here are your saved email contacts:")) {
    const items = parseEmailLines(content)
    return items.length ? { kind: "email_contacts", items } : null
  }

  if (content.includes("Here are the recent Telegram messages:")) {
    const items = parseMessageLines(content)
    return items.length ? { kind: "telegram_messages", items } : null
  }

  return null
}

function parseTelegramLines(content: string): TelegramChatRow[] {
  const lines = content.split("\n")
  const items: TelegramChatRow[] = []
  let inBlock = false
  for (const line of lines) {
    if (line.includes("Here are your saved Telegram chats:")) {
      inBlock = true
      continue
    }
    if (!inBlock) continue
    if (
      line.startsWith("Reply with") ||
      line.startsWith("Please tell me") ||
      line.trim() === ""
    ) {
      if (items.length > 0 && line.trim() === "") break
      continue
    }
    const m = line.match(TELEGRAM_LINE)
    if (m) {
      items.push({
        index: Number(m[1]),
        name: m[2].trim(),
        chat_id: Number(m[3]),
        chat_type: m[4].trim(),
      })
    }
  }
  return items
}

function parseEmailLines(content: string): EmailContactRow[] {
  const lines = content.split("\n")
  const items: EmailContactRow[] = []
  let inBlock = false
  for (const line of lines) {
    if (line.includes("Here are your saved email contacts:")) {
      inBlock = true
      continue
    }
    if (!inBlock) continue
    if (line.startsWith("Please tell me") || line.trim() === "") {
      if (items.length > 0 && line.trim() === "") break
      continue
    }
    const m = line.match(EMAIL_LINE)
    if (m) {
      items.push({
        index: Number(m[1]),
        name: m[2].trim(),
        email: m[3].trim(),
      })
    }
  }
  return items
}

function parseMessageLines(content: string): TelegramMessageRow[] {
  const lines = content.split("\n")
  const items: TelegramMessageRow[] = []
  let inBlock = false
  for (const line of lines) {
    if (line.includes("Here are the recent Telegram messages:")) {
      inBlock = true
      continue
    }
    if (!inBlock) continue
    const m = line.match(MSG_LINE)
    if (m) {
      items.push({
        chat_name: m[1].trim(),
        sender_name: m[2].trim(),
        message_text: m[3] ?? "",
      })
    }
  }
  return items
}

export function normalizeSelectionListPayload(payload: {
  kind?: string
  items?: unknown[]
}): SelectionListData | null {
  const { kind, items } = payload
  if (!kind || !Array.isArray(items) || items.length === 0) return null
  if (kind === "telegram_chats")
    return { kind: "telegram_chats", items: items as TelegramChatRow[] }
  if (kind === "email_contacts")
    return { kind: "email_contacts", items: items as EmailContactRow[] }
  if (kind === "telegram_messages")
    return { kind: "telegram_messages", items: items as TelegramMessageRow[] }
  return null
}
