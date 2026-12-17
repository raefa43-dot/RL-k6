"""Transparent lexicon sentiment baseline; not a trained language model."""
POSITIVE={"surge","gain","growth","bullish","adoption","approval","inflow","ارتفاع","نمو","مكاسب","إيجابي","صعود"}
NEGATIVE={"crash","loss","hack","ban","bearish","outflow","lawsuit","هبوط","خسائر","اختراق","حظر","سلبي","انخفاض"}
def score_headline(title):
    if not isinstance(title,str) or not title.strip(): raise ValueError("title must be non-empty")
    tokens={token.strip(".,:;!?()[]{}\"'").lower() for token in title.split()}
    positive=sorted(tokens&POSITIVE); negative=sorted(tokens&NEGATIVE); total=len(positive)+len(negative)
    score=(len(positive)-len(negative))/total if total else 0.0
    return {"score":score,"label":"positive" if score>0 else "negative" if score<0 else "neutral","matched_positive":positive,"matched_negative":negative,"method":"transparent_keyword_lexicon_v1"}
