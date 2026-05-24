"use client"

import { useState, useCallback, useRef } from "react"
import type { SelectionListData } from "@/lib/selectionList"
import { normalizeSelectionListPayload } from "@/lib/selectionList"

export type ChatMode = 1 | 2 | 3

export type SSEEventType =
  | "token"
  | "plan"
  | "confirm"
  | "confirm_workflow"
  | "workflow_saved"
  | "selection_list"
  | "step_status"
  | "suggest_save"
  | "done"
  | "error"

export type StepStatus = "planned" | "running" | "completed" | "failed" | "waiting" | "skipped"

export interface StepInfo {
  index: number
  tool: string
  description: string
  status: StepStatus
  needed?: string
}

export interface SSEEvent {
  type: SSEEventType
  payload: Record<string, any>
}

export interface Message {
  id: string
  role: "user" | "assistant"
  content: string
  metadata?: {
    workflow_found?: boolean
    workflow_name?: string
    workflow_saved?: boolean
    suggest_save?: boolean
  }
  confirmData?: {
    tool: string
    args: Record<string, any>
  }
  workflowConfirmData?: {
    workflow_name: string
    description: string
    schema: Record<string, any>
  }
  /** From SSE `selection_list` or parsed from assistant text (same shape as backend) */
  selectionList?: SelectionListData | null
  /** Step-by-step execution tracking */
  steps?: StepInfo[]
}

const API_BASE = "/api"
const SESSION_ID = Math.random().toString(36).substring(7)

