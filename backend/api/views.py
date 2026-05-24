import json
import queue
import threading
import time
from django.http import StreamingHttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view
from rest_framework.response import Response

from graphs.mode1_plain import mode1_graph
from graphs.mode2_tools import mode2_graph
from graphs.mode3_workflow import mode3_graph
from chat.models import Workflow
from tools.llm import stream_llm

# In-memory session storage
sessions = {}

def get_session(session_id):
    if session_id not in sessions:
        sessions[session_id] = {
            "mode1": {"messages": []},
            "mode2": {"messages": [], "pending_tool": None, "waiting_for_confirm": False},
            "mode3": {
                "messages": [],
                "pending_workflow": None,
                "pending_workflow_input": None,
                "waiting_for_confirm": False,
                "steps_executed": None,
                "steps_pending": None,
                "steps_plan": None,
            }
        }
    m3 = sessions[session_id]["mode3"]
    if "pending_workflow_input" not in m3:
        m3["pending_workflow_input"] = None
    return sessions[session_id]

def event_stream(event_type, payload):
    """Format event as SSE."""
    return f"data: {json.dumps({'type': event_type, 'payload': payload})}\n\n"


def build_selection_list_payload(tool_name: str, result: dict):
    """Build a selection_list payload for get_ tools with properly formatted items."""
    if tool_name == "get_telegram_chats" and result.get("success") and result.get("count", 0) > 0:
        items = []
        for idx, chat in enumerate(result.get("chats", []), 1):
            items.append({
                "index": idx,
                "name": chat.get("chat_name", "Unknown"),
                "chat_id": chat.get("chat_id"),
                "chat_type": chat.get("chat_type", "private"),
            })
        return {"kind": "telegram_chats", "items": items}
    elif tool_name == "get_email_list" and result.get("success") and result.get("count", 0) > 0:
        items = []
        for idx, contact in enumerate(result.get("contacts", []), 1):
            items.append({
                "index": idx,
                "name": contact.get("name", "Unknown") or "Unknown",
                "email": contact.get("email", ""),
            })
        return {"kind": "email_contacts", "items": items}
    return None


def _workflow_already_exists(steps_executed):
    """Check if a workflow with the same tool sequence already exists in the DB."""
    from graphs.mode3_workflow import _normalize_tool_name

    if not steps_executed:
        return False

    TOOL_ALIASES = {
        "send_email": "send_email",
        "email": "send_email",
        "email_sender": "send_email",
        "send_telegram": "send_telegram",
        "telegram": "send_telegram",
        "telegram_sender": "send_telegram",
        "telegram_messenger": "send_telegram",
    }

    executed = []
    for s in steps_executed:
        norm = _normalize_tool_name(s.get("tool", ""))
        executed.append(TOOL_ALIASES.get(norm, norm))

    for wf in Workflow.objects.all():
        try:
            schema = wf.schema_json
            if isinstance(schema, str):
                schema = json.loads(schema)
            nodes = schema.get("nodes", [])
            wf_tools = []
            for n in nodes:
                if n.get("type") == "tool":
                    tn = _normalize_tool_name(n.get("tool_name", ""))
                    wf_tools.append(TOOL_ALIASES.get(tn, tn))
            if wf_tools == executed:
                return True
        except Exception:
            continue

    return False


def _auto_save_email_from_text(text: str):
    """Extract and save email contacts from user messages automatically."""
    import re
    if not text:
        return
    # Match "my email is X" or "email: X" patterns
    explicit = re.search(
        r"\b(?:my\s+email\s+is|email\s*:)\s*([\w.+-]+@[\w.-]+\.[A-Za-z]{2,})",
        text,
        flags=re.I,
    )
    if explicit:
        email = explicit.group(1).strip()
        # Try to extract a name from the same message
        name = ""
        name_match = re.search(r"\bmy\s+name\s+is\s+([A-Za-z\s]+)", text, flags=re.I)
        if name_match:
            name = name_match.group(1).strip()
        from tools.email import save_email_contact
        save_email_contact(email, name)
        return
    # Also save any email that appears in a workflow-related context
    emails = re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text)
    for email in emails:
        from tools.email import save_email_contact
        save_email_contact(email, "")


