"""Explainable multilingual lexicon baseline; not a trained language model."""
import re
POSITIVE={"surge":1.2,"gain":1,"growth":.8,"bullish":1.2,"adoption":.7,"approval":1.1,"inflow":1.1,"record high":1.3,"ارتفاع":1,"نمو":.8,"مكاسب":1,"إيجابي":1,"صعود":1}
NEGATIVE={"crash":1.5,"loss":1,"hack":1.5,"ban":1.2,"bearish":1.2,"outflow":1.1,"lawsuit":.8,"default":1.4,"insolvency":1.5,"sell-off":1.2,"هبوط":1,"خسائر":1,"اختراق":1.5,"حظر":1.2,"سلبي":1,"انخفاض":.8}
NEGATIONS={"not","no","without","failed","deny","denies","لم","ليس","غير","دون"}
INTENSIFIERS={"sharply":1.5,"strongly":1.4,"severe":1.6,"major":1.25,"بشدة":1.5,"قوي":1.3,"حاد":1.4}
def score_headline(title):
 if not isinstance(title,str) or not title.strip():raise ValueError("title must be non-empty")
 text=" "+" ".join(re.sub(r"[^\\w\\s'-]"," ",title.casefold()).split())+" "
 pos=[];neg=[]
 for phrase,weight in POSITIVE.items():
  idx=text.find(phrase)
  if idx>=0:
   before=text[max(0,idx-36):idx];flip=any(" "+w+" " in before for w in NEGATIONS);boost=any(" "+w+" " in before for w in INTENSIFIERS)
   (neg if flip else pos).append((phrase,weight*(1.25 if boost else 1)))
 for phrase,weight in NEGATIVE.items():
  idx=text.find(phrase)
  if idx>=0:
   before=text[max(0,idx-36):idx];flip=any(" "+w+" " in before for w in NEGATIONS);boost=any(" "+w+" " in before for w in INTENSIFIERS)
   (pos if flip else neg).append((phrase,weight*(1.25 if boost else 1)))
 p=sum(v for _,v in pos);n=sum(v for _,v in neg);score=(p-n)/(p+n) if p+n else 0
 return {"score":round(score,4),"label":"positive" if score>=.2 else "negative" if score<=-.2 else "neutral","confidence":round(min(1,(p+n)/2),4),"matched_positive":[k for k,_ in pos],"matched_negative":[k for k,_ in neg],"method":"explainable_lexicon_v2"}
