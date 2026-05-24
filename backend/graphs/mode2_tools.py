from typing import TypedDict, List, Dict, Any, Optional
import json
import re
from langgraph.graph import StateGraph, END
from tools.llm import stream_llm
from tools.email import send_email, save_email_contact, get_email_list
from tools.telegram import send_telegram, get_telegram_chats, get_telegram_messages

class Mode2State(TypedDict):
    messages: List[Dict[str, str]]
    response: str
    pending_tool: Optional[Dict[str, Any]]
    tool_result: Optional[Dict[str, Any]]
    waiting_for_confirm: bool

# Tools that only read data — no destructive side effects
READONLY_TOOLS = {"get_telegram_chats", "get_telegram_messages", "get_email_list"}

SYSTEM_PROMPT = """You are a helpful AI assistant with access to tools.
Available tools:
1. send_email(to, subject, body) - Send an email via SMTP. 'to' can be a single email or a list of emails.
2. get_telegram_chats() - Get list of available Telegram chats that have been saved in the database
3. send_telegram(chat_ids, message) - Send a Telegram message. 'chat_ids' can be a single chat_id or a list of chat_ids.
4. get_telegram_messages(chat_id=None, limit=10) - Get recent Telegram messages. Optionally filter by chat_id.
5. save_email_contact(email, name="") - Save an email contact to the database for future use
6. get_email_list() - Get list of saved email contacts

CRITICAL INSTRUCTIONS:
- When you need to use a tool, you MUST respond with ONLY a JSON object. No other text, no explanations, no markdown.
- The JSON format must be exactly: {"tool": "tool_name", "args": {...}}
- If you are NOT using a tool, respond normally with plain text.
- If the user wants to send a Telegram message but hasn't specified which chat, FIRST use get_telegram_chats.
- If the user wants to send an email to multiple people, use get_email_list first.

Examples of correct tool-only responses:
{"tool": "send_email", "args": {"to": "user@example.com", "subject": "Hello", "body": "How are you?"}}
{"tool": "get_telegram_chats", "args": {}}
{"tool": "send_telegram", "args": {"chat_ids": [123456789], "message": "Hello!"}}
"""

def extract_tool_call(text: str) -> Optional[Dict[str, Any]]:
    """Extract tool JSON from text, handling markdown and extra text."""
    # Try to find JSON in markdown code blocks
    import re
    code_block_pattern = r'```(?:json)?\s*\n?(.*?)\n?```'
    matches = re.findall(code_block_pattern, text, re.DOTALL)
    
    for match in matches:
        try:
            parsed = json.loads(match.strip())
            if "tool" in parsed and "args" in parsed:
                return parsed
        except json.JSONDecodeError:
            continue
    
    # Find JSON objects by matching braces properly (handles nested braces)
    def find_json_objects(text: str):
        """Find all JSON-like objects in text using brace matching."""
        objects = []
        i = 0
        while i < len(text):
            if text[i] == '{':
                start = i
                depth = 1
                i += 1
                while i < len(text) and depth > 0:
                    if text[i] == '{':
                        depth += 1
                    elif text[i] == '}':
                        depth -= 1
                    i += 1
                if depth == 0:
                    objects.append(text[start:i])
            else:
                i += 1
        return objects
    
    json_objects = find_json_objects(text)
    for obj_text in json_objects:
        try:
            parsed = json.loads(obj_text)
            if "tool" in parsed and "args" in parsed:
                return parsed
        except json.JSONDecodeError:
            continue
    
    # Try parsing the whole text
    try:
        parsed = json.loads(text)
        if "tool" in parsed and "args" in parsed:
            return parsed
    except json.JSONDecodeError:
        pass
    
    return None

def _clean_response_text(text: str, tool_call: Dict[str, Any]) -> str:
    """Remove the JSON tool call from the response text so users don't see raw JSON."""
    # Try to remove markdown code blocks containing the tool call
    import re
    cleaned = re.sub(r'```(?:json)?\s*\n?.*?\n?```', '', text, flags=re.DOTALL)
    # Try to remove the JSON object
    cleaned = re.sub(r'\{[^{}]*"tool"[^{}]*"args"[^{}]*\}', '', cleaned)
    # Remove any remaining bare braces with tool/args
    cleaned = re.sub(r'\{.*?"tool".*?"args".*?\}', '', cleaned, flags=re.DOTALL)
    return cleaned.strip()

def router_node(state: Mode2State):
    """Router that decides if a tool is needed or just chat."""
    messages = state["messages"]
    
    # Add system prompt
    full_messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages
    
    response_text = ""
    for token in stream_llm(full_messages):
        response_text += token
    
    # Check if response contains a tool call
    tool_call = extract_tool_call(response_text)
    if tool_call:
        # Clean the response text to remove raw JSON
        cleaned_text = _clean_response_text(response_text, tool_call)
        if not cleaned_text:
            cleaned_text = f"I'll help you with that. I need to use the {tool_call['tool']} tool."
        
        return {
            "response": cleaned_text,
            "pending_tool": tool_call,
            "waiting_for_confirm": True
        }
    
    return {
        "response": response_text,
        "pending_tool": None,
        "waiting_for_confirm": False
    }

