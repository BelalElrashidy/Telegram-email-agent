from typing import TypedDict, List, Dict, Any, Optional
import json
import re
from langgraph.graph import StateGraph, END
from tools.llm import stream_llm
from tools.email import send_email, save_email_contact, get_email_list
from tools.telegram import send_telegram, get_telegram_chats, get_telegram_messages
from chat.models import Workflow

class Mode3State(TypedDict, total=False):
    messages: List[Dict[str, str]]
    response: str
    workflow: Optional[Dict[str, Any]]
    workflow_found: bool
    workflow_saved: bool
    workflow_name: Optional[str]
    pending_workflow: Optional[Dict[str, Any]]
    waiting_for_confirm: bool
    selection_list: Optional[Dict[str, Any]]
    steps_plan: List[Dict[str, Any]]
    steps_executed: List[Dict[str, Any]]
    steps_pending: List[Dict[str, Any]]
    suggest_save: bool


SYSTEM_PROMPT = """You are an automation assistant. The user describes a task, and you break it down into a sequence of tool calls.

CRITICAL RULES:
- ONLY use tool nodes. Do NOT create LLM/chat nodes.
- Each node should directly perform an action (send message, get list, etc.).
- Use the user's exact message content in tool args when possible.
- If the user says "send X to telegram", create a send_telegram node with message: "X".
- If the user says "send X to email", create a send_email node with body: "X".
- If email/subject/chat_ids are missing from the user's message, leave them as empty strings "".
- If user says "Use chat ID N" or "send to chat N", use that chat_id in send_telegram.
- If user says "Use email X" or "send to email X", use that email in send_email.

Available tools:
- send_email(to, subject, body) - Send email
- send_telegram(chat_ids, message) - Send Telegram message
- get_telegram_chats() - Get saved Telegram chats
- get_email_list() - Get saved email contacts
- get_telegram_messages(chat_id, limit) - Get recent telegram messages
- save_email_contact(email, name) - Save an email contact

Response format — ONLY JSON, no other text:
{
    "action": "execute",
    "steps": [
        {"tool": "tool_name", "args": {...}, "description": "what this step does"}
    ]
}

If the user explicitly asks to save this as a reusable workflow, use action: "save" and also include "workflow_name" and "description".
"""


def extract_json_from_text(text: str) -> Optional[Dict[str, Any]]:
    """Extract JSON from text, handling markdown code blocks."""
    code_block_pattern = r'```(?:json)?\s*\n?(.*?)\n?```'
    matches = re.findall(code_block_pattern, text, re.DOTALL)
    
    for match in matches:
        try:
            return json.loads(match.strip())
        except json.JSONDecodeError:
            continue
    
    brace_pattern = r'(\{[\s\S]*\})'
    matches = re.findall(brace_pattern, text)
    
    for match in matches:
        try:
            return json.loads(match)
        except json.JSONDecodeError:
            continue
    
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    
    return None


def _normalize_tool_name(tool_name: str) -> str:
    s = tool_name.strip().lower()
    s = re.sub(r"[\s_-]+", "_", s)
    return re.sub(r"_+", "_", s).strip("_")


def _extract_emails(text: str) -> List[str]:
    if not text:
        return []
    found = re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)
    seen = set()
    out: List[str] = []
    for e in found:
        el = e.lower()
        if el not in seen:
            seen.add(el)
            out.append(e)
    return out


def _extract_email_after_phrase(text: str) -> Optional[str]:
    if not text:
        return None
    m = re.search(
        r"\b(?:my\s+email\s+is|email\s*:|email\s+is)\s*([\w.+-]+@[\w.-]+\.[A-Za-z]{2,})",
        text,
        flags=re.I,
    )
    if m:
        return m.group(1).strip()
    return None


