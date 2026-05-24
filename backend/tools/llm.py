import os
from groq import Groq
from django.conf import settings

def get_groq_client():
    api_key = settings.GROQ_API_KEY
    if not api_key or api_key == 'your_groq_api_key_here':
        # Fallback: try reading from .env directly
        from dotenv import load_dotenv
        load_dotenv()
        api_key = os.getenv('GROQ_API_KEY', '')
    return Groq(api_key=api_key)

def stream_llm(messages, model="llama-3.3-70b-versatile"):
    """Stream LLM response from Groq."""
    client = get_groq_client()
    
    # Sanitize messages - Groq only accepts role and content
    sanitized = [
        {"role": msg.get("role", "user"), "content": msg.get("content", "")}
        for msg in messages
    ]
    
    stream = client.chat.completions.create(
        model=model,
        messages=sanitized,
        stream=True,
        temperature=0.7,
        max_tokens=4096,
    )
    
    for chunk in stream:
        if chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content
