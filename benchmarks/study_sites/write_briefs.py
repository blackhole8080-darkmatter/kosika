# Briefs written by another model (Qwen3 4B), which is not told what the
# builder can do. Practice briefs may be read; sealed ones only after the
# builder is frozen. Prints hashes only.
import hashlib,json,os,random,sys
from llama_cpp import Llama
kind,seed,n,out=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),sys.argv[4]
r=random.Random(seed)
SUB={"practice":["the water cycle","World War One","Spanish food words","Newton's laws","human digestion","supply and demand","the solar system","Python basics"],
"sealed":["plant cells","the French Revolution","basic chemistry","first aid","music theory","computer networks","weather and climate","the human heart","ancient Egypt","electric circuits","world capitals","grammar terms"]}[kind]
WHO=["a school student with an exam soon","a university student","an adult learning in the evenings","a parent helping their child","a tutor","someone studying on a phone on the bus"]
r.shuffle(SUB)
llm=Llama("/tmp/lm/q4b.gguf",n_ctx=4096,n_threads=4,verbose=False)
os.makedirs(out,exist_ok=True)
for i in range(n):
    p=f"""Write one chat message from {r.choice(WHO)} to an assistant. They are studying {SUB[i]}. They want a small study website that works offline, made from the notes they paste in.
First, in two to five ordinary sentences, they ask for the website and name the three to six things it should have or do to help them study and test themselves, and how it should look, in their own words. They are specific.
Then they paste their own study notes: at least twelve real facts, arranged the way this person would really write notes.
Write only the message itself."""
    a=llm.create_chat_completion([{"role":"user","content":p}],temperature=0.9,seed=seed+i,max_tokens=1100)
    t=a["choices"][0]["message"]["content"].strip()+"\n"
    f=f"{out}/{kind}-{i+1}.txt"; open(f,"w").write(t)
    print(f"{kind}-{i+1}",hashlib.sha256(t.encode()).hexdigest(),a["choices"][0]["finish_reason"],flush=True)