def _extract_message_body(user_text: str) -> str:
    t = (user_text or "").strip()
    if not t:
        return ""
    low = t.lower()
    if "my email is" in low:
        t = re.split(r"\bmy\s+email\s+is\b", t, maxsplit=1, flags=re.I)[0].strip()
        low = t.lower()
    for marker in ("saying ", "say ", "that says ", "message: ", "sends ", "send "):
        idx = low.find(marker)
        if idx != -1:
            frag = t[idx + len(marker) :].strip()
            frag = re.sub(r"\s+and\s*$", "", frag, flags=re.I)
            return frag.rstrip(".,!? ").strip() or ""
    m = re.search(r'["\']([^"\']+)["\']', user_text)
    if m:
        return m.group(1).strip()
    return ""


def _chat_ids_effectively_empty(chat_ids: Any) -> bool:
    if chat_ids is None:
        return True
    if isinstance(chat_ids, list):
        return len(chat_ids) == 0 or all(
            x is None or (isinstance(x, str) and not str(x).strip()) for x in chat_ids
        )
    if isinstance(chat_ids, str) and not chat_ids.strip():
        return True
    return False


def _extract_chat_id_from_text(text: str) -> Optional[int]:
    """Extract chat ID from text like 'Use chat ID 813722513' or 'send to chat 813722513'."""
    if not text:
        return None
    # Match "chat ID N" or "chat N" patterns
    patterns = [
        r"chat\s+id\s+(-?\d+)",
        r"send\s+to\s+chat\s+(-?\d+)",
        r"use\s+chat\s+(-?\d+)",
        r"to\s+chat\s+(-?\d+)",
    ]
    for pattern in patterns:
        m = re.search(pattern, text, re.I)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass
    return None


def _extract_email_from_use_text(text: str) -> Optional[str]:
    """Extract email from text like 'Use email user@example.com'."""
    if not text:
        return None
    emails = _extract_emails(text)
    if emails:
        return emails[0]
    return None