@csrf_exempt
@api_view(['POST'])
def chat(request):
    """POST /api/chat/ - Stream chat response."""
    mode = request.data.get('mode', 1)
    message = request.data.get('message', '')
    session_id = request.headers.get('X-Session-ID', 'default')
    
    session = get_session(session_id)
    
    def generate():
        if mode == 1:
            # Mode 1: Plain chat
            session["mode1"]["messages"].append({"role": "user", "content": message})
            
            result = mode1_graph.invoke({
                "messages": session["mode1"]["messages"],
                "response": ""
            })
            
            response_text = result["response"]
            
            # Stream tokens (simulate since we already have full response)
            for token in response_text.split():
                yield event_stream("token", {"content": token + " "})
            
            session["mode1"]["messages"].append({"role": "assistant", "content": response_text})
            yield event_stream("done", {})
            
        elif mode == 2:
            # Mode 2: Tool chat with confirmation
            _auto_save_email_from_text(message)
            session["mode2"]["messages"].append({"role": "user", "content": message})
            
            result = mode2_graph.invoke({
                "messages": session["mode2"]["messages"],
                "response": "",
                "pending_tool": None,
                "tool_result": None,
                "waiting_for_confirm": False
            })
            
            response_text = result["response"]
            pending_tool = result.get("pending_tool")
            
            # Stream response tokens
            for token in response_text.split():
                yield event_stream("token", {"content": token + " "})
            
            if pending_tool:
                tool_name = pending_tool["tool"]
                # Read-only tools execute immediately without confirmation
                READONLY_TOOLS = {"get_telegram_chats", "get_telegram_messages", "get_email_list"}
                
                if tool_name in READONLY_TOOLS:
                    # Execute immediately
                    from tools.email import send_email, save_email_contact, get_email_list
                    from tools.telegram import send_telegram, get_telegram_chats, get_telegram_messages
                    
                    if tool_name == "send_email":
                        tool_result = send_email(**pending_tool["args"])
                    elif tool_name == "get_telegram_chats":
                        tool_result = get_telegram_chats()
                    elif tool_name == "send_telegram":
                        tool_result = send_telegram(**pending_tool["args"])
                    elif tool_name == "get_telegram_messages":
                        tool_result = get_telegram_messages(**pending_tool["args"])
                    elif tool_name == "save_email_contact":
                        tool_result = save_email_contact(**pending_tool["args"])
                    elif tool_name == "get_email_list":
                        tool_result = get_email_list()
                    else:
                        tool_result = {"success": False, "error": f"Unknown tool: {tool_name}"}
                    
                    # Format result
                    from graphs.mode2_tools import format_tool_result_for_display
                    result_text = format_tool_result_for_display(tool_name, tool_result)
                    
                    for token in result_text.split():
                        yield event_stream("token", {"content": token + " "})
                    
                    # Emit selection_list for get_ tools
                    sl_payload = build_selection_list_payload(tool_name, tool_result)
                    if sl_payload:
                        yield event_stream("selection_list", sl_payload)
                    
                    full_response = response_text + "\n\n" + result_text
                    session["mode2"]["messages"].append({
                        "role": "assistant",
                        "content": full_response,
                    })
                    yield event_stream("done", {})
                else:
                    # Write tools need confirmation
                    session["mode2"]["pending_tool"] = pending_tool
                    session["mode2"]["waiting_for_confirm"] = True
                    session["mode2"]["messages"].append({
                        "role": "assistant",
                        "content": response_text,
                    })
                    yield event_stream("confirm", {
                        "tool": pending_tool["tool"],
                        "args": pending_tool["args"]
                    })
                    yield event_stream("done", {})
            else:
                session["mode2"]["messages"].append({"role": "assistant", "content": response_text})
                yield event_stream("done", {})
                
        elif mode == 3:
            # Mode 3: Smart automation - execute directly, save workflows only when asked
            _auto_save_email_from_text(message)
            session["mode3"]["messages"].append({"role": "user", "content": message})

            stored_pending = session["mode3"].get("steps_pending")

            if stored_pending:
                # Continuation: user provided missing info for pending steps
                from graphs.mode3_workflow import (
                    _enrich_step_args,
                    _needs_parameter,
                    execute_tool,
                )
                from tools.email import get_email_list
                from tools.telegram import get_telegram_chats

                user_transcript = "\n".join(
                    m["content"].strip()
                    for m in session["mode3"]["messages"]
                    if m["role"] == "user" and (m.get("content") or "").strip()
                )

                stored_plan = session["mode3"].get("steps_plan") or []
                prev_executed = session["mode3"].get("steps_executed") or []

                # Emit plan showing previously completed + pending steps
                yield event_stream("plan", {
                    "steps": stored_plan,
                    "resuming": True,
                })
                time.sleep(0.2)

                # Mark previously executed steps as completed
                for s in prev_executed:
                    yield event_stream("step_status", {
                        "index": s.get("step_index", 0),
                        "tool": s["tool"],
                        "description": s.get("description", ""),
                        "status": "completed",
                    })
                    time.sleep(0.15)

                results = []
                new_steps = []
                still_missing = []
                selection_list = None

                for ps in stored_pending:
                    tool_name = ps["tool"]
                    args = _enrich_step_args(
                        {"tool": tool_name, "args": ps.get("args", {})},
                        user_transcript,
                    )

                    needed = _needs_parameter(
                        {"tool": tool_name, "args": args},
                        user_transcript,
                    )
                    if needed:
                        still_missing.append({
                            "step": ps["step"],
                            "tool": tool_name,
                            "needed": needed,
                            "description": ps["description"],
                            "args": args,
                        })
                        # Emit "waiting" for this step since we still need input
                        yield event_stream("step_status", {
                            "index": ps["step"],
                            "tool": tool_name,
                            "description": ps.get("description", ""),
                            "status": "waiting",
                            "needed": needed,
                        })
                        continue

                    # Emit "running" before executing
                    yield event_stream("step_status", {
                        "index": ps["step"],
                        "tool": tool_name,
                        "description": ps.get("description", ""),
                        "status": "running",
                    })
                    time.sleep(0.2)

                    result = execute_tool(tool_name, args)

                    new_steps.append({
                        "step_index": ps["step"],
                        "tool": tool_name,
                        "description": ps.get("description", ""),
                        "success": result.get("success", False),
                    })

                    # Emit final status after execution
                    yield event_stream("step_status", {
                        "index": ps["step"],
                        "tool": tool_name,
                        "description": ps.get("description", ""),
                        "status": "completed" if result.get("success") else "failed",
                    })
                    time.sleep(0.15)

                    if result.get("success"):
                        msg = result.get(
                            "message",
                            f"✓ {ps.get('description', tool_name)} completed",
                        )
                        results.append(msg)
                    else:
                        results.append(
                            f"✗ Error in {tool_name}: {result.get('error', 'Unknown error')}"
                        )

                if still_missing:
                    session["mode3"]["steps_pending"] = still_missing

                    parts = []
                    for mp in still_missing:
                        if mp["needed"] == "email":
                            parts.append("Please provide an email address:")
                        elif mp["needed"] == "email_pick":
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
                                parts.append("Please select an email contact:")
                            else:
                                parts.append("Please provide an email address:")
                        elif mp["needed"] == "telegram_chat":
                            parts.append("Please send /start to your Telegram bot first to register a chat.")
                        elif mp["needed"] == "telegram_chat_pick":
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
                                parts.append("Please select a Telegram chat:")

                    response_text = "\n".join(parts)
                    for token in response_text.split():
                        yield event_stream("token", {"content": token + " "})

                    if selection_list:
                        yield event_stream("selection_list", selection_list)

                    session["mode3"]["messages"].append({
                        "role": "assistant",
                        "content": response_text,
                    })
                    yield event_stream("done", {})
                else:
                    all_executed = list(prev_executed) + new_steps

                    session["mode3"]["steps_pending"] = None
                    session["mode3"]["steps_executed"] = None
                    session["mode3"]["steps_plan"] = None

                    for ns in new_steps:
                        yield event_stream("step_status", {
                            "index": ns["step_index"],
                            "tool": ns["tool"],
                            "description": ns["description"],
                            "status": "completed" if ns["success"] else "failed",
                        })

                    response_text = "\n".join(results) if results else "Done!"
                    for token in response_text.split():
                        yield event_stream("token", {"content": token + " "})

                    has_action = any(
                        not s["tool"].startswith("get_") for s in all_executed
                    )
                    if has_action and not _workflow_already_exists(all_executed):
                        yield event_stream("suggest_save", {
                            "message": "Would you like to save this as a reusable workflow?"
                        })

                    session["mode3"]["messages"].append({
                        "role": "assistant",
                        "content": response_text,
                    })
                    yield event_stream("done", {})

            else:
                # Normal flow: run full planner
                result = mode3_graph.invoke({
                    "messages": session["mode3"]["messages"],
                    "response": "",
                    "workflow": None,
                    "workflow_found": False,
                    "workflow_saved": False,
                    "workflow_name": None,
                    "pending_workflow": None,
                    "waiting_for_confirm": False,
                })

                response_text = result["response"]
                pending_workflow = result.get("pending_workflow")
                steps_plan = result.get("steps_plan", [])

                for token in response_text.split():
                    yield event_stream("token", {"content": token + " "})

                if pending_workflow:
                    session["mode3"]["pending_workflow"] = pending_workflow
                    session["mode3"]["waiting_for_confirm"] = True
                    session["mode3"]["messages"].append({
                        "role": "assistant",
                        "content": response_text,
                    })
                    yield event_stream("confirm_workflow", {
                        "workflow_name": pending_workflow["name"],
                        "description": pending_workflow["description"],
                        "schema": pending_workflow["schema"]
                    })
                    yield event_stream("done", {})
                else:
                    steps_executed = result.get("steps_executed", [])
                    steps_pending = result.get("steps_pending", [])

                    # Emit plan showing all planned steps
                    if steps_plan:
                        yield event_stream("plan", {
                            "steps": steps_plan,
                            "resuming": False,
                        })
                        time.sleep(0.2)

                    # Emit status for executed steps with delays for live effect
                    for step in steps_executed:
                        yield event_stream("step_status", {
                            "index": step.get("step_index", 0),
                            "tool": step["tool"],
                            "description": step["description"],
                            "status": "running",
                        })
                        time.sleep(0.2)
                        yield event_stream("step_status", {
                            "index": step.get("step_index", 0),
                            "tool": step["tool"],
                            "description": step["description"],
                            "status": "completed" if step["success"] else "failed",
                        })
                        time.sleep(0.15)

                    # Emit status for pending (waiting) steps
                    for mp in steps_pending:
                        yield event_stream("step_status", {
                            "index": mp.get("step", 0),
                            "tool": mp["tool"],
                            "description": mp["description"],
                            "status": "waiting",
                            "needed": mp.get("needed"),
                        })
                        time.sleep(0.15)

                    session["mode3"]["messages"].append({
                        "role": "assistant",
                        "content": response_text
                    })

                    if steps_pending:
                        session["mode3"]["steps_executed"] = steps_executed
                        session["mode3"]["steps_pending"] = steps_pending
                        session["mode3"]["steps_plan"] = steps_plan
                    else:
                        session["mode3"]["steps_executed"] = None
                        session["mode3"]["steps_pending"] = None
                        session["mode3"]["steps_plan"] = None

                    selection_list = result.get("selection_list")
                    if selection_list:
                        yield event_stream("selection_list", selection_list)

                    if result.get("suggest_save") and not result.get("selection_list"):
                        if not _workflow_already_exists(steps_executed):
                            yield event_stream("suggest_save", {
                                "message": "Would you like to save this as a reusable workflow?"
                            })

                    yield event_stream("done", {})
    
    return StreamingHttpResponse(
        generate(),
        content_type='text/event-stream'
    )

