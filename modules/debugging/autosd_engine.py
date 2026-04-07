import json, os
from openai import OpenAI
from dotenv import load_dotenv
from .executor import run_snippet

load_dotenv()
client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
MODEL  = os.getenv('OPENAI_MODEL', 'gpt-5')

# ── Prompt templates ────────────────────────────────────────────────
HYP_SYSTEM = """
You are an expert Python debugger performing Scientific Debugging.
Given buggy code and a failing test error, propose 1-3 root cause hypotheses.
Respond ONLY in JSON:
{"hypotheses": [{"id":"H1", "description":"...",
  "confidence": 0.0-1.0, "fault_location": "function or line"}]}
"""

def _chat(system: str, user: str) -> str:
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{'role':'system','content':system},
                  {'role':'user',  'content':user}]
    )
    return resp.choices[0].message.content

def _hypothesise(buggy_code: str, error: str) -> list:
    raw = _chat(HYP_SYSTEM,
        f'BUGGY CODE:\n{buggy_code[:2500]}\n\nERROR:\n{error[:800]}')
    return json.loads(raw).get('hypotheses', [])

def _make_experiment(hypothesis: str, code_ctx: str) -> str:
    prompt = (
        f'Hypothesis: {hypothesis}\n'
        f'Code:\n{code_ctx[:1500]}\n\n'
        'Write a minimal Python assertion or test that PASSES if the '
        'hypothesis is TRUE and FAILS otherwise. Return executable code only.'
    )
    return _chat('You are a Python test writer. Return runnable code only.', prompt)

def _generate_patch(buggy_fn: str, hypothesis: str, evidence: str) -> str:
    prompt = (
        f'ORIGINAL BUGGY FUNCTION:\n{buggy_fn}\n\n'
        f'CONFIRMED HYPOTHESIS: {hypothesis}\n'
        f'EVIDENCE: {evidence}\n\n'
        'Rewrite ONLY the faulty function with the fix applied. '
        'Return executable Python code only — no markdown.'
    )
    return _chat('You are an expert Python developer. Return corrected code only.', prompt)

# ── Full AutoSD cycle ───────────────────────────────────────────────
def run_autosd(buggy_code: str, error_message: str,
               record_id: str = 'unnamed') -> dict:
    trace = []

    # STEP 1: Hypothesise
    hypotheses = _hypothesise(buggy_code, error_message)
    trace.append({'step': 'HYPOTHESISE', 'output': hypotheses})

    confirmed = None
    evidence  = ''

    # STEP 2 + 3: Experiment and Observe
    for hyp in hypotheses:
        exp_code = _make_experiment(hyp['description'], buggy_code)
        result   = run_snippet(exp_code)
        outcome  = 'CONFIRMED' if result.passed else 'REFUTED'
        trace.append({
            'step': 'EXPERIMENT',
            'hypothesis_id': hyp['id'],
            'hypothesis': hyp['description'],
            'experiment_code': exp_code,
            'outcome': outcome,
            'stdout': result.stdout,
            'stderr': result.stderr
        })
        if result.passed and confirmed is None:
            confirmed = hyp
            evidence  = result.stdout

    # STEP 4: Patch
    patch = ''
    verified = False
    if confirmed:
        patch = _generate_patch(buggy_code, confirmed['description'], evidence)
        trace.append({'step': 'PATCH', 'patch': patch})
        v = run_snippet(patch)
        verified = v.passed
        trace.append({'step': 'VERIFY', 'passed': verified, 'stderr': v.stderr})

    return {
        'record_id': record_id,
        'hypotheses_generated': len(hypotheses),
        'confirmed_hypothesis': confirmed,
        'patch': patch,
        'patch_verified': verified,
        'confidence': confirmed['confidence'] if confirmed else 0.0,
        'reasoning_trace': trace
    }
