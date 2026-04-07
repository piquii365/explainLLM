import ast
from dataclasses import dataclass
from typing import List

@dataclass
class CodeArtifact:
    name: str
    kind: str            # 'class' | 'function'
    docstring: str
    signature: str
    line_start: int
    line_end: int
    body_preview: str    # first 300 characters

def extract_artifacts(source_code: str) -> List[CodeArtifact]:
    """Parse Python source and return all classes and functions."""
    artifacts = []
    try:
        tree = ast.parse(source_code)
    except SyntaxError as e:
        return [CodeArtifact('PARSE_ERROR','error',str(e),'',0,0,'')]

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args   = [a.arg for a in node.args.args]
            sig    = f"def {node.name}({', '.join(args)}):"
            doc    = ast.get_docstring(node) or ''
            lines  = source_code.splitlines()[node.lineno:node.end_lineno]
            artifacts.append(CodeArtifact(
                name=node.name, kind='function', docstring=doc,
                signature=sig, line_start=node.lineno,
                line_end=node.end_lineno,
                body_preview='\n'.join(lines)[:300]
            ))
        elif isinstance(node, ast.ClassDef):
            doc = ast.get_docstring(node) or ''
            artifacts.append(CodeArtifact(
                name=node.name, kind='class', docstring=doc,
                signature=f'class {node.name}:',
                line_start=node.lineno, line_end=node.end_lineno,
                body_preview=''
            ))
    return artifacts

def artifacts_to_text(artifacts: List[CodeArtifact]) -> str:
    """Flatten artifacts into a single text block for embedding."""
    out = []
    for a in artifacts:
        out.append(f'[{a.kind.upper()}] {a.signature}')
        if a.docstring:
            out.append(f'  Docstring: {a.docstring[:200]}')
        if a.body_preview:
            out.append(f'  Body: {a.body_preview[:200]}')
    return '\n'.join(out)
