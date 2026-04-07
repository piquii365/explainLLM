import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig

MODEL_ID    = 'codellama/CodeLlama-7b-Instruct-hf'
MODEL_CACHE = 'models\\codellama_4bit'

def load_model():
    """
    Download and load CodeLlama 7B in 4-bit quantisation.
    First run downloads ~4 GB. Subsequent runs load from the local cache.
    """
    bnb = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
        bnb_4bit_quant_type='nf4'
    )
    print('Loading CodeLlama 7B (4-bit) — first run ~4 GB download...')
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, cache_dir=MODEL_CACHE)
    model     = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        quantization_config=bnb,
        device_map='auto',
        cache_dir=MODEL_CACHE
    )
    print('Model ready.')
    return tokenizer, model

def infer(prompt: str, tokenizer, model, max_new_tokens=512) -> str:
    inputs = tokenizer(prompt, return_tensors='pt').to(model.device)
    with torch.no_grad():
        out = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            temperature=0.2,
            do_sample=True,
            pad_token_id=tokenizer.eos_token_id
        )
    new_toks = out[0][inputs['input_ids'].shape[1]:]
    return tokenizer.decode(new_toks, skip_special_tokens=True)
