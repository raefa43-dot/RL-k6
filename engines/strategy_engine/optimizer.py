"""Deterministic grid enumeration with explicit parameter-space limits."""
from itertools import product
def parameter_grid(space,max_combinations=10000):
    if not isinstance(space,dict) or not space: raise ValueError("space must be a non-empty mapping")
    keys=sorted(space)
    values=[]
    total=1
    for key in keys:
        choices=list(space[key])
        if not choices: raise ValueError(f"empty choices for {key}")
        total*=len(choices)
        if total>max_combinations: raise ValueError("parameter grid exceeds max_combinations")
        values.append(choices)
    return [dict(zip(keys,combo)) for combo in product(*values)]
