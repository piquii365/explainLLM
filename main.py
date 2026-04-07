# main.py
import argparse
import json
from pathlib import Path

from modules.explainability.renderer import render_report


def _prompt_for_path(prompt: str) -> str:
    value = input(prompt).strip()
    if not value:
        raise SystemExit('No file selected.')
    return value


def _select_file(title: str, filetypes: list[tuple[str, str]], prompt: str) -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.update()
        selected = filedialog.askopenfilename(title=title, filetypes=filetypes)
        root.destroy()
        if selected:
            return selected
    except Exception:
        pass

    return _prompt_for_path(prompt)


def _resolve_code_path(args: argparse.Namespace) -> Path:
    if args.code:
        return Path(args.code)
    if args.select_files:
        return Path(
            _select_file(
                title='Select Python source file',
                filetypes=[('Python files', '*.py'), ('All files', '*.*')],
                prompt='Enter the path to the Python source file: ',
            )
        )
    raise SystemExit('Provide --code or use --select-files.')


def _resolve_requirement(args: argparse.Namespace) -> str:
    if args.requirement:
        return args.requirement
    if args.requirement_file:
        return Path(args.requirement_file).read_text(encoding='utf-8').strip()
    if args.select_files:
        requirement_path = _select_file(
            title='Select requirement text file',
            filetypes=[('Text files', '*.txt'), ('Markdown files', '*.md'), ('All files', '*.*')],
            prompt='Enter the path to the requirement text file: ',
        )
        return Path(requirement_path).read_text(encoding='utf-8').strip()
    return ''


def main():
    ap = argparse.ArgumentParser(description='ExplainLLM Framework')
    ap.add_argument('--mode', choices=['validate','debug','full'], default='full')
    ap.add_argument('--requirement', type=str, default='')
    ap.add_argument('--requirement-file', type=str, default='',
                    help='Path to a text file containing the requirement')
    ap.add_argument('--code',  type=str, default='',
                    help='Path to the Python source file')
    ap.add_argument('--select-files', action='store_true',
                    help='Open file selectors for the source file and requirement file')
    ap.add_argument('--error', type=str, default='',
                    help='Failing test error message (for debug mode)')
    ap.add_argument('--out',   type=str, default='output',
                    help='Output folder for all reports')
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    code_path = _resolve_code_path(args)
    requirement = _resolve_requirement(args)
    source = code_path.read_text(encoding='utf-8')
    rid = code_path.stem

    val_report = dbg_report = None

    if args.mode in ('validate', 'full') and requirement:
        from modules.validation.pipeline import run_validation

        val_report = run_validation(requirement, source, rid)
        (out / 'conformance_report.json').write_text(
            json.dumps(val_report, indent=2), encoding='utf-8')

    if args.mode in ('debug', 'full') and args.error:
        from modules.debugging.autosd_engine import run_autosd

        dbg_report = run_autosd(source, args.error, rid)
        (out / 'debug_report.json').write_text(
            json.dumps(dbg_report, indent=2, default=str), encoding='utf-8')

    html = render_report(
        validation_report=val_report,
        debug_report=dbg_report,
        output_path=str(out / 'explanation_report.html')
    )
    print(f'Done. Open this file in your browser: {html}')

if __name__ == '__main__':
    main()

