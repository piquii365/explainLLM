# evaluation/run_evaluation.py
import json, time
from pathlib import Path
from sklearn.metrics import precision_score, recall_score, f1_score
from tqdm import tqdm
from modules.debugging.autosd_engine import run_autosd
from modules.validation.pipeline import run_validation

def evaluate_debugging(dataset_path: str, limit: int = 50) -> dict:
    records = json.loads(Path(dataset_path).read_text(encoding='utf-8'))[:limit]
    y_true, y_pred, times = [], [], []

    for rec in tqdm(records, desc='Debugging eval'):
        # Use the first buggy file in each record
        buggy_files = rec.get('buggy_files', {})
        if not buggy_files:
            continue
        fname, buggy_code = next(iter(buggy_files.items()))
        error_msg = f'Test failure in {rec["project"]} bug #{rec["bug_id"]}'

        t0 = time.time()
        report = run_autosd(buggy_code, error_msg, rec['id'])
        times.append(time.time() - t0)

        y_true.append(1)   # ground truth: every record IS a bug
        y_pred.append(1 if report['patch_verified'] else 0)

    return {
        'precision': round(precision_score(y_true, y_pred, zero_division=0), 4),
        'recall':    round(recall_score(y_true, y_pred, zero_division=0), 4),
        'f1':        round(f1_score(y_true, y_pred, zero_division=0), 4),
        'total': len(y_true),
        'patched': sum(y_pred),
        'avg_time_sec': round(sum(times)/len(times), 2) if times else 0
    }

def evaluate_validation(dataset_path: str, limit: int = 50) -> dict:
    records = json.loads(Path(dataset_path).read_text(encoding='utf-8'))[:limit]
    y_true, y_pred = [], []

    for rec in tqdm(records, desc='Validation eval'):
        for fname, code in rec.get('code_snippets', {}).items():
            report = run_validation(rec['requirement'], code, rec['id'])
            y_true.append(1)   # all ReqBench pairs are positive (link exists)
            y_pred.append(1 if report['conformance_score'] >= 0.5 else 0)

    return {
        'precision': round(precision_score(y_true, y_pred, zero_division=0), 4),
        'recall':    round(recall_score(y_true, y_pred, zero_division=0), 4),
        'f1':        round(f1_score(y_true, y_pred, zero_division=0), 4),
        'total': len(y_true)
    }

if __name__ == '__main__':
    import os
    os.makedirs('evaluation\\results', exist_ok=True)

    print('=== BugsInPy (Debugging) ===')
    bip = evaluate_debugging('data\\processed\\bugsinpy\\bugsinpy.json', limit=50)
    print(json.dumps(bip, indent=2))
    Path('evaluation\\results\\bugsinpy_results.json').write_text(json.dumps(bip,indent=2))

    print('\n=== ReqBench (Validation) ===')
    req = evaluate_validation('data\\processed\\reqbench\\reqbench.json', limit=50)
    print(json.dumps(req, indent=2))
    Path('evaluation\\results\\reqbench_results.json').write_text(json.dumps(req,indent=2))
