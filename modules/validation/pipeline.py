import json
from pathlib import Path
from .ast_extractor import extract_artifacts, artifacts_to_text
from .gpt5_validator import validate_requirement

embedder = None


def _get_embedder():
    global embedder
    if embedder is None:
        try:
            from .embedder import CodeBERTEmbedder
        except ModuleNotFoundError as exc:
            if exc.name == 'torch':
                raise RuntimeError(
                    "Validation mode requires the optional 'torch' dependency. "
                    "Install project dependencies from requirements.txt before running validation."
                ) from exc
            raise
        embedder = CodeBERTEmbedder()
    return embedder

def run_validation(requirement: str, source_code: str,
                   record_id: str = 'unnamed') -> dict:
    # 1. Symbolic analysis
    artifacts   = extract_artifacts(source_code)
    code_text   = artifacts_to_text(artifacts)

    # 2. Semantic similarity
    sim = _get_embedder().similarity(requirement, code_text)

    # 3. GPT-4 verification
    gpt_report = validate_requirement(requirement, code_text, sim)

    return {
        'record_id': record_id,
        'requirement': requirement,
        'embedding_similarity': round(sim, 4),
        'artifacts_found': [a.name for a in artifacts],
        **gpt_report
    }

def batch_validate(reqbench_path: str, output_path: str):
    records = json.loads(Path(reqbench_path).read_text(encoding='utf-8'))
    results = []
    for rec in records:
        for fname, code in rec.get('code_snippets', {}).items():
            r = run_validation(
                requirement=rec['requirement'],
                source_code=code,
                record_id=f"{rec['id']}::{fname}"
            )
            results.append(r)
            print(f"[{rec['id']}] {r['verdict']}  score={r['conformance_score']}")
    Path(output_path).write_text(json.dumps(results, indent=2), encoding='utf-8')
    print(f'Saved {len(results)} validation results.')