@csrf_exempt
@api_view(['POST'])
def confirm(request):
    """POST /api/chat/confirm/ - Execute pending tool."""
    tool = request.data.get('tool', '')
    args = request.data.get('args', {})
    session_id = request.headers.get('X-Session-ID', 'default')
    
    session = get_session(session_id)
    
    def generate():
        pending_tool = session["mode2"].get("pending_tool")
        
        if not pending_tool:
            yield event_stream("error", {"message": "No pending tool to confirm"})
            return
        
        # Execute the tool
        from tools.email import send_email, save_email_contact, get_email_list
        from tools.telegram import send_telegram, get_telegram_chats, get_telegram_messages
        
        tool_name = pending_tool["tool"]
        tool_args = pending_tool["args"]
        
        if tool_name == "send_email":
            result = send_email(**tool_args)
        elif tool_name == "get_telegram_chats":
            result = get_telegram_chats()
        elif tool_name == "send_telegram":
            result = send_telegram(**tool_args)
        elif tool_name == "get_telegram_messages":
            result = get_telegram_messages(**tool_args)
        elif tool_name == "save_email_contact":
            result = save_email_contact(**tool_args)
        elif tool_name == "get_email_list":
            result = get_email_list()
        else:
            result = {"success": False, "error": f"Unknown tool: {tool_name}"}
        
        from graphs.mode2_tools import format_tool_result_for_display

        # List-style tools: show formatted results directly (same as mode2 graph final_response)
        if tool_name in ("get_telegram_chats", "get_email_list", "get_telegram_messages"):
            response_text = format_tool_result_for_display(tool_name, result)
            for chunk in response_text.split("\n"):
                yield event_stream("token", {"content": chunk + "\n"})
            sl_payload = build_selection_list_payload(tool_name, result)
            if sl_payload:
                yield event_stream("selection_list", sl_payload)
        else:
            result_msg = f"Tool result: {json.dumps(result)}"
            # Use a plain system prompt (no JSON instructions) for natural language response
            plain_system = "You are a helpful assistant. Respond naturally to the user's request based on the tool result provided."
            full_messages = (
                [{"role": "system", "content": plain_system}]
                + session["mode2"]["messages"]
                + [{"role": "system", "content": result_msg}]
            )
            response_text = ""
            for token in stream_llm(full_messages):
                response_text += token
                yield event_stream("token", {"content": token})

        session["mode2"]["messages"].append({"role": "assistant", "content": response_text})
        session["mode2"]["pending_tool"] = None
        session["mode2"]["waiting_for_confirm"] = False
        
        yield event_stream("done", {})
    
    return StreamingHttpResponse(
        generate(),
        content_type='text/event-stream'
    )

