# modules/inference_router.py
import os, yaml
from dotenv import load_dotenv
load_dotenv()

with open('config.yaml', encoding='utf-8') as f:
    _cfg = yaml.safe_load(f)

USE_LOCAL = _cfg['inference']['use_local']
_tok = _mdl = None

def get_completion(prompt: str, system: str = '') -> str:
    """Route to GPT-4 (online) or CodeLlama (offline) based on config."""
    if not USE_LOCAL:
        from openai import OpenAI
        c = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
        msgs = []
        if system: msgs.append({'role':'system','content':system})
        msgs.append({'role':'user','content':prompt})
        r = c.chat.completions.create(
            model=os.getenv('OPENAI_MODEL','gpt-5'),
            messages=msgs, temperature=0.2
        )
        return r.choices[0].message.content
    else:
        global _tok, _mdl
        if _mdl is None:
            from .debugging.local_model import load_model
            _tok, _mdl = load_model()
        from .debugging.local_model import infer
        full = f'{system}\n\n{prompt}' if system else prompt
        return infer(full, _tok, _mdl)
