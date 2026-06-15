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
    "reasoning_summary": "<2-3 sentence explanation of your assessment>",
    "reasoning_trace": [
        {"step": "<step name>", "analysis": "<what was checked>", "impact_on_score": "<why this changed or did not change the score>"}
    ]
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

Assess conformance by aligning the requirement against the source code behavior and structure.
Return a numeric conformance score, a verdict, evidence, missing behaviours, a short reasoning summary, and a structured reasoning trace with the key checks that led to the score.
    """
    resp = client.chat.completions.create(
        model=os.getenv('OPENAI_MODEL', 'gpt-5'),
        messages=[
            {'role': 'system', 'content': SYSTEM},
            {'role': 'user',   'content': user_msg}
        ],
        response_format={'type': 'json_object'}
    )
    report = json.loads(resp.choices[0].message.content)

    # Preserve backward compatibility for existing callers that still read
    # `reasoning_trace` as a string, while exposing a structured trace.
    if isinstance(report.get('reasoning_trace'), str):
        summary = report['reasoning_trace']
        report['reasoning_summary'] = report.get('reasoning_summary') or summary
        report['reasoning_trace'] = [
            {
                'step': 'Model explanation',
                'analysis': summary,
                'impact_on_score': 'Summary of the final assessment',
            }
        ]

    if 'reasoning_summary' not in report:
        report['reasoning_summary'] = ''

    if 'reasoning_trace' not in report or not isinstance(report['reasoning_trace'], list):
        report['reasoning_trace'] = []

    return report
