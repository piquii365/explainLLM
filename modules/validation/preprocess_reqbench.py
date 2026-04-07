import json
from pathlib import Path

REQBENCH_DIR = Path('data/reqbench/projects')
OUTPUT_DIR   = Path('data/processed/reqbench')
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

records = []
for project_dir in REQBENCH_DIR.iterdir():
    if not project_dir.is_dir():
        continue
    req_file = project_dir / 'requirements.txt'
    gt_file  = project_dir / 'ground_truth.json'
    src_dir  = project_dir / 'source_files'
    if not req_file.exists():
        continue

    requirements = req_file.read_text(encoding='utf-8').strip().split('\n')
    ground_truth = {}
    if gt_file.exists():
        ground_truth = json.loads(gt_file.read_text(encoding='utf-8'))

    for i, req in enumerate(requirements):
        req_id = f'REQ_{i+1:03d}'
        linked = ground_truth.get(req_id, [])
        snippets = {}
        for fname in linked:
            fpath = src_dir / fname
            if fpath.exists():
                snippets[fname] = fpath.read_text(errors='replace')
        records.append({
            'id': f"{project_dir.name}_{req_id}",
            'project': project_dir.name,
            'requirement': req.strip(),
            'linked_files': linked,
            'code_snippets': snippets
        })

with open(OUTPUT_DIR / 'reqbench.json', 'w', encoding='utf-8') as f:
    json.dump(records, f, indent=2)
print(f'Saved {len(records)} requirement records.')
