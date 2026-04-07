import subprocess, tempfile, os, textwrap
from dataclasses import dataclass

@dataclass
class ExecResult:
    passed:    bool
    stdout:    str
    stderr:    str
    exit_code: int
    timed_out: bool = False

def run_snippet(code: str, timeout: int = 10) -> ExecResult:
    """Write code to a temp .py file and execute it safely."""
    with tempfile.NamedTemporaryFile(
        mode='w', suffix='.py', delete=False, encoding='utf-8'
    ) as f:
        f.write(textwrap.dedent(code))
        fname = f.name
    try:
        r = subprocess.run(
            ['python', fname],
            capture_output=True, text=True,
            timeout=timeout, encoding='utf-8'
        )
        return ExecResult(
            passed=(r.returncode == 0),
            stdout=r.stdout[:2000],
            stderr=r.stderr[:2000],
            exit_code=r.returncode
        )
    except subprocess.TimeoutExpired:
        return ExecResult(False, '', 'TIMEOUT', -1, timed_out=True)
    finally:
        os.unlink(fname)

def run_pytest_on_file(test_path: str, timeout: int = 30) -> ExecResult:
    r = subprocess.run(
        ['python', '-m', 'pytest', test_path, '-v', '--tb=short'],
        capture_output=True, text=True, timeout=timeout, encoding='utf-8'
    )
    return ExecResult(
        passed=(r.returncode == 0),
        stdout=r.stdout[:3000],
        stderr=r.stderr[:1000],
        exit_code=r.returncode
    )
