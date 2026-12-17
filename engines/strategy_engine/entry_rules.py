"""Pure entry-rule composition for closed-candle research signals."""
import pandas as pd
def combine_entry_rules(frame, rules, minimum_votes=1):
    if not isinstance(frame,pd.DataFrame) or frame.empty: raise ValueError("frame must be non-empty")
    if not rules or not all(callable(rule) for rule in rules): raise ValueError("rules must be callable")
    if isinstance(minimum_votes,bool) or not isinstance(minimum_votes,int) or not 1<=minimum_votes<=len(rules): raise ValueError("invalid minimum_votes")
    votes=[]
    for rule in rules:
        value=rule(frame.copy())
        if not isinstance(value,pd.Series) or not value.index.equals(frame.index): raise ValueError("each rule must return an index-aligned Series")
        votes.append(value.fillna(False).astype(bool))
    count=pd.concat(votes,axis=1).sum(axis=1)
    return count.ge(minimum_votes).rename("entry_allowed")
