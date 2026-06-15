from pathlib import Path


EXCLUDED_DIRS = {
    '.git',
    '__pycache__',
    '.venv',
    'venv',
    'node_modules',
    'build',
    'dist',
}


def collect_python_sources(project_path: str | Path) -> tuple[str, str, int]:
    project_path = Path(project_path)

    if not project_path.exists():
        raise FileNotFoundError(f'Path not found: {project_path}')

    if project_path.is_file():
        source = project_path.read_text(encoding='utf-8')
        return source, project_path.stem, 1

    py_files = [
        path for path in project_path.rglob('*.py')
        if not any(part in EXCLUDED_DIRS for part in path.parts)
    ]
    py_files.sort()

    if not py_files:
        raise FileNotFoundError(f'No Python files found under: {project_path}')

    chunks = []
    for path in py_files:
        rel = path.relative_to(project_path)
        content = path.read_text(encoding='utf-8', errors='replace')
        chunks.append(f'# FILE: {rel.as_posix()}\n{content}')

    source = '\n\n'.join(chunks)
    return source, project_path.name, len(py_files)