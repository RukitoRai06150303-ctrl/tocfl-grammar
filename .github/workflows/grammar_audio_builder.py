"""Build concatenable MP3 banks from the original grammar examples in index.html."""
from pathlib import Path
import json,re,subprocess,hashlib
import numpy as np
RATE=24000
FRAME_BYTES=144
GAPS=(400,1000,2000,3000)
DECKS=("1","2","3","4","5","PICK","IDIOM","COLL")
def read_data():
    # GitHub may contain either the original HTML filename or the Pages filename.
    source=next((p for p in (Path("tocfl-grammar.html"), Path("index.html")) if p.is_file()),None)
    if source is None:
        raise FileNotFoundError("Place tocfl-grammar.html or index.html in the repository root.")
    print(f"Reading grammar data from {source}",flush=True)
    src=source.read_text(encoding="utf-8")
    m=re.search(r'<script type="application/json" id="study-data">(.*?)</script>',src,re.S)
    if not m: raise ValueError("No grammar data")
    data=json.loads(m.group(1))
    assert len(data)==636 and len({x["id"] for x in data})==636
    return data
def encode(samples):
    samples=np.asarray(samples,dtype=np.float32).reshape(-1)
    if not samples.size or not np.isfinite(samples).all(): raise ValueError("Invalid samples")
    payload=subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-f","f32le","-ar",str(RATE),"-ac","1","-i","pipe:0","-c:a","libmp3lame","-b:a","48k","-ar",str(RATE),"-ac","1","-reservoir","0","-write_xing","0","-id3v2_version","0","-write_id3v1","0","-f","mp3","pipe:1"],input=np.clip(samples,-1,1).astype("<f4").tobytes(),stdout=subprocess.PIPE,check=True).stdout
    if not payload or len(payload)%FRAME_BYTES or any(payload[i]!=255 or (payload[i+1]&224)!=224 for i in range(0,len(payload),FRAME_BYTES)):raise ValueError("Invalid tag-free CBR frames")
    return payload
def make_speaker():
    import torch
    from kokoro import KPipeline
    from opencc import OpenCC
    torch.set_num_threads(3)
    repo="hexgrad/Kokoro-82M-v1.1-zh"
    en=KPipeline(lang_code="a",repo_id=repo,model=False)
    def english_phones(text): return next(en(text)).phonemes
    zh=KPipeline(lang_code="z",repo_id=repo,device="cpu",en_callable=english_phones)
    ja=KPipeline(lang_code="j",repo_id="hexgrad/Kokoro-82M",device="cpu")
    cc=OpenCC("t2s")
    def speech(lang,text):
        text=text.replace("…","、" if lang=="ja" else "，").strip()
        if lang=="zh":text=cc.convert(text)
        if not text.endswith(("。","！","？","!","?","、","，")):text+="。"
        pipeline,voice=(zh,"zf_001") if lang=="zh" else (ja,"jf_alpha")
        chunks=[]
        with torch.inference_mode():
            for result in pipeline(text,voice=voice,speed=1):
                a=result.audio
                if a is not None:
                    if hasattr(a,"detach"):a=a.detach().cpu().numpy()
                    chunks.append(np.asarray(a,dtype=np.float32))
        if not chunks:raise RuntimeError(f"No speech: {lang} {text}")
        a=np.concatenate(chunks).reshape(-1)
        if not a.size or not np.isfinite(a).all() or np.max(np.abs(a))<0.0005:raise RuntimeError(f"Invalid speech: {lang} {text}")
        peak=np.max(np.abs(a));ix=np.flatnonzero(np.abs(a)>max(0.001,peak*.004))
        if ix.size:a=a[max(0,ix[0]-2400):min(a.size,ix[-1]+2401)]
        if peak>.92:a=a*.92/peak
        return np.pad(a,(960,960))
    return speech
def build(data,speaker,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    silence={str(ms):encode(np.zeros(round(RATE*ms/1000),np.float32)) for ms in GAPS}
    manifest={"format":"GRAMMAR-AUDIO-V1","bitrate":48000,"voices":{"zh":"Kokoro zf_001","ja":"Kokoro jf_alpha"},"decks":{}}
    done=0;cache={}
    def get(lang,text):
        key=(lang,text)
        if key not in cache:cache[key]=encode(speaker(lang,text))
        return cache[key]
    for group in DECKS:
        filename=f"grammar_audio_{group}.mp3";filepath=out/filename
        with filepath.open("wb") as f:
            def write(b):
                span=[f.tell(),len(b)];f.write(b);return span
            gaps={k:write(v) for k,v in silence.items()}
            entries=[]
            for r in (x for x in data if x["group"]==group):
                entries.append({"id":r["id"],"zhText":r["zh"],"jaText":r["ja"],"zh":write(get("zh",r["zh"])),"ja":write(get("ja",r["ja"]))})
                done+=1
                if done%20==0 or done==len(data):print(f"Generated {done}/{len(data)}: {r['w']}",flush=True)
        size=filepath.stat().st_size
        if not 0<size<90*1024*1024:raise RuntimeError(f"Invalid bank size: {group}")
        manifest["decks"][group]={"file":filename,"bytes":size,"gaps":gaps,"entries":entries,"sha256":hashlib.sha256(filepath.read_bytes()).hexdigest()}
    (out/"grammar_audio_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    print("MP3 data ready",flush=True)
if __name__=="__main__":
    data=read_data();speaker=make_speaker()
    encode(speaker("zh","你好"));encode(speaker("ja","こんにちは"))
    build(data,speaker,"generated-audio")
