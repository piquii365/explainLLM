import subprocess, json, os
from pathlib import Path

PROJECTS = {
    'pandas': 10, 'black': 10, 'keras': 10,
    'scrapy': 10, 'luigi': 10
}
CHECKOUT_SCRIPT = Path('data/bugsinpy_repo/framework/bin/bugsinpy-checkout')
OUTPUT = Path('data/processed/bugsinpy')
OUTPUT.mkdir(parents=True, exist_ok=True)

def checkout(project, bug_id, version, dest):
    subprocess.run([
        'python', str(CHECKOUT_SCRIPT),
        '-p', project, '-i', str(bug_id),
        '-v', str(version), '-w', dest
    ], check=True, capture_output=True)

def read_py_files(directory):
    """Read all .py files and return as {filename: content} dict."""
    sources = {}
    for f in Path(directory).rglob('*.py'):
        try:
            sources[str(f.relative_to(directory))] = f.read_text(errors='replace')
        except Exception:
            pass
    return sources

records = []
for project, count in PROJECTS.items():
    # modules/validation/preprocess_bugsinpy.py
    import subprocess, json, os
    from pathlib import Path

    PROJECTS = {
        'pandas': 10, 'black': 10, 'keras': 10,
        'scrapy': 10, 'luigi': 10
    }
    CHECKOUT_SCRIPT = Path('data/bugsinpy_repo/framework/bin/bugsinpy-checkout')
    OUTPUT = Path('data/processed/bugsinpy')
    OUTPUT.mkdir(parents=True, exist_ok=True)


    def checkout(project, bug_id, version, dest):
        subprocess.run([
            'python', str(CHECKOUT_SCRIPT),
            '-p', project, '-i', str(bug_id),
            '-v', str(version), '-w', dest
        ], check=True, capture_output=True)


    def read_py_files(directory):
        """Read all .py files and return as {filename: content} dict."""
        sources = {}
        for f in Path(directory).rglob('*.py'):
            try:
                sources[str(f.relative_to(directory))] = f.read_text(errors='replace')
            except Exception:
                pass
        return sources


    records = []
    for project, count in PROJECTS.items():
        for bug_id in range(1, count + 1):
            buggy = f'C:\\Temp\\bip_{project}_{bug_id}_buggy'
            fixed = f'C:\\Temp\\bip_{project}_{bug_id}_fixed'
            try:
                checkout(project, bug_id, 0, buggy)
                checkout(project, bug_id, 1, fixed)
                buggy_src = read_py_files(buggy)
                fixed_src = read_py_files(fixed)
                records.append({
                    'id': f'{project}_{bug_id}',
                    'project': project,
                    'bug_id': bug_id,
                    'buggy_files': buggy_src,
                    'fixed_files': fixed_src,
                    'language': 'python'
                })
                print(f'  OK  {project} #{bug_id}')
            except Exception as e:
                print(f'  SKIP {project} #{bug_id}: {e}')

    with open(OUTPUT / 'bugsinpy.json', 'w', encoding='utf-8') as f:
        json.dump(records, f, indent=2)
    print(f'Saved {len(records)} records to data/processed/bugsinpy/bugsinpy.json')