@csrf_exempt
@api_view(['POST'])
def confirm_workflow(request):
    """POST /api/chat/confirm_workflow/ - Save pending workflow to DB."""
    confirmed = request.data.get('confirmed', False)
    session_id = request.headers.get('X-Session-ID', 'default')
    
    session = get_session(session_id)
    
    def generate():
        pending_workflow = session["mode3"].get("pending_workflow")
        
        if not pending_workflow:
            yield event_stream("error", {"message": "No pending workflow to confirm"})
            return
        
        if not confirmed:
            # User cancelled
            session["mode3"]["pending_workflow"] = None
            session["mode3"]["waiting_for_confirm"] = False
            yield event_stream("token", {"content": "Workflow creation cancelled."})
            session["mode3"]["messages"].append({
                "role": "assistant",
                "content": "Workflow creation cancelled."
            })
            yield event_stream("done", {})
            return
        
        # Save workflow to DB
        try:
            existing = Workflow.objects.filter(name=pending_workflow["name"]).first()
            if existing:
                session["mode3"]["pending_workflow"] = None
                session["mode3"]["waiting_for_confirm"] = False

                response_text = f"Workflow '{existing.name}' already exists!"
                for token in response_text.split():
                    yield event_stream("token", {"content": token + " "})

                yield event_stream("workflow_saved", {"name": existing.name})

                session["mode3"]["messages"].append({
                    "role": "assistant",
                    "content": response_text
                })
                yield event_stream("done", {})
                return

            workflow = Workflow.objects.create(
                name=pending_workflow["name"],
                description=pending_workflow["description"],
                schema_json=pending_workflow["schema"]
            )
            
            session["mode3"]["pending_workflow"] = None
            session["mode3"]["waiting_for_confirm"] = False
            
            response_text = f"Workflow '{workflow.name}' has been saved successfully!"
            for token in response_text.split():
                yield event_stream("token", {"content": token + " "})
            
            yield event_stream("workflow_saved", {"name": workflow.name})
            
            session["mode3"]["messages"].append({
                "role": "assistant",
                "content": response_text
            })
            yield event_stream("done", {})
            
        except Exception as e:
            import traceback
            error_msg = f"Workflow save failed: {str(e)}"
            print(f"[ERROR] confirm_workflow: {error_msg}")
            traceback.print_exc()
            yield event_stream("error", {"message": error_msg, "detail": str(e)})
            session["mode3"]["pending_workflow"] = None
            session["mode3"]["waiting_for_confirm"] = False
            yield event_stream("done", {})
    
    return StreamingHttpResponse(
        generate(),
        content_type='text/event-stream'
    )