export function useChat(mode: ChatMode) {
  const [messages, setMessages] = useState<Message[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [pendingConfirm, setPendingConfirm] = useState<{
    tool: string
    args: Record<string, any>
  } | null>(null)
  const [pendingWorkflowConfirm, setPendingWorkflowConfirm] = useState<{
    workflow_name: string
    description: string
    schema: Record<string, any>
  } | null>(null)
  const abortRef = useRef<AbortController | null>(null)

  const generateId = () => Math.random().toString(36).substring(7)

  const parseSSE = (line: string): SSEEvent | null => {
    if (!line.startsWith("data: ")) return null
    try {
      return JSON.parse(line.slice(6))
    } catch {
      return null
    }
  }

  const sendMessage = useCallback(
    async (content: string) => {
      if (!content.trim()) return

      // Add user message
      const userMsg: Message = {
        id: generateId(),
        role: "user",
        content: content.trim(),
      }
      setMessages((prev) => [...prev, userMsg])
      setIsLoading(true)
      setPendingConfirm(null)
      setPendingWorkflowConfirm(null)

      // Add placeholder for assistant
      const assistantId = generateId()
      setMessages((prev) => [
        ...prev,
        {
          id: assistantId,
          role: "assistant",
          content: "",
        },
      ])

      abortRef.current = new AbortController()

      try {
        const res = await fetch(`${API_BASE}/chat/`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Session-ID": SESSION_ID,
          },
          body: JSON.stringify({ mode, message: content.trim() }),
          signal: abortRef.current.signal,
        })

        if (!res.ok) {
          throw new Error(`HTTP ${res.status}: ${res.statusText}`)
        }

        const reader = res.body?.getReader()
        const decoder = new TextDecoder()
        let buffer = ""

        while (reader) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split("\n")
          buffer = lines.pop() || ""

          for (const line of lines) {
            const event = parseSSE(line)
            if (!event) continue

            switch (event.type) {
              case "token":
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantId
                      ? {
                          ...msg,
                          content: msg.content + (event.payload.content || ""),
                        }
                      : msg
                  )
                )
                break

              case "confirm":
                setPendingConfirm({
                  tool: event.payload.tool,
                  args: event.payload.args,
                })
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantId
                      ? {
                          ...msg,
                          confirmData: {
                            tool: event.payload.tool,
                            args: event.payload.args,
                          },
                        }
                      : msg
                  )
                )
                break

              case "confirm_workflow":
                setPendingWorkflowConfirm({
                  workflow_name: event.payload.workflow_name,
                  description: event.payload.description,
                  schema: event.payload.schema,
                })
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantId
                      ? {
                          ...msg,
                          workflowConfirmData: {
                            workflow_name: event.payload.workflow_name,
                            description: event.payload.description,
                            schema: event.payload.schema,
                          },
                        }
                      : msg
                  )
                )
                break

              case "workflow_saved":
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantId
                      ? {
                          ...msg,
                          metadata: {
                            ...msg.metadata,
                            workflow_saved: true,
                            workflow_name: event.payload.name,
                          },
                        }
                      : msg
                  )
                )
                break

              case "selection_list": {
                const data = normalizeSelectionListPayload(event.payload)
                if (!data) break
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantId
                      ? { ...msg, selectionList: data }
                      : msg
                  )
                )
                break
              }

              case "plan":
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantId
                      ? {
                          ...msg,
                          steps: (event.payload.steps || []).map(
                            (s: any) =>
                              ({
                                index: s.index,
                                tool: s.tool,
                                description: s.description,
                                status: "planned" as StepStatus,
                              })
                          ),
                        }
                      : msg
                  )
                )
                break

              case "step_status":
                setMessages((prev) =>
                  prev.map((msg) => {
                    if (msg.id !== assistantId) return msg
                    const steps = [...(msg.steps || [])]
                    const idx = steps.findIndex(
                      (s) => s.index === event.payload.index
                    )
                    const updated: StepInfo = {
                      index: event.payload.index,
                      tool: event.payload.tool,
                      description: event.payload.description,
                      status: event.payload.status,
                      needed: event.payload.needed,
                    }
                    if (idx >= 0) {
                      steps[idx] = updated
                    } else {
                      steps.push(updated)
                    }
                    return { ...msg, steps }
                  })
                )
                break

              case "suggest_save":
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantId
                      ? {
                          ...msg,
                          metadata: {
                            ...msg.metadata,
                            suggest_save: true,
                          },
                        }
                      : msg
                  )
                )
                break

              case "error":
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantId
                      ? {
                          ...msg,
                          content: `Error: ${event.payload.message || "Unknown error"}`,
                        }
                      : msg
                  )
                )
                break

              case "done":
                setIsLoading(false)
                break
            }
          }
        }
      } catch (err: any) {
        console.error("sendMessage error:", err)
        if (err.name !== "AbortError") {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantId
                ? { ...msg, content: `Error: ${err.message}` }
                : msg
            )
          )
        }
        setIsLoading(false)
      }
    },
    [mode]
  )

  const confirmTool = useCallback(
    async (
      assistantMessageId: string,
      tool: string,
      args: Record<string, any>
    ) => {
      setIsLoading(true)
      setPendingConfirm(null)

      abortRef.current = new AbortController()

      try {
        const resume = tool === "workflow_resume"
        const res = await fetch(
          resume
            ? `${API_BASE}/chat/confirm_workflow_resume/`
            : `${API_BASE}/chat/confirm/`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-Session-ID": SESSION_ID,
            },
            body: JSON.stringify(resume ? {} : { tool, args }),
            signal: abortRef.current.signal,
          }
        )

        if (!res.ok) {
          throw new Error(`HTTP ${res.status}: ${res.statusText}`)
        }

        const reader = res.body?.getReader()
        const decoder = new TextDecoder()
        let buffer = ""

        while (reader) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split("\n")
          buffer = lines.pop() || ""

          for (const line of lines) {
            const event = parseSSE(line)
            if (!event) continue

            switch (event.type) {
              case "token":
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantMessageId
                      ? {
                          ...msg,
                          content: msg.content + (event.payload.content || ""),
                          confirmData: undefined,
                        }
                      : msg
                  )
                )
                break

              case "selection_list": {
                const data = normalizeSelectionListPayload(event.payload)
                setIsLoading(false)
                if (!data) break
                setMessages((prev) =>
                  prev.map((msg) =>
                    msg.id === assistantMessageId
                      ? { ...msg, selectionList: data }
                      : msg
                  )
                )
                break
              }

              case "done":
                setIsLoading(false)
                break

              case "error":
                console.error("confirm tool error:", event.payload)
                setIsLoading(false)
                break
            }
          }
        }
      } catch (err: any) {
        console.error("confirmTool error:", err)
        if (err.name !== "AbortError") {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.id === assistantMessageId
                ? { ...msg, content: `Error: ${err.message}` }
                : msg
            )
          )
        }
        setIsLoading(false)
      }
    },
    []
  )

  const confirmWorkflow = useCallback(
    async (confirmed: boolean) => {
      console.log("confirmWorkflow called:", confirmed)
      setIsLoading(true)
      setPendingWorkflowConfirm(null)

      abortRef.current = new AbortController()

      try {
        const url = `${API_BASE}/chat/confirm_workflow/`
        console.log("Fetching:", url)

        const res = await fetch(url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Session-ID": SESSION_ID,
          },
          body: JSON.stringify({ confirmed }),
          signal: abortRef.current.signal,
        })

        console.log("Response status:", res.status)

        if (!res.ok) {
          const errorText = await res.text()
          console.error("Response error:", errorText)
          throw new Error(`HTTP ${res.status}: ${res.statusText}`)
        }

        const reader = res.body?.getReader()
        const decoder = new TextDecoder()
        let buffer = ""

        // Find the last assistant message to append to
        const lastAssistantId = messages
          .filter((m) => m.role === "assistant")
          .pop()?.id

        console.log("lastAssistantId:", lastAssistantId)

        while (reader) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })
          const lines = buffer.split("\n")
          buffer = lines.pop() || ""

          for (const line of lines) {
            const event = parseSSE(line)
            if (!event) continue

            console.log("Received event:", event.type, event.payload)

            switch (event.type) {
              case "token":
                if (lastAssistantId) {
                  setMessages((prev) =>
                    prev.map((msg) =>
                      msg.id === lastAssistantId
                        ? {
                            ...msg,
                            content:
                              msg.content + (event.payload.content || ""),
                            workflowConfirmData: undefined,
                          }
                        : msg
                    )
                  )
                }
                break

              case "workflow_saved":
                if (lastAssistantId) {
                  setMessages((prev) =>
                    prev.map((msg) =>
                      msg.id === lastAssistantId
                        ? {
                            ...msg,
                            metadata: {
                              ...msg.metadata,
                              workflow_saved: true,
                              workflow_name: event.payload.name,
                            },
                          }
                        : msg
                    )
                  )
                }
                break

              case "done":
                setIsLoading(false)
                break

              case "error":
                console.error("confirm workflow error:", event.payload)
                setIsLoading(false)
                break
            }
          }
        }
      } catch (err: any) {
        console.error("confirmWorkflow error:", err)
        if (err.name !== "AbortError") {
          setMessages((prev) =>
            prev.map((msg) =>
              msg.role === "assistant" &&
              msg.id === messages[messages.length - 1]?.id
                ? { ...msg, content: `Error: ${err.message}` }
                : msg
            )
          )
        }
        setIsLoading(false)
      }
    },
    [messages]
  )

  const cancelConfirm = useCallback(() => {
    setPendingConfirm(null)
    setPendingWorkflowConfirm(null)
    setMessages((prev) =>
      prev.map((msg) =>
        msg.role === "assistant" && (msg.confirmData || msg.workflowConfirmData)
          ? { ...msg, confirmData: undefined, workflowConfirmData: undefined }
          : msg
      )
    )
    setIsLoading(false)
  }, [])

  return {
    messages,
    isLoading,
    pendingConfirm,
    pendingWorkflowConfirm,
    sendMessage,
    confirmTool,
    confirmWorkflow,
    cancelConfirm,
  }
}