def execute_tool(tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a tool by its name with the given args dict."""
    try:
        tool_mapping = {
            "send_email": send_email,
            "email": send_email,
            "email_sender": send_email,
            "send_telegram": send_telegram,
            "telegram": send_telegram,
            "telegram_sender": send_telegram,
            "get_telegram_chats": get_telegram_chats,
            "get_telegram_messages": get_telegram_messages,
            "save_email_contact": save_email_contact,
            "get_email_list": get_email_list,
            "telegram_messenger": send_telegram,
            "telegram_receiver": get_telegram_messages,
        }

        raw = tool_name.strip().lower()
        norm = _normalize_tool_name(tool_name)
        func = tool_mapping.get(raw) or tool_mapping.get(norm)

        if not func:
            return {"success": False, "error": f"Unknown tool: {tool_name}"}

        return func(**args)

    except Exception as e:
        return {"success": False, "error": str(e)}


def _enrich_step_args(step: Dict[str, Any], user_transcript: str) -> Dict[str, Any]:
    """Fill missing args from user transcript."""
    tool_name = step.get("tool", "")
    args = dict(step.get("args") or {})
    norm = _normalize_tool_name(tool_name)
    
    # Check if user said "Use chat ID N" in their message
    explicit_chat_id = _extract_chat_id_from_text(user_transcript)
    explicit_email = _extract_email_from_use_text(user_transcript)
    
    if norm in ("send_email", "email", "email_sender"):
        if not args.get("to") and explicit_email:
            args["to"] = explicit_email
        if not args.get("to"):
            explicit = _extract_email_after_phrase(user_transcript)
            if explicit:
                args["to"] = explicit
        if not args.get("to"):
            emails = _extract_emails(user_transcript)
            if emails:
                args["to"] = emails[0]
        if not args.get("subject"):
            args["subject"] = "Hello"
        if not args.get("body"):
            body = _extract_message_body(user_transcript)
            args["body"] = body if body else "How are you?"
    
    if norm in ("send_telegram", "telegram", "telegram_sender", "telegram_messenger"):
        if not args.get("message"):
            body = _extract_message_body(user_transcript)
            args["message"] = body if body else "How are you?"
        if _chat_ids_effectively_empty(args.get("chat_ids")):
            if explicit_chat_id:
                args["chat_ids"] = [explicit_chat_id]
            else:
                ids_in_text = []
                for m in re.finditer(r"\b(-?\d{8,})\b", user_transcript or ""):
                    try:
                        ids_in_text.append(int(m.group(1)))
                    except ValueError:
                        pass
                if ids_in_text:
                    args["chat_ids"] = [ids_in_text[-1]]
                else:
                    # Only auto-fill if there's exactly 1 chat
                    r = get_telegram_chats()
                    if r.get("success") and (r.get("count") or 0) == 1:
                        chats = list(r.get("chats") or [])
                        args["chat_ids"] = [chats[0]["chat_id"]]
                    # If 0 or >1 chats, leave empty - _needs_parameter will handle it
    
    return args


def _needs_parameter(step: Dict[str, Any], user_transcript: str = "") -> Optional[str]:
    """Check if a step needs a parameter that must be collected from user."""
    tool_name = step.get("tool", "")
    args = step.get("args") or {}
    norm = _normalize_tool_name(tool_name)
    
    if norm in ("send_email", "email", "email_sender"):
        if not args.get("to"):
            r = get_email_list()
            if not r.get("success") or (r.get("count") or 0) == 0:
                return "email"  # No contacts, need to provide email
            if (r.get("count") or 0) > 1:
                return "email_pick"  # Multiple contacts, show selection
            # Exactly 1 contact, auto-use it
            contacts = list(r.get("contacts") or [])
            if contacts:
                args["to"] = contacts[0].get("email", "")
                return None
            return "email"
    
    if norm in ("send_telegram", "telegram", "telegram_sender", "telegram_messenger"):
        if _chat_ids_effectively_empty(args.get("chat_ids")):
            r = get_telegram_chats()
            if not r.get("success") or (r.get("count") or 0) == 0:
                return "telegram_chat"
            if (r.get("count") or 0) > 1:
                return "telegram_chat_pick"
            # Exactly 1 chat, auto-use it
            chats = list(r.get("chats") or [])
            if chats:
                args["chat_ids"] = [chats[0].get("chat_id", 0)]
                return None
            return "telegram_chat"
    
    return None


def planner_node(state: Mode3State):
    """Plan and execute steps directly."""
    messages = state["messages"]
    last_message = messages[-1]["content"] if messages else ""
    
    # Get full user transcript
    transcript_parts = []
    for m in messages:
        if m.get("role") == "user":
            c = (m.get("content") or "").strip()
            if c:
                transcript_parts.append(c)
    user_transcript = "\n".join(transcript_parts)
    
    # Call LLM to get steps
    full_messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages
    
    response_text = ""
    for token in stream_llm(full_messages):
        response_text += token
    
    # Extract JSON plan
    plan = extract_json_from_text(response_text)
    
    if not plan or not isinstance(plan, dict):
        return {
            "workflow": None,
            "workflow_found": False,
            "workflow_saved": False,
            "workflow_name": None,
            "pending_workflow": None,
            "waiting_for_confirm": False,
            "response": response_text,
            "selection_list": None,
            "steps_plan": [],
            "steps_executed": [],
            "steps_pending": [],
            "suggest_save": False,
        }
    
    steps = plan.get("steps", [])
    if not steps:
        return {
            "workflow": None,
            "workflow_found": False,
            "workflow_saved": False,
            "workflow_name": None,
            "pending_workflow": None,
            "waiting_for_confirm": False,
            "response": response_text,
            "selection_list": None,
            "steps_plan": [],
            "steps_executed": [],
            "steps_pending": [],
            "suggest_save": False,
        }
    
    # Check if user wants to save as workflow
    action = plan.get("action", "execute")
    workflow_name = plan.get("workflow_name", "")
    
    if action == "save" and workflow_name:
        # Build workflow schema from steps
        nodes = []
        edges = []
        for i, step in enumerate(steps):
            node_id = f"node{i+1}"
            nodes.append({
                "id": node_id,
                "type": "tool",
                "tool_name": step.get("tool", ""),
                "input": json.dumps(step.get("args", {})),
                "output": f"result_{i}"
            })
            if i > 0:
                edges.append({"from": f"node{i}", "to": node_id})
        
        schema = {"nodes": nodes, "edges": edges}
        
        return {
            "workflow": None,
            "workflow_found": False,
            "workflow_saved": False,
            "workflow_name": workflow_name,
            "pending_workflow": {
                "name": workflow_name,
                "description": plan.get("description", ""),
                "schema": schema
            },
            "waiting_for_confirm": True,
            "response": f"I've created a workflow: **{workflow_name}**\n\nPlease confirm to save it.",
            "selection_list": None,
            "steps_plan": [],
            "steps_executed": [],
            "steps_pending": [],
            "suggest_save": False,
        }
    
    # Execute steps directly
    results = []
    missing_params = []
    steps_executed = []
    selection_list = None
    
    steps_plan = []
    for i, step in enumerate(steps):
        steps_plan.append({
            "index": i,
            "tool": step.get("tool", ""),
            "description": step.get("description", f"Step {i+1}"),
        })
    
    for i, step in enumerate(steps):
        tool_name = step.get("tool", "")
        args = _enrich_step_args(step, user_transcript)
        
        # Check if we need user input
        needed = _needs_parameter({"tool": tool_name, "args": args}, user_transcript)
        if needed:
            missing_params.append({
                "step": i,
                "tool": tool_name,
                "needed": needed,
                "description": step.get("description", f"Step {i+1}"),
                "args": args,
            })
            continue
        
        # Execute the tool
        result = execute_tool(tool_name, args)
        
        # Track executed step
        steps_executed.append({
            "step_index": i,
            "tool": tool_name,
            "description": step.get("description", f"Step {i+1}"),
            "success": result.get("success", False),
            "result": result,
        })
        
        # Format result
        if result.get("success"):
            if tool_name.startswith("get_"):
                # For get_ tools, just note that we got the data
                if tool_name == "get_telegram_chats":
                    count = result.get("count", 0)
                    results.append(f"✓ Retrieved {count} Telegram chat(s)")
                elif tool_name == "get_email_list":
                    count = result.get("count", 0)
                    results.append(f"✓ Retrieved {count} email contact(s)")
                else:
                    results.append(f"✓ {step.get('description', tool_name)} completed")
            else:
                # For action tools, show the success message
                msg = result.get("message", f"✓ {step.get('description', tool_name)} completed")
                results.append(msg)
        else:
            results.append(f"✗ Error in {tool_name}: {result.get('error', 'Unknown error')}")
        
        # Build selection_list for get_ tools
        norm = _normalize_tool_name(tool_name)
        if norm == "get_telegram_chats" and result.get("success") and result.get("count", 0) > 0:
            # Format items for frontend
            items = []
            for idx, chat in enumerate(result.get("chats", []), 1):
                items.append({
                    "index": idx,
                    "name": chat.get("chat_name", "Unknown"),
                    "chat_id": chat.get("chat_id"),
                    "chat_type": chat.get("chat_type", "private"),
                })
            selection_list = {
                "kind": "telegram_chats",
                "items": items,
            }
        elif norm == "get_email_list" and result.get("success") and result.get("count", 0) > 0:
            items = []
            for idx, contact in enumerate(result.get("contacts", []), 1):
                items.append({
                    "index": idx,
                    "name": contact.get("name", "Unknown") or "Unknown",
                    "email": contact.get("email", ""),
                })
            selection_list = {
                "kind": "email_contacts",
                "items": items,
            }
    
    if missing_params:
        # Need more info from user - show what we need
        parts = []
        for mp in missing_params:
            if mp["needed"] == "email":
                parts.append(f"Please provide an email address:")
            elif mp["needed"] == "email_pick":
                # Get email list for selection
                email_result = get_email_list()
                if email_result.get("success") and email_result.get("count", 0) > 0:
                    items = []
                    for idx, contact in enumerate(email_result.get("contacts", []), 1):
                        items.append({
                            "index": idx,
                            "name": contact.get("name", "Unknown") or "Unknown",
                            "email": contact.get("email", ""),
                        })
                    selection_list = {
                        "kind": "email_contacts",
                        "items": items,
                    }
                    parts.append(f"Please select an email contact:")
                else:
                    parts.append(f"Please provide an email address:")
            elif mp["needed"] == "telegram_chat":
                parts.append(f"Please send /start to your Telegram bot first to register a chat.")
            elif mp["needed"] == "telegram_chat_pick":
                # Get chat list for selection
                chat_result = get_telegram_chats()
                if chat_result.get("success") and chat_result.get("count", 0) > 0:
                    items = []
                    for idx, chat in enumerate(chat_result.get("chats", []), 1):
                        items.append({
                            "index": idx,
                            "name": chat.get("chat_name", "Unknown"),
                            "chat_id": chat.get("chat_id"),
                            "chat_type": chat.get("chat_type", "private"),
                        })
                    selection_list = {
                        "kind": "telegram_chats",
                        "items": items,
                    }
                    parts.append(f"Please select a Telegram chat:")
        
        return {
            "workflow": None,
            "workflow_found": False,
            "workflow_saved": False,
            "workflow_name": None,
            "pending_workflow": None,
            "waiting_for_confirm": False,
            "response": "\n".join(parts),
            "selection_list": selection_list,
            "steps_plan": steps_plan,
            "steps_executed": steps_executed,
            "steps_pending": missing_params,
            "suggest_save": False,
        }
    
    # All steps executed successfully - suggest saving as workflow
    response = "\n".join(results) if results else "Done!"
    
    # Check if this looks like a repeatable task (has action tools, not just get_)
    has_action = any(
        not s["tool"].startswith("get_") for s in steps_executed
    )
    
    return {
        "workflow": None,
        "workflow_found": False,
        "workflow_saved": False,
        "workflow_name": None,
        "pending_workflow": None,
        "waiting_for_confirm": False,
        "response": response,
        "selection_list": selection_list,
        "steps_plan": steps_plan,
        "steps_executed": steps_executed,
        "steps_pending": [],
        "suggest_save": has_action,
    }


def execute_workflow_node(state: Mode3State):
    """Execute saved workflow (for when user explicitly asks to run a saved workflow)."""
    workflow = state.get("workflow")
    
    if not workflow:
        return {"response": state["response"]}
    
    # Convert workflow schema to steps and execute
    nodes = workflow.get("nodes", [])
    user_transcript = ""
    for m in state.get("messages", []):
        if m.get("role") == "user":
            c = (m.get("content") or "").strip()
            if c:
                user_transcript += c + "\n"
    
    results = []
    for node in nodes:
        if node.get("type") == "tool":
            tool_name = node.get("tool_name", "")
            try:
                args = json.loads(node.get("input", "{}"))
            except:
                args = {}
            
            args = _enrich_step_args({"tool": tool_name, "args": args}, user_transcript)
            result = execute_tool(tool_name, args)
            
            if result.get("success"):
                results.append(result.get("message", f"{tool_name} completed"))
            else:
                results.append(f"Error: {result.get('error', 'Unknown')}")
    
    return {"response": "\n\n".join(results) if results else "Workflow executed."}


# Build graph
builder = StateGraph(Mode3State)
builder.add_node("planner", planner_node)
builder.add_node("execute_workflow", execute_workflow_node)

builder.set_entry_point("planner")
builder.add_edge("planner", "execute_workflow")
builder.add_edge("execute_workflow", END)

mode3_graph = builder.compile()
