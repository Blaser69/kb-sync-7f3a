"""Sanity check: python ask.py "How do I add a YouTube video?" """
import os
import sys

from dotenv import load_dotenv
from google import genai

import store

SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""

load_dotenv()
client = genai.Client(api_key=os.environ["API_KEY"])
question = " ".join(sys.argv[1:]) or "How do I add a YouTube video?"
reply = client.interactions.create(
    model=os.getenv("MODEL", "gemini-3.5-flash-lite"),
    system_instruction=SYSTEM_PROMPT,
    input=question,
    tools=[{"type": "file_search",
            "file_search_store_names": [store.get_store(client).name]}],
)
text = reply.output_text or "\n".join(
    block.text
    for step in (reply.steps or [])
    if getattr(step, "type", None) == "model_output"
    for block in (getattr(step, "content", None) or [])
    if getattr(block, "type", None) == "text"
)
print(f"Q: {question}\n\n{text}")
