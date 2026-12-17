"""Pure entry-rule composition for closed-candle research signals."""

import numpy as np
import pandas as pd


def combine_entry_rules(frame, rules, minimum_votes=1):
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("frame must be non-empty")
    if not isinstance(rules, (list, tuple)) or not rules or not all(callable(rule) for rule in rules):
        raise ValueError("rules must be a non-empty sequence of callables")
    if (isinstance(minimum_votes, bool) or not isinstance(minimum_votes, int)
            or not 1 <= minimum_votes <= len(rules)):
        raise ValueError("invalid minimum_votes")

    votes = []
    for rule in rules:
        value = rule(frame.copy())
        if not isinstance(value, pd.Series) or not value.index.equals(frame.index):
            raise ValueError("each rule must return an index-aligned Series")
        valid_values = value.map(
            lambda item: (
                item is None or item is pd.NA
                or (isinstance(item, (float, np.floating)) and np.isnan(item))
                or isinstance(item, (bool, np.bool_))
            )
        )
        if not bool(valid_values.all()):
            raise ValueError("entry rule values must be boolean or missing")
        votes.append(value.fillna(False).astype(bool))

    count = pd.concat(votes, axis=1).sum(axis=1)
    return count.ge(minimum_votes).rename("entry_allowed")
