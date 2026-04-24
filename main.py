import os
import json
import re
import logging
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from openai import AsyncOpenAI
from dotenv import load_dotenv

load_dotenv()

# Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

# Async OpenAI client with a hard timeout
client = AsyncOpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    timeout=30.0,   # 30s hard timeout per call
    max_retries=1,  # 1 retry max — don't pile up
)

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

history: list[dict] = []


class PromptRequest(BaseModel):
    prompt: str


class StepResult(BaseModel):
    step: str
    output: str


class GenerateResponse(BaseModel):
    steps: list[StepResult]
    final_output: str


# Combined prompt — single call does planning + execution + refinement
COMBINED_PROMPT = """You are an AI system that performs multi-step tasks.
1. Break the problem into 3-5 clear steps
2. Execute each step thoroughly with detailed output
3. Maintain consistency across all steps
4. Produce a polished, complete final output

User Prompt: {input}

Respond ONLY with valid JSON — no markdown, no explanation, just JSON:
{{
  "steps": [
    {{"step": "Step name", "output": "detailed output for this step"}},
    {{"step": "Step name", "output": "detailed output for this step"}}
  ],
  "final_output": "complete, polished, usable final output here"
}}"""


def extract_json(text: str) -> dict:
    text = text.strip()
    # Strip markdown code fences
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s*```$", "", text, flags=re.MULTILINE)
    # Extract first JSON object if there's extra text
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        text = match.group(0)
    return json.loads(text)


async def call_llm(prompt: str) -> str:
    log.info("Calling OpenAI API...")
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
        max_tokens=2500,
    )
    content = response.choices[0].message.content
    log.info(f"OpenAI response received ({len(content)} chars)")
    return content


@app.post("/generate", response_model=GenerateResponse)
async def generate(request: PromptRequest):
    log.info(f"Incoming request: '{request.prompt[:80]}...'")

    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")

    try:
        # Single LLM call — plan + execute + refine in one shot
        raw = await call_llm(COMBINED_PROMPT.format(input=request.prompt))
    except Exception as e:
        log.error(f"OpenAI call failed: {e}")
        raise HTTPException(status_code=502, detail=f"AI API error: {str(e)}")

    try:
        result = extract_json(raw)
    except (json.JSONDecodeError, ValueError) as e:
        log.error(f"JSON parse failed: {e}\nRaw response: {raw[:500]}")
        raise HTTPException(status_code=500, detail="Failed to parse AI response. Try again.")

    # Validate structure
    if "steps" not in result or "final_output" not in result:
        log.error(f"Missing keys in response: {list(result.keys())}")
        raise HTTPException(status_code=500, detail="AI returned unexpected format. Try again.")

    history.append({"prompt": request.prompt, "result": result})
    log.info(f"Success: {len(result['steps'])} steps generated")

    return GenerateResponse(
        steps=[StepResult(**s) for s in result["steps"]],
        final_output=result["final_output"]
    )


@app.get("/history")
async def get_history():
    return {"history": history}


@app.delete("/history")
async def clear_history():
    history.clear()
    return {"message": "History cleared"}


@app.get("/health")
async def health():
    return {"status": "ok"}
