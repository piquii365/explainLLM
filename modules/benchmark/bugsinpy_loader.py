from __future__ import annotations

from pathlib import Path
import re


_BUGS_ROOT = Path('data/bugsinpy/projects')


def _sorted_bug_dirs(project_dir: Path) -> list[Path]:
    bugs_root = project_dir / 'bugs'
    if not bugs_root.exists():
        return []

    def _sort_key(path: Path):
        try:
            return int(path.name)
        except ValueError:
            return path.name

    bug_dirs = [p for p in bugs_root.iterdir() if p.is_dir()]
    bug_dirs.sort(key=_sort_key)
    return bug_dirs


def list_bugsinpy_projects(root: str | Path = _BUGS_ROOT) -> list[str]:
    root = Path(root)
    if not root.exists():
        return []
    projects = [p.name for p in root.iterdir() if p.is_dir()]
    projects.sort()
    return projects


def list_bugsinpy_bug_ids(project: str, root: str | Path = _BUGS_ROOT) -> list[str]:
    project_dir = Path(root) / project
    if not project_dir.exists():
        return []
    return [p.name for p in _sorted_bug_dirs(project_dir)]


def _parse_bug_info(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or '=' not in line:
            continue
        key, value = line.split('=', 1)
        result[key.strip()] = value.strip().strip('"')
    return result


def _extract_patch_sides(patch_text: str) -> tuple[str, str]:
    removed: list[str] = []
    added: list[str] = []

    for raw_line in patch_text.splitlines():
        if raw_line.startswith('@@') or raw_line.startswith('diff --git'):
            continue
        if raw_line.startswith('---') or raw_line.startswith('+++'):
            continue
        if raw_line.startswith('-'):
            removed.append(raw_line[1:])
        elif raw_line.startswith('+'):
            added.append(raw_line[1:])

    buggy = '\n'.join(removed).strip()
    fixed = '\n'.join(added).strip()

    if not buggy:
        buggy = patch_text.strip()
    if not fixed:
        fixed = patch_text.strip()

    return buggy, fixed


def _sanitize_token(text: str, default: str) -> str:
    cleaned = re.sub(r'[^A-Za-z0-9_.-]+', '_', text.strip())
    return cleaned or default


def load_bugsinpy_sample(
    project: str | None = None,
    bug_id: str | None = None,
    root: str | Path = _BUGS_ROOT,
) -> dict:
    root = Path(root)
    if not root.exists():
        raise FileNotFoundError(f'BugsInPy root not found: {root}')

    projects = list_bugsinpy_projects(root)
    if not projects:
        raise FileNotFoundError(f'No BugsInPy projects found under: {root}')

    selected_project = project if project in projects else projects[0]
    project_dir = root / selected_project
    bug_dirs = _sorted_bug_dirs(project_dir)
    if not bug_dirs:
        raise FileNotFoundError(f'No bug folders found for project: {selected_project}')

    selected_bug_dir = None
    if bug_id is not None:
        target = str(bug_id).strip()
        for candidate in bug_dirs:
            if candidate.name == target:
                selected_bug_dir = candidate
                break
        if selected_bug_dir is None:
            raise FileNotFoundError(f'Bug id {target} not found in project {selected_project}')
    else:
        selected_bug_dir = bug_dirs[0]

    bug_info_path = selected_bug_dir / 'bug.info'
    patch_path = selected_bug_dir / 'bug_patch.txt'

    if not bug_info_path.exists() or not patch_path.exists():
        raise FileNotFoundError(f'Incomplete bug case at: {selected_bug_dir}')

    bug_info = _parse_bug_info(bug_info_path.read_text(encoding='utf-8', errors='replace'))
    patch_text = patch_path.read_text(encoding='utf-8', errors='replace')
    buggy_code, fixed_code = _extract_patch_sides(patch_text)

    selected_bug_id = selected_bug_dir.name
    test_file = bug_info.get('test_file', 'unknown test file')
    record_id = _sanitize_token(f'bugsinpy-{selected_project}-{selected_bug_id}', 'bugsinpy-case')

    requirement = (
        f'The implementation should satisfy the regression test {test_file} '
        f'for BugsInPy case {selected_project}-{selected_bug_id} without changing intended behavior.'
    )

    return {
        'dataset': 'bugsinpy',
        'project': selected_project,
        'bug_id': selected_bug_id,
        'record_id': record_id,
        'requirement': requirement,
        'error_message': f'Regression failure in BugsInPy case {selected_project}-{selected_bug_id}',
        'source_code': buggy_code,
        'fixed_code': fixed_code,
        'patch_text': patch_text,
        'source_ref': str(selected_bug_dir),
        'bug_info': bug_info,
    }
