import subprocess, json, os
from pathlib import Path

PROJECTS = ['Chart', 'Closure', 'Lang', 'Math', 'Mockito', 'Time']
BUG_COUNTS = {'Chart': 26, 'Closure': 133, 'Lang': 65,
              'Math': 106, 'Mockito': 38, 'Time': 27}
OUTPUT_DIR = Path('data/processed/defects4j')
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def checkout_bug(project, bug_id, version, work_dir):
    cmd = ['defects4j', 'checkout',
           '-p', project, '-v', f'{bug_id}{version}', '-w', work_dir]
    subprocess.run(cmd, check=True, capture_output=True)

def get_modified_classes(work_dir):
    cmd = ['defects4j', 'export', '-p', 'classes.modified', '-w', work_dir]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout.strip().split('\n')

def read_source(work_dir, class_name):
    # Convert com.example.Foo -> src/main/java/com/example/Foo.java
    path = class_name.replace('.', '/') + '.java'
    for root in ['src/main/java', 'src']:
        full = Path(work_dir) / root / path
        if full.exists():
            return full.read_text(errors='replace')
    return ''

records = []
for project in PROJECTS:
    for bug_id in range(1, BUG_COUNTS[project] + 1):
        buggy_dir = f'/tmp/d4j_{project}_{bug_id}_buggy'
        fixed_dir = f'/tmp/d4j_{project}_{bug_id}_fixed'
        try:
            checkout_bug(project, bug_id, 'b', buggy_dir)
            checkout_bug(project, bug_id, 'f', fixed_dir)
            classes = get_modified_classes(buggy_dir)
            for cls in classes:
                record = {
                    'id': f'{project}_{bug_id}',
                    'project': project,
                    'bug_id': bug_id,
                    'class': cls,
                    'buggy_code': read_source(buggy_dir, cls),
                    'fixed_code': read_source(fixed_dir, cls),
                    'language': 'java'
                }
                records.append(record)
        except Exception as e:
            print(f'Skipping {project} {bug_id}: {e}')

with open(OUTPUT_DIR / 'defects4j.json', 'w') as f:
    json.dump(records, f, indent=2)
print(f'Saved {len(records)} records.')


