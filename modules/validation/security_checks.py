from __future__ import annotations

import ast
import re


_SECRET_PATTERNS = [
    re.compile(r'api[_-]?key\s*=\s*[\"\'][A-Za-z0-9_\-]{12,}[\"\']', re.IGNORECASE),
    re.compile(r'secret\s*=\s*[\"\'][^\"\']{8,}[\"\']', re.IGNORECASE),
    re.compile(r'password\s*=\s*[\"\'][^\"\']{8,}[\"\']', re.IGNORECASE),
]


def _find_forbidden_calls(tree: ast.AST) -> list[dict]:
    violations: list[dict] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        if isinstance(node.func, ast.Name) and node.func.id in {'eval', 'exec'}:
            violations.append({
                'constraint_id': 'SEC-02',
                'severity': 'high',
                'message': f'Forbidden dynamic execution via {node.func.id}().',
                'line': getattr(node, 'lineno', None),
            })

        if isinstance(node.func, ast.Attribute):
            if node.func.attr == 'system' and isinstance(node.func.value, ast.Name) and node.func.value.id == 'os':
                violations.append({
                    'constraint_id': 'SEC-03',
                    'severity': 'medium',
                    'message': 'Command execution through os.system detected.',
                    'line': getattr(node, 'lineno', None),
                })

            if node.func.attr in {'run', 'Popen', 'call'} and isinstance(node.func.value, ast.Name) and node.func.value.id == 'subprocess':
                for kw in node.keywords:
                    if kw.arg == 'shell' and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        violations.append({
                            'constraint_id': 'SEC-04',
                            'severity': 'high',
                            'message': 'subprocess call uses shell=True, which increases injection risk.',
                            'line': getattr(node, 'lineno', None),
                        })

    return violations


def run_security_checks(source_code: str, record_id: str = 'unnamed') -> dict:
    constraints = [
        {'id': 'SEC-01', 'description': 'No hard-coded credentials in source code.'},
        {'id': 'SEC-02', 'description': 'No use of eval() or exec().'},
        {'id': 'SEC-03', 'description': 'No unsafe shell invocation through os.system().'},
        {'id': 'SEC-04', 'description': 'No subprocess shell=True usage.'},
    ]

    violations: list[dict] = []

    for pattern in _SECRET_PATTERNS:
        for match in pattern.finditer(source_code):
            violations.append({
                'constraint_id': 'SEC-01',
                'severity': 'high',
                'message': 'Potential hard-coded credential detected.',
                'span': [match.start(), match.end()],
                'excerpt': source_code[max(match.start() - 20, 0): match.end() + 20],
            })

    try:
        tree = ast.parse(source_code)
    except SyntaxError as exc:
        violations.append({
            'constraint_id': 'SEC-00',
            'severity': 'high',
            'message': f'Syntax error prevents full security audit: {exc.msg}',
            'line': exc.lineno,
        })
    else:
        violations.extend(_find_forbidden_calls(tree))

    unique_constraint_ids = {v['constraint_id'] for v in violations if 'constraint_id' in v}
    total_constraints = len(constraints)
    failed = min(total_constraints, len(unique_constraint_ids - {'SEC-00'}))
    compliance_score = max(0.0, round((total_constraints - failed) / total_constraints, 4))

    if violations:
        rationale = (
            f'{len(violations)} potential security issue(s) detected across '
            f'{len(unique_constraint_ids)} constraint area(s).'
        )
    else:
        rationale = 'No obvious high-risk security violations detected by static checks.'

    reasoning_trace = [
        {
            'step': 'SECURITY_AUDIT',
            'constraints_checked': constraints,
            'violations_found': len(violations),
            'rationale': rationale,
        }
    ]

    return {
        'record_id': record_id,
        'constraints': constraints,
        'violations': violations,
        'compliance_score': compliance_score,
        'rationale': rationale,
        'reasoning_trace': reasoning_trace,
    }
