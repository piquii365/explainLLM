import json, os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))

SYSTEM = """
You are a senior software quality engineer specialising in requirements validation.
Evaluate whether the source code structure satisfies the stated requirement.
Respond ONLY in valid JSON with this exact structure:
{
  "conformance_score": <float 0.0-1.0>,
  "verdict": "SATISFIED | PARTIAL | VIOLATED",
  "evidence": ["<specific function or class that supports verdict>"],
  "missing_behaviours": ["<what is absent if not SATISFIED>"],
  "reasoning_trace": "<2-3 sentence explanation of your assessment>"
}
"""

def validate_requirement(requirement: str, code_text: str,
                          similarity: float) -> dict:
    user_msg = f"""
REQUIREMENT:
{requirement}

CODE STRUCTURE:
{code_text[:3000]}

CodeBERT cosine similarity: {similarity:.3f}

Assess conformance and respond in the JSON format specified.
    """
    resp = client.chat.completions.create(
        model=os.getenv('OPENAI_MODEL', 'gpt-5'),
        messages=[
            {'role': 'system', 'content': SYSTEM},
            {'role': 'user',   'content': user_msg}
        ],
        response_format={'type': 'json_object'}
    )
    return json.loads(resp.choices[0].message.content)