def execute_tool_node(state: Mode2State):
    """Execute the pending tool after confirmation (or immediately for read-only)."""
    tool = state["pending_tool"]
    
    if not tool:
        return {"tool_result": None}
    
    tool_name = tool["tool"]
    args = tool["args"]
    
    if tool_name == "send_email":
        result = send_email(**args)
    elif tool_name == "get_telegram_chats":
        result = get_telegram_chats()
    elif tool_name == "send_telegram":
        result = send_telegram(**args)
    elif tool_name == "get_telegram_messages":
        result = get_telegram_messages(**args)
    elif tool_name == "save_email_contact":
        result = save_email_contact(**args)
    elif tool_name == "get_email_list":
        result = get_email_list()
    else:
        result = {"success": False, "error": f"Unknown tool: {tool_name}"}
    
    return {"tool_result": result}

def format_tool_result_for_display(tool_name: str, result: Dict[str, Any]) -> str:
    """Format tool results into user-friendly display text."""
    if not result.get("success"):
        return f"Error: {result.get('error', 'Unknown error')}"
    
    if tool_name == "get_telegram_chats":
        chats = result.get("chats", [])
        if not chats:
            return "No Telegram chats found. Users need to interact with the bot first (e.g., send /start)."
        
        lines = ["Here are your saved Telegram chats:", ""]
        for i, chat in enumerate(chats, 1):
            name = chat.get("chat_name") or "Unknown"
            chat_id = chat.get("chat_id")
            chat_type = chat.get("chat_type", "private")
            lines.append(f"{i}. {name} (ID: {chat_id}, Type: {chat_type})")
        
        lines.append("")
        lines.append("Please tell me which chat(s) you'd like to send a message to by name or ID.")
        return "\n".join(lines)
    
    elif tool_name == "get_email_list":
        contacts = result.get("contacts", [])
        if not contacts:
            return "No email contacts saved yet."
        
        lines = ["Here are your saved email contacts:", ""]
        for i, contact in enumerate(contacts, 1):
            name = contact.get("name") or "No name"
            email = contact.get("email")
            lines.append(f"{i}. {name} <{email}>")
        
        lines.append("")
        lines.append("Please tell me which contact(s) you'd like to email.")
        return "\n".join(lines)
    
    elif tool_name == "get_telegram_messages":
        messages = result.get("messages", [])
        if not messages:
            return "No messages found."
        
        lines = ["Here are the recent Telegram messages:", ""]
        for msg in messages:
            sender = msg.get("sender_name") or "Unknown"
            chat = msg.get("chat_name") or "Unknown"
            text = msg.get("message_text", "")
            lines.append(f"[{chat}] {sender}: {text}")
        
        return "\n".join(lines)
    
    elif tool_name == "send_telegram":
        return result.get("message", "Message sent successfully")
    
    elif tool_name == "send_email":
        return result.get("message", "Email sent successfully")
    
    elif tool_name == "save_email_contact":
        return result.get("message", "Contact saved successfully")
    
    return json.dumps(result, indent=2)

def final_response_node(state: Mode2State):
    """Generate final response after tool execution."""
    messages = state["messages"]
    tool_result = state.get("tool_result")
    pending_tool = state.get("pending_tool")
    
    if tool_result and pending_tool:
        tool_name = pending_tool["tool"]
        
        # For list-displaying tools, show the formatted result directly
        if tool_name in ("get_telegram_chats", "get_email_list", "get_telegram_messages"):
            return {"response": format_tool_result_for_display(tool_name, tool_result)}
        
        # For action tools, let the LLM generate a natural response
        result_msg = f"Tool result: {json.dumps(tool_result)}"
        full_messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages + [{"role": "system", "content": result_msg}]
        
        response_text = ""
        for token in stream_llm(full_messages):
            response_text += token
        
        return {"response": response_text}
    
    return {"response": state["response"]}

# Build graph
builder = StateGraph(Mode2State)
builder.add_node("router", router_node)
builder.add_node("execute_tool", execute_tool_node)
builder.add_node("final_response", final_response_node)

builder.set_entry_point("router")

# Conditional edges
builder.add_conditional_edges(
    "router",
    lambda state: "execute_tool" if state.get("pending_tool") and not state.get("waiting_for_confirm") else END,
    {
        "execute_tool": "execute_tool",
        END: END
    }
)

builder.add_edge("execute_tool", "final_response")
builder.add_edge("final_response", END)

mode2_graph = builder.compile()
