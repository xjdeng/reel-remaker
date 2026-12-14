#!/usr/bin/env python3
"""Local deterministic helpers. Run from the user's workspace, not the skill folder."""
import argparse, contextlib, json, math, os, re, shutil, subprocess, sys, tempfile, time, urllib.parse, urllib.request
from pathlib import Path


def run(args, timeout=180):
    p = subprocess.run([str(x) for x in args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    if p.returncode:
        raise RuntimeError(f'{Path(str(args[0])).name} failed ({p.returncode}): {p.stderr[-1500:]}')
    return p.stdout


def write_json(path, obj):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+'.tmp'); tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding='utf-8'); tmp.replace(path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def canonical_url(url):
    u = urllib.parse.urlsplit(url.strip())
    if u.scheme != 'https' or u.netloc.lower() not in {'instagram.com','www.instagram.com','m.instagram.com'}:
        raise ValueError('Use an https Instagram reel/post URL, or provide a local MP4.')
    m = re.fullmatch(r'/(?:reel|reels|p)/([A-Za-z0-9_-]+)/?', u.path)
    if not m: raise ValueError('Expected a direct Instagram reel/post link, not a profile or share redirect.')
    return f'https://www.instagram.com/reel/{m[1]}/' if '/p/' not in u.path else f'https://www.instagram.com/p/{m[1]}/'


def probe(path):
    d = json.loads(run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',path]))
    v = next((s for s in d['streams'] if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic')), None)
    if not v: raise ValueError('No video stream')
    duration = float(v.get('duration') or d['format'].get('duration') or 0)
    if not math.isfinite(duration) or duration <= 0: raise ValueError('Invalid video duration')
    return {'duration':duration,'width':v['width'],'height':v['height'],'audio':any(s['codec_type']=='audio' for s in d['streams'])}


def chrome_path():
    choices=[os.environ.get('REEL_CHROME'), shutil.which('google-chrome'), shutil.which('chrome'), '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome']
    for k in ('PROGRAMFILES','PROGRAMFILES(X86)','LOCALAPPDATA'):
        if os.environ.get(k): choices.append(str(Path(os.environ[k])/'Google/Chrome/Application/chrome.exe'))
    return next((x for x in choices if x and Path(x).is_file()), None)


def hf_path():
    # Explicitly configured native binary takes precedence.
    p=os.environ.get('REEL_HIGGSFIELD')
    if p and Path(p).is_file() and Path(p).suffix.lower() not in ('.cmd','.bat'): return p
    # On Windows prefer executable over npm's .cmd shim (no shell execution).
    for name in ('higgsfield.exe','hf.exe','higgsfield','hf'):
        p=shutil.which(name)
        if p and Path(p).suffix.lower() not in ('.cmd','.bat'):
            # `hf` can also mean Hugging Face CLI; verify ambiguous aliases.
            if name.startswith('hf'):
                try:
                    help_text=run([p,'generate','--help'],timeout=10).lower()
                    if not all(word in help_text for word in ('create','cost','wait')): continue
                except (RuntimeError,subprocess.TimeoutExpired): continue
            return p
    raise RuntimeError('Native Higgsfield CLI executable not found. Install from official releases or set REEL_HIGGSFIELD to its full path.')


def doctor():
    import importlib.util
    try: hf=hf_path()
    except RuntimeError: hf=None
    return {'python':sys.executable,'ffmpeg':shutil.which('ffmpeg'),'ffprobe':shutil.which('ffprobe'),'chrome':chrome_path(),'higgsfield':hf,'modules':{k:importlib.util.find_spec(k) is not None for k in ('yt_dlp','playwright','PIL','faster_whisper')}}


@contextlib.contextmanager
def isolated_chrome(profile=None, visible=False):
    """Never connect to the user's regular Chrome or expose CDP outside loopback."""
    from playwright.sync_api import sync_playwright
    chrome=chrome_path()
    if not chrome: raise RuntimeError('Google Chrome not found; install or set REEL_CHROME.')
    with tempfile.TemporaryDirectory(prefix='reel-chrome-') as temp:
        data=Path(profile).resolve() if profile else Path(temp)
        # Persistent profile must be a tool-created, marked profile (not an existing Chrome profile).
        if profile and not (data/'.reel-remaker-profile').is_file(): raise ValueError('Not a dedicated reel-remaker profile.')
        # Chrome selects a free ephemeral port and records it in DevToolsActivePort.
        portfile=data/'DevToolsActivePort'; portfile.unlink(missing_ok=True)
        args=[chrome,f'--user-data-dir={data}','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1','--no-first-run','--no-default-browser-check','about:blank']
        if not visible: args.append('--headless=new')
        proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(120):
                if proc.poll() is not None: raise RuntimeError('Dedicated Chrome exited; profile may be in use.')
                if portfile.exists():
                    port=portfile.read_text().splitlines()[0]
                    if port.isdigit(): break
                time.sleep(.25)
            else: raise RuntimeError('Dedicated Chrome CDP did not start.')
            with sync_playwright() as p:
                browser=p.chromium.connect_over_cdp(f'http://127.0.0.1:{port}',timeout=10000)
                context=browser.contexts[0]
                yield context
                browser.close()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=10)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()


def snap_download(url, dest):
    # Public URL only; never enter passwords, solve challenges or share cookies.
    with isolated_chrome() as ctx:
        page=ctx.new_page()
        page.goto('https://snapinsta.to/en46',wait_until='domcontentloaded',timeout=35000)
        box=page.locator('input[type="url"], input[name="url"], input[type="text"]').first
        box.fill(url,timeout=10000)
        page.get_by_role('button',name=re.compile(r'^\s*(download|get|submit)\s*$',re.I)).first.click(timeout=10000)
        links=page.get_by_role('link',name=re.compile(r'^\s*Download(?:\s+Video)?(?:\s+MP4)?\s*$',re.I))
        links.first.wait_for(state='visible',timeout=60000)
        if links.count()!=1: raise RuntimeError('Downloader returned ambiguous results; use local MP4 instead.')
        href=links.first.get_attribute('href')
        if not href: raise RuntimeError('No video link on downloader result.')
        href=urllib.parse.urljoin(page.url,href)
        parsed=urllib.parse.urlsplit(href)
        if parsed.scheme!='https' or parsed.username or parsed.password or parsed.hostname in ('localhost','127.0.0.1','::1'): raise RuntimeError('Unsafe/non-HTTPS download link.')
        response=ctx.request.get(href,timeout=60000)
        if not response.ok: raise RuntimeError(f'Downloader returned HTTP {response.status}')
        if 'text/html' in response.headers.get('content-type',''): raise RuntimeError('Downloader returned a page rather than video.')
        dest.write_bytes(response.body())


def init_profile(profile):
    profile=Path(profile).resolve()
    if profile.exists() and any(profile.iterdir()) and not (profile/'.reel-remaker-profile').exists():
        raise ValueError('Choose a new empty directory for the dedicated Instagram profile.')
    profile.mkdir(parents=True,exist_ok=True); (profile/'.reel-remaker-profile').touch()
    return {'profile':str(profile),'chrome':chrome_path()}


def instagram_download(url, job, profile):
    """Optional eligible signed-in access; extension must already be user-installed.
    Does not enter credentials, export cookies, or defeat Instagram restrictions.
    """
    url=canonical_url(url); job=Path(job); job.mkdir(parents=True,exist_ok=True)
    dest=job/'source.mp4'; manifest=job/'source.json'
    if dest.exists():
        if manifest.exists() and read_json(manifest).get('source')==url: return {'method':'cached',**probe(dest)}
        raise ValueError('Job already has a source; use a new job folder.')
    with tempfile.TemporaryDirectory(dir=job) as td:
        tmp=Path(td)/'download.mp4'
        with isolated_chrome(profile,visible=False) as ctx:
            page=ctx.new_page(); page.goto(url,wait_until='domcontentloaded',timeout=35000)
            # Selector verified in an older IMDownloader version; fail closed if absent.
            button=page.locator('div.extension__download_post[data-ext-rule="feed"][data-ext-page="post"]')
            button.first.wait_for(state='visible',timeout=20000)
            if button.count()!=1: raise RuntimeError('No unambiguous reel download control.')
            if canonical_url(page.url)!=url: raise RuntimeError('Instagram redirected; sign-in or access may be required.')
            with page.expect_download(timeout=60000) as event: button.click(timeout=10000)
            download=event.value
            # If the filename does not identify the requested shortcode, do not silently accept a different post.
            shortcode=url.rstrip('/').split('/')[-1]
            if shortcode not in download.suggested_filename: raise RuntimeError('Extension did not identify the requested reel in its filename. Verify and supply a local MP4.')
            download.save_as(str(tmp))
        facts=probe(tmp); tmp.replace(dest)
    write_json(manifest,{'source':url,'method':'authorized-instagram-extension',**facts}); return {'method':'authorized-instagram-extension',**facts}


def acquire(source, job, allow_snap=False):
    job=Path(job); job.mkdir(parents=True,exist_ok=True); dest=job/'source.mp4'
    is_local=Path(source).is_file() if not source.startswith(('https://','http://')) else False
    identity=str(Path(source).resolve()) if is_local else canonical_url(source)
    manifest=job/'source.json'
    if dest.exists() and manifest.exists():
        old=read_json(manifest)
        if old.get('source')!=identity: raise ValueError('Job already contains a different source.')
        return {'method':'cached',**probe(dest)}
    with tempfile.TemporaryDirectory(dir=job) as td:
        tmp=Path(td)/'download.mp4'
        if is_local:
            shutil.copyfile(source,tmp); method='local'
        else:
            try:
                run([sys.executable,'-m','yt_dlp','--ignore-config','--no-playlist','--no-progress','-f','mp4/best','--merge-output-format','mp4','-o',tmp,identity],timeout=120)
                probe(tmp); method='yt-dlp'
            except (RuntimeError,ValueError,subprocess.TimeoutExpired) as e:
                err=str(e).lower()
                if any(s in err for s in ('age-restricted','age restricted','certain audiences','private account')):
                    raise RuntimeError('Source may require authorized signed-in access. Use an eligible account or a permitted local MP4; no bypass.') from None
                if not allow_snap: raise RuntimeError('Direct retrieval failed; isolated SnapInsta fallback requires prior user permission, or supply local MP4.') from None
                tmp.unlink(missing_ok=True); snap_download(identity,tmp); method='snapinsta.to'
        facts=probe(tmp); tmp.replace(dest)
    write_json(manifest,{'source':identity,'method':method,**facts})
    return {'method':method,**facts}


def sheet(video, dest, times):
    from PIL import Image, ImageDraw, ImageOps
    dest=Path(dest); dest.parent.mkdir(parents=True,exist_ok=True)
    cols=min(5,len(times)); w,h=224,400
    canvas=Image.new('RGB',(cols*w,math.ceil(len(times)/cols)*(h+25)), '#181818'); draw=ImageDraw.Draw(canvas)
    with tempfile.TemporaryDirectory() as td:
        for i,t in enumerate(times):
            f=Path(td)/'frame.png'
            f.unlink(missing_ok=True)
            run(['ffmpeg','-y','-v','error','-ss',f'{t:.3f}','-i',video,'-frames:v','1',f],timeout=30)
            if not f.exists(): raise RuntimeError(f'No decoded frame near {t:.2f}s')
            with Image.open(f) as im: frame=ImageOps.contain(im.convert('RGB'),(w,h))
            x,y=(i%cols)*w,(i//cols)*(h+25); canvas.paste(frame,(x+(w-frame.width)//2,y+25+(h-frame.height)//2)); draw.text((x+6,y+5),f'~{t:.2f}s',fill='white')
    canvas.save(dest)


def analyze(video, out, transcribe=False):
    out=Path(out); out.mkdir(parents=True,exist_ok=True); facts=probe(video); duration=facts['duration']
    # Cap sample count and split images for agent vision tools.
    end=max(0,duration-.15); step=max(.5,duration/90)
    times=sorted(set([round(i*step,3) for i in range(math.ceil(duration/step)) if i*step<end]+[round(end,3)]))
    if len(times)==1 and times[0]!=0: times.insert(0,0)
    pages=[]
    for i in range(0,len(times),20):
        p=out/f'overview_{i//20+1:02d}.jpg'; sheet(video,p,times[i:i+20]); pages.append(str(p))
    hook=out/'hook.jpg'; sheet(video,hook,[round(i*.2,3) for i in range(15) if i*.2<=end]);
    run(['ffmpeg','-y','-v','error','-i',video,'-frames:v','1',out/'opening.png'])
    facts.update({'sheets':pages,'hook':str(hook),'opening':str(out/'opening.png'),'sample_times_approx':times})
    tr={'status':'not_requested' if facts['audio'] else 'no_audio','segments':[]}
    if transcribe and facts['audio']:
        try:
            from faster_whisper import WhisperModel
            model=WhisperModel('small',device='cpu',compute_type='int8')
            segments,info=model.transcribe(str(video),vad_filter=True,beam_size=3)
            tr={'status':'ok','language':info.language,'segments':[{'start':s.start,'end':s.end,'text':s.text.strip()} for s in segments]}
        except Exception as e: tr={'status':'failed','error':str(e)[:500],'segments':[]}
    write_json(out/'transcript.json',tr); facts['transcription']=tr['status']; write_json(out/'analysis.json',facts); return facts


def quote_amount(raw):
    if not isinstance(raw,dict): raise ValueError('Unexpected quote schema')
    obj=raw.get('cost',raw)
    if not isinstance(obj,dict): raise ValueError('Unexpected quote schema')
    n=obj.get('credits_exact',obj.get('credits'))
    if isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or n<0: raise ValueError('No valid numeric credit quote; no generation submitted.')
    return n


def hf_call(operation, model, flags):
    return json.loads(run([hf_path(),'generate',operation,model,*flags,'--json'],timeout=180))


def validate_request(request):
    model=request['model']; flags=request['flags']
    if not isinstance(model,str) or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*',model): raise ValueError('Invalid model identifier')
    if not isinstance(flags,list) or len(flags)%2 or any(not isinstance(x,str) for x in flags): raise ValueError('flags must be alternating flag/value strings')
    forbidden={'wait','wait-timeout','wait-interval','json','count','no-color','help','workspace','api-key','token','unlim','unlimited','billing-mode','billing_mode'}
    for flag,value in zip(flags[::2],flags[1::2]):
        if not re.fullmatch(r'--[a-zA-Z][a-zA-Z0-9_-]*',flag) or flag[2:].replace('_','-') in forbidden or value.startswith('--'): raise ValueError(f'Unsafe or unsupported flag: {flag}')
    if '--prompt' not in flags[::2]: raise ValueError('Prompt required')
    return model,flags


def submit(job, request_file, key, cap, quote_only=False):
    """One generation per key. Exclusive reservation + cumulative quoted cap. Never resubmit unknown outcome."""
    if not re.fullmatch(r'[A-Za-z0-9_-]+',key): raise ValueError('Invalid request key')
    if not math.isfinite(cap) or cap<0: raise ValueError('Invalid job budget')
    job=Path(job); job.mkdir(parents=True,exist_ok=True); req=read_json(request_file); model,flags=validate_request(req)
    state=job/'generation-state.json'; lock=job/'.submit.lock'
    try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError: raise RuntimeError('Job submission locked. Reconcile provider history before removing a stale lock.') from None
    os.close(fd)
    try:
        entries=read_json(state) if state.exists() else {}
        if key in entries:
            if entries[key]['request']!=req: raise ValueError('Key already used with different request; never overwrite it.')
            return entries[key]
        if any(x.get('status')=='submitting' for x in entries.values()): raise RuntimeError('Previous submission outcome is unknown; reconcile before new spending.')
        quote=hf_call('cost',model,flags); amount=quote_amount(quote)
        spent=sum(x['quoted_credits'] for x in entries.values())
        if spent+amount>cap+1e-9: raise RuntimeError(f'Quote {amount:g} + reserved {spent:g} exceeds authorized job cap {cap:g}.')
        entry={'status':'quoted','request':req,'quote':quote,'quoted_credits':amount,'previous_reserved':spent,'cap':cap}
        if quote_only:return entry
        entry['status']='submitting'; entries[key]=entry; write_json(state,entries)
        # Exceptions leave reservation on disk; check history before any further paid call.
        result=hf_call('create',model,flags)
        entry['result']=result
        # An unexpected JSON success shape must not be treated as an acknowledged job.
        def job_ids(obj):
            if isinstance(obj,dict):
                direct=[obj[k] for k in ('id','job_id','jobId','generation_id') if isinstance(obj.get(k),str) and obj[k]]
                return direct or [i for k in ('result','results','job','jobs','data') if k in obj for i in job_ids(obj[k])]
            if isinstance(obj,list): return [i for v in obj for i in job_ids(v)]
            return []
        ids=job_ids(result)
        if len(ids)==1: entry.update(status='submitted',job_id=ids[0])
        write_json(state,entries)
        return entry
    finally: lock.unlink(missing_ok=True)


def fetch(url,dest):
    u=urllib.parse.urlsplit(url)
    if u.scheme!='https' or u.username or u.password: raise ValueError('Use verified provider HTTPS result URL.')
    dest=Path(dest); dest.parent.mkdir(parents=True,exist_ok=True); tmp=dest.with_suffix(dest.suffix+'.part')
    with urllib.request.urlopen(url,timeout=90) as r, tmp.open('wb') as f: shutil.copyfileobj(r,f)
    if dest.suffix.lower()=='.mp4': probe(tmp)
    else:
        from PIL import Image
        with Image.open(tmp) as im: im.verify()
        if dest.suffix.lower()=='.png':
            converted=dest.with_suffix('.convert.png')
            with Image.open(tmp) as im: im.convert('RGB').save(converted)
            tmp.unlink(); tmp=converted
    tmp.replace(dest); return {'path':str(dest),'bytes':dest.stat().st_size}


def main():
    p=argparse.ArgumentParser(); s=p.add_subparsers(dest='cmd',required=True)
    s.add_parser('doctor')
    a=s.add_parser('acquire'); a.add_argument('source'); a.add_argument('job'); a.add_argument('--allow-snap',action='store_true')
    a=s.add_parser('profile-init'); a.add_argument('profile')
    a=s.add_parser('instagram'); a.add_argument('url'); a.add_argument('job'); a.add_argument('profile')
    a=s.add_parser('analyze'); a.add_argument('video'); a.add_argument('out'); a.add_argument('--transcribe',action='store_true')
    a=s.add_parser('submit'); a.add_argument('job'); a.add_argument('request'); a.add_argument('key'); a.add_argument('--cap',type=float,required=True); a.add_argument('--quote-only',action='store_true')
    a=s.add_parser('fetch'); a.add_argument('url'); a.add_argument('dest')
    a=s.add_parser('probe'); a.add_argument('video')
    a=s.add_parser('frame'); a.add_argument('video'); a.add_argument('dest'); a.add_argument('--time',type=float,required=True)
    a=p.parse_args(); result=None
    if a.cmd=='doctor': result=doctor()
    elif a.cmd=='acquire': result=acquire(a.source,a.job,a.allow_snap)
    elif a.cmd=='profile-init': result=init_profile(a.profile)
    elif a.cmd=='instagram': result=instagram_download(a.url,a.job,a.profile)
    elif a.cmd=='analyze': result=analyze(a.video,a.out,a.transcribe)
    elif a.cmd=='submit': result=submit(a.job,a.request,a.key,a.cap,a.quote_only)
    elif a.cmd=='fetch': result=fetch(a.url,a.dest)
    elif a.cmd=='probe': result=probe(a.video)
    elif a.cmd=='frame':
        run(['ffmpeg','-y','-v','error','-ss',str(a.time),'-i',a.video,'-frames:v','1',a.dest]); result={'path':a.dest}
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':
    try: main()
    except Exception as e: print(json.dumps({'error':str(e)}),file=sys.stderr); sys.exit(1)