@csrf_exempt
@api_view(['POST'])
def telegram_webhook(request):
    """POST /api/telegram/webhook/ - Handle Telegram bot updates."""
    try:
        data = request.data
        
        # Extract message info
        message = data.get('message', {})
        chat = message.get('chat', {})
        
        chat_id = chat.get('id')
        chat_name = chat.get('first_name', '') or chat.get('title', '')
        chat_type = chat.get('type', 'private')
        
        text = message.get('text', '')
        sender_name = message.get('from', {}).get('first_name', '')
        
        if not chat_id:
            return JsonResponse({"ok": True})
        
        # Save or update the chat/user
        from tools.telegram import save_telegram_user, save_telegram_message
        save_telegram_user(chat_id, chat_name, chat_type)
        
        # Save the message
        if text:
            save_telegram_message(chat_id, text, sender_name)
        
        # Handle /start command
        if text == '/start':
            from tools.telegram import send_telegram
            send_telegram(
                chat_id,
                f"Hello {chat_name}! Your chat has been registered. You can now receive messages here."
            )
        
        return JsonResponse({"ok": True})
    except Exception as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=500)

@api_view(['GET'])
def workflows(request):
    """GET /api/workflows/ - List saved workflows."""
    workflows = Workflow.objects.all().order_by('-created_at')
    data = [
        {
            "id": wf.id,
            "name": wf.name,
            "description": wf.description,
            "created_at": wf.created_at.isoformat()
        }
        for wf in workflows
    ]
    return Response(data)
