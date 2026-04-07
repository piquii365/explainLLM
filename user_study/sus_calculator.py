QUESTIONS = [
    'I think that I would like to use this system frequently.',
    'I found the system unnecessarily complex.',
    'I thought the system was easy to use.',
    'I think I would need support from a technical person to use this system.',
    'I found the various functions in this system were well integrated.',
    'I thought there was too much inconsistency in this system.',
    'I would imagine most people would learn to use this system very quickly.',
    'I found the system very cumbersome to use.',
    'I felt very confident using the system.',
    'I needed to learn a lot of things before I could get going with this system.'
]

def calculate(responses: list) -> float:
    """Responses: 10 integers 1-5. Returns score 0-100."""
    assert len(responses) == 10
    total = sum(
        (r - 1) if i % 2 == 0 else (5 - r)
        for i, r in enumerate(responses)
    )
    return total * 2.5

def interpret(score: float) -> str:
    if score >= 85: return 'Excellent'
    if score >= 72: return 'Good'
    if score >= 65: return 'Acceptable — Objective 6 PASSED'
    if score >= 51: return 'Marginal'
    return 'Unacceptable'
